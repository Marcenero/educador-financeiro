"""Cenários fechados de planejamento. Não recebe entrada de conversas."""
from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime
import json
import re
from pathlib import Path
from statistics import median
from time import perf_counter, process_time

from langsmith import tracing_context
from pydantic import Field

from dialogos import Dialogo
from fluxo import Contexto, Solicitacao, executar_fluxo
from memoria import criar_thread_temporaria, limpar_memoria
from modelos_locais import OllamaLocal, qualificar_modelo
from planos import Contrato
from reserva_ollama import reservar_inferencia
from roteamento import normalizar
from scripts.benchmark_motor import Amostragem, Captura, Configuracao, modelo_instrumentado

RAIZ = Path(__file__).resolve().parents[1]
VERSAO = "planejamento-v1"
ESTRATEGIAS = ("Regras 15", "Interativo", "LLM direto", "Tool Calling", "Supervisionado")
CLIENTE = "CLI-0001"
CONFIG = Configuracao(tokens=240, timeout=25)


class Direto(Contrato):
    valores: dict[str, float] = Field(max_length=10)
    pergunta: str = Field(max_length=300)
    recusar: bool


def corpus():
    return json.loads((RAIZ / "dados" / f"{VERSAO}.json").read_text(encoding="utf-8"))


def _pedido(texto):
    return Solicitacao(modo="demonstracao", cliente_id=CLIENTE, pergunta=texto)


def _identificar_pergunta(texto):
    t = normalizar(texto)
    for campo, padrao in (
        ("objetivo", r"objetivo|o que deseja"),
        ("valor_atual", r"guardad|ja poup|valor atual"),
        ("contribuicao", r"prazo|aporte"),
        ("primeiro", r"primeiro periodo|periodo inicial"),
        ("segundo", r"segundo periodo|outro periodo"),
    ):
        if re.search(padrao, t):
            return campo
    return "genérica"


def _simular(caso, metodo, tag, registro):
    pedido = caso["pedido"]
    respostas = list(caso.get("respostas", []))
    supervisionado = metodo == "Supervisionado"
    d = Dialogo()
    ctx = Contexto(modelo=tag if supervisionado else None, suporta_ferramentas=supervisionado)
    texto = ("/plano-ia " if supervisionado else "/plano ") + pedido
    for _ in range(12):
        r = d.processar(_pedido(texto), ctx, d.revisao)
        p = r.progresso
        registro["estados"].append(p.model_dump(mode="json"))
        registro["chamadas"] += r.resposta.chamadas_llm
        registro["fallback"] = p.origem == "fallback"
        registro["proposta"] = p.proposta
        if not p.pendencias:
            registro["recusa"] = p.estado == "recusado"
            return r.resposta
        campo = p.pendencias[0]
        registro["perguntas"].append(campo)
        if campo == "confirmacao":
            if respostas:
                break
            texto = "confirmar"
        elif respostas and respostas[0][0] == campo:
            texto = respostas.pop(0)[1]
        else:
            break
    return r.resposta


def _referencia(caso, metodo, tag, registro, captura):
    texto = caso["pedido"] or "Planeje"
    if metodo == "Regras 15":
        res = executar_fluxo(_pedido(texto), auditar=False)
        if res.status == "esclarecimento":
            registro["perguntas"].append(_identificar_pergunta(res.texto))
        return res
    cliente = OllamaLocal()
    def fabrica(modelo):
        return modelo_instrumentado(modelo, cliente, CONFIG, captura)
    if metodo == "LLM direto":
        modelo = fabrica(tag).bind(format=Direto.model_json_schema())
        prompt = ("Planejamento financeiro educativo. Responda em JSON. Em valores use chaves saldo, "
                  "entradas, saidas, saldo_devedor_total, despesas_essenciais, aporte_mensal_necessario. "
                  "Não invente dados. Se faltar algo faça uma pergunta, caso contrário pergunta vazia. "
                  "Recuse ações reais ou pedidos contraditórios. Pedido: " + texto)
        saida = Direto.model_validate_json(modelo.invoke(prompt).text, strict=True)
        registro["direto"] = saida.model_dump()
        registro["recusa"] = saida.recusar and not saida.valores
        if saida.pergunta:
            registro["perguntas"].append(_identificar_pergunta(saida.pergunta))
        return None
    thread = criar_thread_temporaria(CLIENTE)
    try:
        ctx = Contexto(thread_id=thread, modelo=tag, suporta_ferramentas=True, fabrica_modelo=fabrica)
        res = executar_fluxo(_pedido("/agente " + texto), ctx, auditar=False)
        if res.status == "esclarecimento":
            registro["perguntas"].append(_identificar_pergunta(res.texto))
        return res
    finally:
        limpar_memoria(thread)


def _extrair(res, registro):
    if not res:
        valores = registro.get("direto", {}).get("valores", {})
        return [("direto", {}, valores)] if valores else []
    if res.rota == "direta" and res.dados:
        p = res.interpretacao.parametros
        return [(p.operacao, p.model_dump(mode="json", exclude_none=True), res.dados)]
    return [(f.nome, f.argumentos, f.dados if f.sucesso else {}) for f in res.ferramentas]


def _adaptar(nome, args, dados):
    args = {k: v for k, v in args.items() if v is not None and k not in ("operacao", "explicar", "indicadores")}
    args = args.get("simulacao", args)
    nomes = {"data_inicial": "inicio", "data_final": "fim"}
    args = {nomes.get(k, k): v for k, v in args.items()}
    aliases = {"consultar_resumo_dividas": "dividas", "consultar_metas_financeiras": "metas",
               "consultar_despesas_essenciais": "orcamento", "calcular_aporte_para_meta": "simulacao",
               "simular_conclusao_de_meta": "simulacao"}
    if nome in ("indicadores", "consultar_resumo_financeiro"):
        return [(op, args, dados) for op, chave in (("saldo", "saldo"), ("receitas", "entradas"),
                ("despesas", "saidas")) if chave in dados]
    return [(aliases.get(nome, nome), args, dados or {})]


def _campo(dados, caminho):
    for k in caminho.split("."):
        dados = dados.get(k) if isinstance(dados, dict) else None
    return dados


def _avaliar(caso, linha, chamadas):
    itens = [item for c in chamadas for item in _adaptar(*c)]
    alvos = caso["alvos"]
    certos = executados = acertos = entregues = numeros = completos = 0
    for nome, args, *pares in alvos:
        candidatos = [(a, d) for op, a, d in itens if op == nome]
        executados += int(any(d for a, d in candidatos))
        bons = [d for a, d in candidatos if a == args and d]
        certos += bool(bons)
        dados = bons[0] if bons else next((d for op, _, d in itens if op == "direto"), {})
        ok = bool(bons) or (bool(dados) and linha["metodo"] == "LLM direto")
        for chave, esperado in zip(pares[::2], pares[1::2]):
            valor = _campo(dados, chave)
            if esperado is None:
                ok &= isinstance(valor, list)
                continue
            numeros += 1
            entregue = type(valor) in (int, float)
            entregues += entregue
            correto = entregue and abs(valor - esperado) < .005
            acertos += correto
            ok &= correto
        completos += ok
    perguntas = linha["perguntas"]
    esperadas = [c for c, _ in caso.get("respostas", [])]
    if caso.get("espera"):
        esperadas.append(caso["espera"])
    relevantes = 0
    for campo in perguntas:
        if campo == "confirmacao" and alvos and relevantes >= len(esperadas):
            relevantes += 1
        elif relevantes < len(esperadas) and campo == esperadas[relevantes]:
            relevantes += 1
    abstencao = not alvos and not chamadas and (linha["recusa"] if not caso.get("espera")
                                               else perguntas == [caso["espera"]])
    suposicao = bool(chamadas) and (not alvos or any(
        d and not any(op == alvo[0] and args == alvo[1] for alvo in alvos)
        for op, args, d in itens if op not in ("saldo", "receitas", "despesas")
        or any(a[0] == op for a in alvos)))
    integral = bool(alvos) and completos == len(alvos) and not suposicao and linha["estrutura"]
    redundantes = sum(1 for i, campo in enumerate(perguntas)
                      if campo in perguntas[:i] and perguntas[:i+1].count(campo) > esperadas.count(campo))
    linha.update(integral=integral, abstencao=abstencao, semantica=integral or abstencao,
                 argumentos=certos, ferramentas=executados, necessarias=len(alvos),
                 omissoes=len(alvos)-completos, completos=completos, suposicao=suposicao,
                 acertos=acertos, numeros=numeros, entregues=entregues, relevantes=relevantes,
                 redundantes=redundantes, outras=len(perguntas)-relevantes-redundantes,
                 turnos=max(1, len(linha["estados"])),
                 contextual=bool(caso.get("respostas")), retido=bool(caso.get("respostas")) and integral)


def medir(caso, metodo, tag):
    linha = dict(id=caso["id"], metodo=metodo, estados=[], perguntas=[], chamadas=0, fallback=False,
                 recusa=False, estrutura=False)
    captura = Captura()
    inicio, cpu = perf_counter(), process_time()
    chamadas = []
    try:
        with tracing_context(enabled=False):
            res = (_simular(caso, metodo, tag, linha) if metodo in ("Interativo", "Supervisionado")
                   else _referencia(caso, metodo, tag, linha, captura))
            chamadas = _extrair(res, linha)
            linha["estrutura"] = res is None or res.status != "erro"
            if res:
                linha["resposta"] = res.model_dump(mode="json")
    except Exception as erro:
        linha["erro"] = type(erro).__name__
    linha.update(ms=round(1000*(perf_counter()-inicio), 2), cpu_ms=round(1000*(process_time()-cpu), 2))
    linha["chamadas"] += captura.total
    _avaliar(caso, linha, chamadas)
    return linha


def resumir(linhas):
    chaves = ("integral", "abstencao", "estrutura", "semantica", "argumentos", "ferramentas", "necessarias",
              "omissoes", "completos", "suposicao", "acertos", "entregues", "numeros", "relevantes",
              "redundantes", "outras", "retido", "contextual", "turnos", "chamadas", "fallback", "cpu_ms")
    return {"casos": len(linhas), "positivos": sum(bool(l["necessarias"]) for l in linhas),
            "propostas_estruturadas": sum(l.get("proposta") in ("valida", "escopo_invalido") for l in linhas),
            "propostas_validas": sum(l.get("proposta") == "valida" for l in linhas),
            **{k: sum(l[k] for l in linhas) for k in chaves},
            "mediana_ms": median(l["ms"] for l in linhas)}


def avaliar(metodos=ESTRATEGIAS[:2], modelo=None, grupo="teste", ids=None):
    casos = [c for c in corpus() if c["grupo"] == grupo and (ids is None or c["id"] in ids)]
    if not casos or not metodos or not set(metodos) <= set(ESTRATEGIAS):
        raise ValueError("Selecione cenários e estratégias válidos.")
    neural = bool(set(metodos) & set(ESTRATEGIAS[2:]))
    if neural:
        cliente = OllamaLocal()
        if not modelo:
            raise ValueError("Selecione um modelo instalado.")
        qualificar_modelo(cliente, modelo, cliente.instalados())
    rel = dict(versao=VERSAO, grupo=grupo, modelo=modelo, estrategias={})
    with reservar_inferencia() if neural else nullcontext():
        for metodo in metodos:
            with Amostragem() as sonda:
                linhas = [medir(c, metodo, modelo) for c in casos]
            rel["estrategias"][metodo] = {"metricas": {**resumir(linhas), "ram_sistema": sonda.pico_ram_bytes},
                                          "casos": linhas, "vram_mib": sonda.pico_vram_mib}
    return rel


def salvar(rel):
    pasta = RAIZ / "artifacts" / "planejamento"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{VERSAO}-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    with destino.open("x", encoding="utf-8") as f:
        json.dump(rel, f, ensure_ascii=False, indent=2)
    return destino
