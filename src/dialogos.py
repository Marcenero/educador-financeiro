"""Uma instância por conversa autorizada. O checkpoint guarda só o rascunho."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from time import perf_counter
from typing import Literal, TypedDict
from uuid import UUID, uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, interrupt
from langsmith import tracing_context
from pydantic import Field, ValidationError, model_validator

from agent import ChamadaFerramenta
from fluxo import Contexto, Resposta, Solicitacao, executar_consulta, _resultado_completo
from formatacao import formatar_dados, moeda
from intencoes import Interpretacao, obrigatorias, pendente
from modelos_locais import OllamaLocal, qualificar_modelo, permite_agente_experimental
from planos import Campo, Contrato, Objetivo, Proposta, PERGUNTAS, Plano, atualizar, construir, iniciar
from roteamento import normalizar
from seguranca import ErroSeguranca, validar_entrada_usuario, validar_entrada_visitante

INICIO = re.compile(r"(/plano-ia|/plano|planejar|planeje|monte um plano)(?: (.*))?$")
LIMITE = 12


class Progresso(Contrato):
    estado: Literal["aguardando", "cancelado", "concluido", "parcial", "recusado", "falhou"]
    objetivo: Objetivo
    pendencias: tuple[Campo, ...] = ()
    plano: Plano | None = None
    revisao: UUID | None = None
    origem: Literal["deterministica", "modelo", "fallback"] = "deterministica"
    proposta: Literal["ausente", "indisponivel", "estrutura_invalida", "escopo_invalido", "valida"] = "ausente"
    turnos: int = Field(ge=1, le=LIMITE)
    realizadas: tuple[int, ...] = ()

    @model_validator(mode="after")
    def validar_estado(self):
        aguardando = self.estado == "aguardando"
        if aguardando != bool(self.revisao) or aguardando != bool(self.pendencias):
            raise ValueError("Pendência incompatível com o estado.")
        if aguardando and self.pendencias != (self.objetivo.faltam() or ("confirmacao",)):
            raise ValueError("Pendências divergentes do objetivo.")
        if self.estado in ("cancelado", "recusado") or aguardando:
            if self.realizadas:
                raise ValueError("Resultado prematuro.")
        else:
            if not self.plano:
                raise ValueError("Execução sem plano.")
            ids = {e.id for e in self.plano.etapas}
            feitas = set(self.realizadas)
            if not feitas <= ids or len(feitas) != len(self.realizadas):
                raise ValueError("Identificadores de etapa inválidos.")
            if self.estado != ("concluido" if feitas == ids else "parcial" if feitas else "falhou"):
                raise ValueError("Cobertura incompatível.")
        return self


class Saida(Contrato):
    progresso: Progresso
    resposta: Resposta

    @model_validator(mode="after")
    def validar_execucao(self):
        p = self.progresso
        if not p.plano or p.estado == "aguardando":
            if self.resposta.ferramentas or self.resposta.fontes:
                raise ValueError("Plano sem autorização para execução.")
            return self
        previstas = [e for e in p.plano.etapas if set(e.depende) <= set(p.realizadas)]
        for e, chamada in zip(previstas, self.resposta.ferramentas, strict=True):
            if (chamada.nome != e.ferramenta or chamada.sucesso != (e.id in p.realizadas)
                    or chamada.argumentos != e.argumentos.model_dump(mode="json", exclude_none=True)):
                raise ValueError("Execução diferente do plano.")
        return self


@dataclass
class Ambiente:
    pedido: Solicitacao
    contexto: Contexto
    saida: Saida | None = None


class Estado(TypedDict, total=False):
    objetivo: dict
    turnos: int
    erro: str
    destino: str


def _preparar(estado: Estado, runtime: Runtime[Ambiente]):
    texto = normalizar(runtime.context.pedido.pergunta).rstrip("?.!")
    n = estado.get("turnos", 0) + 1
    obj = Objetivo.model_validate(estado.get("objetivo", {}))
    saida = {"turnos": n, "erro": "", "destino": "aguardar"}
    try:
        novo = INICIO.fullmatch(texto)
        if texto in ("cancelar", "/cancelar", "cancelar plano"):
            return {**saida, "destino": "cancelar", "objetivo": {}}
        if novo:
            obj = iniciar(novo[2] or "", novo[1] == "/plano-ia")
        elif texto in ("reiniciar", "/reiniciar"):
            obj = Objetivo()
        elif texto in ("sim", "confirmar", "confirmo") and not obj.faltam():
            saida["destino"] = "executar"
        else:
            obj = atualizar(obj, texto)
        if not obj.faltam():
            plano = construir(obj, runtime.context.pedido.modo == "pessoal")
            if novo and len(plano.etapas) == 1 and obj.tipo == "consultas" and not obj.experimental:
                saida["destino"] = "executar"
        saida["objetivo"] = obj.model_dump(mode="json")
    except (ValueError, OverflowError):
        if INICIO.fullmatch(texto):
            return {**saida, "destino": "recusar", "objetivo": {}}
        saida["erro"] = "Não apliquei a alteração. Confira o formato, os períodos e os limites. "
        saida["objetivo"] = estado["objetivo"]
    if n >= LIMITE and saida["destino"] == "aguardar":
        saida["destino"] = "cancelar"
    return saida


def _aguardar(estado: Estado):
    obj = Objetivo.model_validate(estado["objetivo"])
    interrupt((obj.faltam() or ("confirmacao",))[0])
    return {}


def _gerar(base: Plano, tag, contagem):
    cliente = OllamaLocal()
    instalado = qualificar_modelo(cliente, tag, cliente.instalados())
    if not permite_agente_experimental(instalado):
        raise ValueError("Modelo sem qualificação.")
    # Nenhuma mensagem, valor de usuário, perfil ou resultado sai do grafo.
    catalogo = [e.model_dump(exclude={"argumentos"}) for e in base.etapas]
    esquema = Proposta.model_json_schema()
    esquema["properties"]["etapas"].update(minItems=len(catalogo), maxItems=len(catalogo))
    campos = esquema["$defs"]["Referencia"]["properties"]
    campos["id"]["enum"] = [e.id for e in base.etapas]
    campos["ferramenta"]["enum"] = sorted({e.ferramenta for e in base.etapas})
    campos["depende"]["maxItems"] = max(len(e.depende) for e in base.etapas)
    contagem.append(1)
    evento = next(cliente._eventos("/api/chat", {
        "model": instalado.tag, "stream": False, "format": esquema,
        "options": {"num_predict": 240, "temperature": 0, "num_ctx": 2048},
        "messages": [{"role": "user", "content": "Planeje a sequência de consultas. Inclua cada id "
                      "uma vez após suas dependências. Preserve id, ferramenta e depende. Escolha uma ordem útil entre etapas independentes. " + json.dumps(catalogo)}],
    }, timeout=20))
    return Proposta.model_validate_json(evento["message"]["content"], strict=True).vincular(base)


def _validar_item(p, dados, fontes, pessoal):
    plano = Interpretacao(intencao=p.operacao, estrategia="direta", parametros=p,
                          validacao="valida", subconsultas=obrigatorias(p))
    fonte = {"metas": "metas.json", "dividas": "dividas.json e clientes.json",
             "divida-taxa": "dividas.json", "simulacao": "Simulador local sem rentabilidade"}.get(
                 p.operacao, "Arquivo da sessão" if pessoal else "transacoes.csv")
    if fontes != (fonte,) or not _resultado_completo(plano, dados, fontes):
        return False
    json.dumps(dados, allow_nan=False)
    if p.simulacao:
        sim = p.simulacao
        faltante = dados.get("valor_faltante")
        if faltante != round(max(sim.valor_meta - sim.valor_atual, 0), 2):
            return False
        if "meses_estimados" in dados:
            meses = dados["meses_estimados"]
            return (type(meses) is int and meses >= 0 and dados["aporte_mensal"] == sim.aporte_mensal
                    and (meses - 1) * sim.aporte_mensal < faltante + .005
                    and meses * sim.aporte_mensal >= faltante - .005)
        return (dados["meses_restantes"] == sim.meses_restantes
                and abs(dados["aporte_mensal_necessario"] * sim.meses_restantes - faltante)
                <= .005 * sim.meses_restantes + .005)
    if p.operacao == "dividas":
        return all(type(dados.get(k)) in (float, int) and dados[k] >= 0
                   for k in ("saldo_devedor_total", "parcelas_mensais_total"))
    if p.operacao == "orcamento":
        return (0 <= dados["despesas_essenciais"] <= dados["despesas_totais"] + .01
                and abs(sum(dados["categorias"].values()) - dados["despesas_totais"])
                <= .005 * len(dados["categorias"]) + .005)
    if p.operacao == "metas":
        return all(0 <= meta["percentual_concluido"] <= 100 and meta["valor_faltante"] >= 0
                   for meta in dados["metas"])
    if p.operacao == "divida-taxa":
        divida = dados.get("divida_com_maior_taxa")
        return divida is None or (divida["saldo_devedor"] >= 0 and divida["taxa_mensal_percentual"] >= 0)
    return True


def _executar(estado: Estado, runtime: Runtime[Ambiente]):
    ambiente = runtime.context
    pedido, contexto = ambiente.pedido, ambiente.contexto
    pessoal = pedido.modo == "pessoal"
    obj = Objetivo.model_validate(estado["objetivo"])
    base = plano = construir(obj, pessoal)
    origem, chamadas, proposta = "deterministica", [], "ausente"
    if obj.experimental and pedido.modo == "demonstracao":
        origem = "fallback"
        proposta = "indisponivel"
        if contexto.modelo and contexto.suporta_ferramentas:
            try:
                candidato = _gerar(base, contexto.modelo, chamadas)
                if sorted(candidato.etapas, key=lambda e: e.id) != list(base.etapas):
                    raise ValueError("Escopo alterado.")
                plano = Plano.model_validate(candidato.model_dump())
                origem = "modelo"
                proposta = "valida"
            except ValidationError:
                proposta = "estrutura_invalida"
            except ValueError:
                proposta = "escopo_invalido"
            except Exception:
                plano = base
    feitas, ferramentas, fontes, blocos = [], [], [], []
    recortes = {}
    for e in plano.etapas:
        if not set(e.depende) <= set(feitas):
            continue
        p = e.argumentos
        try:
            resultado = executar_consulta(pedido, p, contexto)
            dados = resultado.get("dados", {})
            ok = _validar_item(p, dados, resultado.get("fontes", ()), pessoal)
            if ok and p.operacao in ("receitas", "despesas", "saldo"):
                valores = recortes.setdefault((p.inicio, p.fim), {})
                valores.update(dados)
                if {"entradas", "saidas", "saldo"} <= valores.keys():
                    ok = abs(valores["entradas"] - valores["saidas"] - valores["saldo"]) <= .015
        except (ValueError, OverflowError, TypeError, KeyError, ArithmeticError):
            ok = False
        ferramentas.append(ChamadaFerramenta(nome=e.ferramenta, argumentos=p.model_dump(mode="json", exclude_none=True),
                                               sucesso=ok, dados=dados if ok else None))
        if ok:
            feitas.append(e.id)
            fontes.extend(resultado["fontes"])
            blocos.append(f"{e.id}. {e.ferramenta.capitalize()}\n{formatar_dados(dados)}")
            limite = obj.restricoes.limite_mensal
            if limite and dados.get("aporte_mensal_necessario", 0) > limite:
                blocos.append(f"O aporte necessário ultrapassa o limite mensal de {moeda(limite)}.")
    completo = len(feitas) == len(plano.etapas)
    situacao = "concluido" if completo else "parcial" if feitas else "falhou"
    if not completo:
        faltam = ", ".join(e.ferramenta for e in plano.etapas if e.id not in feitas)
        blocos.insert(0, ("Resultado parcial. " if feitas else "") + "Sem resultado validado para " + faltam + ".")
    ambiente.saida = Saida(
        progresso=Progresso(estado=situacao, objetivo=obj, plano=plano, realizadas=tuple(feitas),
                            origem=origem, proposta=proposta, turnos=estado["turnos"]),
        resposta=Resposta(rota="plano", status="sucesso" if completo else "erro",
                          interpretacao=_intencao(), texto="\n\n".join(blocos),
                          completude="completa" if completo else "incompleta",
                          chamadas_llm=len(chamadas), ferramentas=tuple(ferramentas),
                          fallback="Plano determinístico" if origem == "fallback" else None,
                          fontes=tuple(dict.fromkeys(fontes))))
    return {}


def _intencao():
    return Interpretacao(intencao="planejamento", estrategia="plano", validacao="valida")


_grafo = StateGraph(Estado, context_schema=Ambiente)
_grafo.add_node("preparar", _preparar)
_grafo.add_node("aguardar", _aguardar)
_grafo.add_node("executar", _executar)
_grafo.add_edge(START, "preparar")
_grafo.add_conditional_edges("preparar", lambda e: e["destino"], {
    "aguardar": "aguardar", "executar": "executar", "cancelar": END, "recusar": END})
_grafo.add_edge("aguardar", "preparar")
_grafo.add_edge("executar", END)


class RevisaoInvalida(ValueError):
    pass


class Dialogo:
    def __init__(self):
        self.revisao = None
        self.motor = None
        self.escopo = None
        self.config = None

    def limpar(self):
        self.__init__()

    def processar(self, pedido: Solicitacao, contexto: Contexto, revisao=None):
        if pedido.modo == "visitante":
            return None
        if self.revisao != revisao:
            raise RevisaoInvalida("O plano mudou. Reabra a conversa antes de responder.")
        if not revisao and not INICIO.fullmatch(normalizar(pedido.pergunta).rstrip("?.!")):
            return None
        escopo = (pedido.modo, pedido.cliente_id, contexto.modelo, contexto.suporta_ferramentas)
        if revisao and self.escopo != escopo:
            raise RevisaoInvalida("O contexto do plano mudou.")
        try:
            if pedido.cliente_id:
                validar_entrada_usuario(pedido.pergunta, pedido.cliente_id)
            else:
                validar_entrada_visitante(pedido.pergunta)
        except ErroSeguranca as erro:
            raise RevisaoInvalida(str(erro)) from erro
        inicio = perf_counter()
        ambiente = Ambiente(pedido, contexto)
        if not revisao:
            self.escopo = escopo
            self.motor = _grafo.compile(checkpointer=InMemorySaver())
            self.config = {"configurable": {"thread_id": uuid4().hex}, "recursion_limit": 8}
        entrada = Command(resume=True) if revisao else {"turnos": 0}
        with tracing_context(enabled=False):
            estado = self.motor.invoke(entrada, self.config, context=ambiente)
        if ambiente.saida:
            retorno = ambiente.saida
            self.limpar()
        else:
            obj = Objetivo.model_validate(estado["objetivo"])
            plano = None
            if estado.get("__interrupt__"):
                self.revisao = uuid4()
                campos = obj.faltam() or ("confirmacao",)
                situacao = "aguardando"
                texto = estado["erro"] + PERGUNTAS[campos[0]]
                if not obj.faltam():
                    plano = construir(obj, pedido.modo == "pessoal")
                resposta = Resposta(rota="esclarecimento", texto=texto, status="esclarecimento",
                                    interpretacao=pendente("planejamento", texto))
            else:
                self.limpar()
                campos = ()
                situacao = "recusado" if estado["destino"] == "recusar" else "cancelado"
                texto = ("Objetivo indisponível ou contraditório. Revise o pedido e use /plano novamente."
                         if situacao == "recusado" else "Plano cancelado. Use /plano para reiniciar.")
                resposta = Resposta(rota="plano", texto=texto, interpretacao=_intencao())
            retorno = Saida(progresso=Progresso(estado=situacao, objetivo=obj, plano=plano,
                            pendencias=campos, revisao=self.revisao, turnos=estado["turnos"]), resposta=resposta)
        retorno.resposta.duracao_ms = round((perf_counter() - inicio) * 1000, 3)
        return retorno
