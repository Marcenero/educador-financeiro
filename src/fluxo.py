from __future__ import annotations

import json
import re
from dataclasses import dataclass
from collections.abc import Callable
from time import perf_counter
from typing import Any, Literal, TypedDict

import pandas as pd
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field, model_validator

from agent import ChamadaFerramenta, ContadorModelo, ErroAgenteFinanceiro, executar_pergunta, ha_consulta_sem_resultado
from auditoria import registrar_interacao
from conhecimento import Conteudo, recuperar
from data_loader import ErroCarregamentoDados, carregar_cliente, carregar_dividas_cliente, carregar_metas_cliente, carregar_transacoes_dataframe
from formatacao import formatar_dados
from model_config import criar_modelo_ollama
from consulta_movimentacoes import ConsultaMovimentacoes, consultar_movimentacoes
from intencoes import CHAVES, TEMAS, COMANDOS, Interpretacao, Rota, interpretar, pendente
from roteamento import Modo, ParametrosConsulta, SimulacaoPrazo, recorte_agente_incompleto
from seguranca import ErroSeguranca, extrair_fontes_ferramentas, validar_entrada_usuario, validar_entrada_visitante, validar_saida_agente
from servicos.servico_dividas import calcular_resumo_dividas, identificar_divida_maior_taxa
from servicos.servico_metas import calcular_aporte_mensal_necessario, listar_progresso_metas, simular_meta_sem_rentabilidade
from servicos.servico_transacoes import (
    calcular_gastos_por_categoria,
    calcular_percentual_despesas_essenciais,
    calcular_resumo_financeiro,
    comparar_meses,
    consultar_gastos_categoria,
    listar_gastos_recorrentes,
    listar_maiores_gastos,
)


Status = Literal["sucesso", "esclarecimento", "bloqueado", "erro"]


class Solicitacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pergunta: str = Field(max_length=2000)
    modo: Modo
    cliente_id: str | None = Field(default=None, pattern=r"^CLI-[0-9]{4}$")

    @model_validator(mode="after")
    def validar_modo(self) -> Solicitacao:
        if (self.modo == "demonstracao") != bool(self.cliente_id):
            raise ValueError("Selecione um cliente sintético somente no modo Demonstração.")
        return self


class Resposta(BaseModel):
    interpretacao: Interpretacao | None = None
    completude: Literal["completa", "incompleta", "nao_aplicavel"] = "nao_aplicavel"
    fallback: str | None = None
    texto: str = Field(min_length=1)
    rota: Rota
    status: Status = "sucesso"
    dados: dict[str, Any] = Field(default_factory=dict)
    fontes: tuple[str, ...] = ()
    chamadas_llm: int = Field(default=0, ge=0)
    duracao_ms: float = Field(default=0, ge=0)
    ferramentas: tuple[ChamadaFerramenta, ...] = ()


@dataclass(frozen=True)
class Contexto:
    transacoes: pd.DataFrame | None = None
    modelo: str | None = None
    suporta_ferramentas: bool = False
    thread_id: str | None = None
    fabrica_modelo: Callable | None = None


class Estado(TypedDict, total=False):
    solicitacao: Solicitacao
    pergunta: str
    interpretacao: Interpretacao
    completude: str
    rota: Rota
    parametros: ParametrosConsulta
    conteudos: list[Conteudo]
    texto: str
    status: Status
    dados: dict[str, Any]
    fontes: tuple[str, ...]
    resultado_agente: dict[str, Any] | None
    ferramentas: tuple[ChamadaFerramenta, ...]
    chamadas_llm: int
    resposta: Resposta
    fallback: str


def _validar_entrada(estado: Estado) -> Estado:
    pedido = estado["solicitacao"]
    try:
        pergunta = (validar_entrada_usuario(pedido.pergunta, pedido.cliente_id)
                    if pedido.cliente_id else validar_entrada_visitante(pedido.pergunta))
    except ErroSeguranca as erro:
        plano = Interpretacao(intencao="bloqueada", estrategia="bloqueada", validacao="bloqueada")
        return {"rota": "bloqueada", "status": "bloqueado", "texto": str(erro), "interpretacao": plano}
    return {"pergunta": pergunta}


def _interpretar(estado: Estado) -> Estado:
    pergunta = estado["pergunta"]
    conteudos = recuperar(pergunta)
    return {"interpretacao": interpretar(pergunta, conteudos=conteudos), "conteudos": conteudos}


def _validar_e_rotear(estado: Estado, runtime: Runtime[Contexto]) -> Estado:
    pedido, plano = estado["solicitacao"], estado["interpretacao"]
    contexto = runtime.context
    p = plano.parametros
    if plano.intencao == "planejamento" and estado["pergunta"].startswith("/agente "):
        if pedido.modo == "demonstracao" and contexto.modelo and contexto.suporta_ferramentas:
            if recorte_agente_incompleto(estado["pergunta"]):
                plano = pendente("planejamento", "Informe cada período completo como de AAAA-MM-DD a AAAA-MM-DD.")
            else:
                plano = Interpretacao(intencao="planejamento", estrategia="agente", validacao="valida")
    elif pedido.modo == "visitante" and plano.estrategia != "conhecimento":
        if estado["pergunta"].startswith("/educacao ") and contexto.modelo:
            plano = Interpretacao(intencao="educacao", estrategia="educacao_llm", validacao="valida")
        else:
            plano = pendente(plano.intencao, TEMAS, plano.natureza)
    elif p and pedido.modo == "pessoal":
        if p.operacao in {"metas", "dividas", "divida-taxa"}:
            plano = pendente(p.operacao, "A planilha contém movimentações. Cadastros de metas e dívidas estão disponíveis na Demonstração.")
        elif contexto.transacoes is None:
            plano = pendente(p.operacao, "Importe e confirme as movimentações para consultar seus indicadores.")
        elif p.explicar:
            plano = pendente("explicacao", "Use o comando de consulta para ver os indicadores da sua planilha.")
    elif p and p.explicar and contexto.modelo:
        plano = Interpretacao.model_validate({**plano.model_dump(), "estrategia": "explicacao"})
    saida: Estado = {"rota": plano.estrategia, "interpretacao": plano}
    if plano.esclarecimento:
        saida.update(status="esclarecimento", texto=plano.esclarecimento)
    if plano.parametros:
        saida["parametros"] = plano.parametros
    return saida


def consultar_transacoes(transacoes: pd.DataFrame, parametros: ParametrosConsulta) -> dict[str, Any]:
    operacao = parametros.operacao
    inicio = parametros.inicio.isoformat() if parametros.inicio else None
    fim = parametros.fim.isoformat() if parametros.fim else None
    if operacao == "transacoes":
        filtro = ConsultaMovimentacoes(inicio=inicio, fim=fim, tamanho=parametros.quantidade or 20)
        pagina = consultar_movimentacoes(transacoes, filtro)
        return {"movimentacoes": [item.model_dump(mode="json") for item in pagina.itens],
                "quantidade_transacoes": pagina.total}
    if operacao == "orcamento":
        return {**calcular_percentual_despesas_essenciais(transacoes, inicio, fim),
                "categorias": calcular_gastos_por_categoria(transacoes, inicio, fim)}
    if operacao == "comparacao":
        segundo = parametros.segundo_periodo
        chave = CHAVES[parametros.criterio]
        def indicador(de, ate):
            resumo = calcular_resumo_financeiro(transacoes, de, ate)
            return {"inicio": de, "fim": ate, chave: resumo[chave],
                    "quantidade_transacoes": resumo["quantidade_transacoes"]}
        return {"primeiro_periodo": indicador(inicio, fim),
                "segundo_periodo": indicador(segundo.inicio.isoformat(), segundo.fim.isoformat())}
    if operacao == "categorias":
        return {"categorias": calcular_gastos_por_categoria(transacoes, inicio, fim)}
    if operacao == "categoria":
        return consultar_gastos_categoria(transacoes, parametros.categoria, inicio, fim)
    if operacao == "recorrentes":
        return {"gastos_recorrentes": listar_gastos_recorrentes(transacoes, inicio, fim)}
    if operacao == "comparar":
        return {"comparacao_mensal": comparar_meses(transacoes, inicio, fim)}
    if operacao == "essenciais":
        return calcular_percentual_despesas_essenciais(transacoes, inicio, fim)
    if operacao == "maiores":
        return {"maiores_gastos": listar_maiores_gastos(transacoes, quantidade=parametros.quantidade or 5, data_inicial=inicio, data_final=fim)}
    resumo = calcular_resumo_financeiro(transacoes, inicio, fim)
    if operacao == "resumo":
        return resumo
    if operacao == "indicadores":
        return {CHAVES[item]: resumo[CHAVES[item]] for item in parametros.indicadores}
    chave = CHAVES[operacao]
    return {chave: resumo[chave], **{campo: resumo[campo] for campo in ("periodo_inicial", "periodo_final", "quantidade_transacoes")}}


def _executar_direto(estado: Estado, runtime: Runtime[Contexto]) -> Estado:
    pedido, parametros = estado["solicitacao"], estado["parametros"]
    cliente = pedido.cliente_id
    try:
        if parametros.simulacao:
            sim = parametros.simulacao
            funcao = simular_meta_sem_rentabilidade if isinstance(sim, SimulacaoPrazo) else calcular_aporte_mensal_necessario
            dados = funcao(**sim.model_dump())
            fonte = "Simulador local sem rentabilidade"
        elif parametros.operacao == "metas":
            dados = {"metas": listar_progresso_metas(carregar_metas_cliente(cliente))}
            fonte = "metas.json"
        elif parametros.operacao == "divida-taxa":
            dados = {"divida_com_maior_taxa": identificar_divida_maior_taxa(carregar_dividas_cliente(cliente))}
            fonte = "dividas.json"
        elif parametros.operacao == "dividas":
            dados = calcular_resumo_dividas(
                carregar_dividas_cliente(cliente),
                carregar_cliente(cliente).renda.renda_mensal_media,
            )
            fonte = "dividas.json e clientes.json"
        else:
            transacoes = runtime.context.transacoes if pedido.modo == "pessoal" else carregar_transacoes_dataframe(cliente)
            dados = consultar_transacoes(transacoes, parametros)
            if parametros.inicio and parametros.fim and parametros.operacao != "comparacao":
                dados = {"recorte": f"{parametros.inicio:%d/%m/%Y} a {parametros.fim:%d/%m/%Y}", **dados}
            fonte = "Arquivo da sessão" if pedido.modo == "pessoal" else "transacoes.csv"
    except (ErroCarregamentoDados, OSError, ValueError, OverflowError):
        return {"status": "erro", "texto": "A consulta não pôde acessar ou calcular os indicadores solicitados."}
    return {"dados": dados, "fontes": (fonte,)}


def _validar_completude(estado: Estado) -> Estado:
    if estado.get("status") == "erro":
        return {"completude": "incompleta"}
    p, dados = estado["parametros"], estado["dados"]
    campos = {
        **CHAVES, "resumo": "saldo", "categoria": "valor_total", "comparar": "comparacao_mensal",
        "recorrentes": "gastos_recorrentes", "maiores": "maiores_gastos", "essenciais": "despesas_essenciais",
        "dividas": "quantidade_dividas_ativas", "divida-taxa": "divida_com_maior_taxa",
        "transacoes": "movimentacoes", "simulacao": "meses_estimados" if isinstance(p.simulacao, SimulacaoPrazo)
        else "aporte_mensal_necessario",
    }
    valido = bool(estado.get("fontes")) and all(
        campos.get(item, item) in dados for item in estado["interpretacao"].subconsultas)
    if p.operacao == "comparacao":
        valido = valido and all(CHAVES[p.criterio] in dados[item] for item in estado["interpretacao"].subconsultas)
    if not valido:
        return {"completude": "incompleta", "status": "erro", "dados": {},
                "texto": "A consulta não retornou todos os indicadores solicitados."}
    return {"completude": "completa"}


def _formatar(estado: Estado, runtime: Runtime[Contexto]) -> Estado:
    if estado.get("status") == "erro":
        return {}
    parametros = estado["parametros"]
    texto = formatar_dados(estado["dados"])
    if parametros.explicar and not runtime.context.modelo:
        texto += "\n\nSelecione um modelo instalado para acrescentar uma explicação."
        return {"texto": texto, "fallback": "indicadores sem modelo"}
    return {"texto": texto}


def _consultar_conhecimento(estado: Estado) -> Estado:
    conteudos = estado["conteudos"]
    texto = "\n\n".join(f"**{item.titulo}**\n\n{item.texto}\n\n[Consultar a fonte]({item.fonte})" for item in conteudos)
    return {"texto": texto, "fontes": tuple(item.fonte for item in conteudos)}


def _chamar_llm(estado: Estado, runtime: Runtime[Contexto]) -> Estado:
    if estado.get("status") == "erro":
        return {}
    contador = ContadorModelo()
    explicacao = estado["rota"] == "explicacao"
    texto = estado.get("texto", "")
    entrada = (
        json.dumps(estado["dados"], ensure_ascii=False)
        if explicacao
        else estado["solicitacao"].pergunta.strip().removeprefix("/educacao ")
    )
    sistema = (
        "Explique em português o significado dos indicadores agregados fornecidos. "
        "Descreva os indicadores sem fazer novos cálculos."
        if explicacao
        else "Explique em português somente conceitos de educação financeira. Responda de forma breve."
    )
    try:
        modelo = (runtime.context.fabrica_modelo or criar_modelo_ollama)(runtime.context.modelo)
        mensagem = modelo.invoke(
            [SystemMessage(content=sistema + " Escreva apenas texto, sem números, fontes ou recomendações de investimento."),
             HumanMessage(content=entrada)],
            config={"callbacks": [contador]},
        )
        complemento = validar_saida_agente(mensagem.text, {}, estado["solicitacao"].cliente_id or "VISITANTE")
        if re.search(r"\d|https?://|\bfonte:", complemento, re.IGNORECASE):
            raise ErroSeguranca("A explicação não passou na validação.")
        texto = f"{texto}\n\n**Explicação**\n\n{complemento}" if explicacao else complemento
    except Exception:
        aviso = "A explicação do modelo está indisponível. " + ("" if explicacao else TEMAS)
        return {"texto": f"{texto}\n\n{aviso}".strip(), "status": "erro", "chamadas_llm": contador.total,
                "fallback": "indicadores sem explicação" if explicacao else "orientação educativa"}
    return {"texto": texto, "chamadas_llm": contador.total}


def _planejar(estado: Estado, runtime: Runtime[Contexto]) -> Estado:
    contexto = runtime.context
    pedido = estado["solicitacao"]
    telemetria: dict[str, Any] = {}
    status: Status = "sucesso"
    try:
        opcoes = {"fabrica_modelo": contexto.fabrica_modelo} if contexto.fabrica_modelo else {}
        texto = executar_pergunta(
            pedido.cliente_id, pedido.pergunta.strip().removeprefix("/agente "),
            contexto.thread_id, modelo=contexto.modelo, telemetria=telemetria, **opcoes,
        )
    except (ErroAgenteFinanceiro, ErroSeguranca):
        status = "erro"
        texto = f"O planejamento não retornou consultas verificáveis. {COMANDOS}"
    resultado = telemetria.get("resultado")
    ferramentas = telemetria.get("ferramentas", ())
    if status == "sucesso" and ha_consulta_sem_resultado(ferramentas):
        status = "erro"
        texto += "\n\nAlgumas consultas ficaram sem resultado. Informe os parâmetros dessas consultas para tentar novamente."
    return {
        "texto": texto, "status": status,
        "resultado_agente": resultado,
        "ferramentas": ferramentas,
        "fontes": tuple(extrair_fontes_ferramentas(resultado or {})),
        "chamadas_llm": telemetria.get("chamadas_llm", 0),
    }


def _validar_resposta(estado: Estado) -> Estado:
    return {"resposta": Resposta(
        interpretacao=estado["interpretacao"], completude=estado.get("completude", "nao_aplicavel"),
        fallback=estado.get("fallback"),
        texto=estado["texto"].strip(), rota=estado["rota"], status=estado.get("status", "sucesso"),
        dados=estado.get("dados", {}), fontes=estado.get("fontes", ()),
        chamadas_llm=estado.get("chamadas_llm", 0),
        ferramentas=estado.get("ferramentas", ()),
    )}


_grafo = StateGraph(Estado, context_schema=Contexto)
_grafo.add_node("validar_entrada", _validar_entrada)
_grafo.add_node("interpretar", _interpretar)
_grafo.add_node("validar_completude", _validar_completude)
_grafo.add_node("formatar", _formatar)
_grafo.add_node("validar_e_rotear", _validar_e_rotear)
_grafo.add_node("direta", _executar_direto)
_grafo.add_node("conhecimento", _consultar_conhecimento)
_grafo.add_node("explicacao", _chamar_llm)
_grafo.add_node("educacao_llm", _chamar_llm)
_grafo.add_node("agente", _planejar)
_grafo.add_node("validar_resposta", _validar_resposta)
_grafo.add_edge(START, "validar_entrada")
_grafo.add_conditional_edges("validar_entrada", lambda e: "validar_resposta" if e.get("rota") == "bloqueada" else "interpretar")
_grafo.add_edge("interpretar", "validar_e_rotear")
_grafo.add_conditional_edges("validar_e_rotear", lambda estado: estado["rota"], {
    "direta": "direta", "conhecimento": "conhecimento", "explicacao": "direta",
    "educacao_llm": "educacao_llm", "agente": "agente",
    "esclarecimento": "validar_resposta", "bloqueada": "validar_resposta",
})
_grafo.add_edge("direta", "validar_completude")
_grafo.add_edge("validar_completude", "formatar")
_grafo.add_conditional_edges("formatar", lambda e: "explicacao" if e["rota"] == "explicacao" and
                             e["completude"] == "completa" else "validar_resposta")
for _no in ("conhecimento", "explicacao", "educacao_llm", "agente"):
    _grafo.add_edge(_no, "validar_resposta")
_grafo.add_edge("validar_resposta", END)
GRAFO = _grafo.compile()


def executar_fluxo(
    solicitacao: Solicitacao, contexto: Contexto | None = None, *,
    auditar: bool = True, observar: Callable[[dict[str, Any]], None] | None = None,
) -> Resposta:
    contexto = contexto or Contexto()
    inicio = perf_counter()
    # O modo pessoal desativa tracing mesmo quando o operador habilita LangSmith.
    with tracing_context(enabled=False if solicitacao.modo == "pessoal" else None):
        if observar is None:
            estado = GRAFO.invoke({"solicitacao": solicitacao}, context=contexto)
        else:
            estado = {}
            for evento in GRAFO.stream({"solicitacao": solicitacao}, context=contexto, stream_mode="updates", version="v2"):
                for no, atualizacao in evento["data"].items():
                    if not isinstance(atualizacao, dict):
                        continue
                    estado.update(atualizacao)
                    campos = ("rota", "status", "dados", "fontes", "chamadas_llm", "fallback")
                    if solicitacao.modo == "pessoal":
                        campos = ("rota", "status", "completude", "chamadas_llm")
                    elif "interpretacao" in atualizacao:
                        atualizacao = {**atualizacao, "interpretacao": atualizacao["interpretacao"].model_dump(mode="json")}
                    if solicitacao.modo != "pessoal":
                        campos += ("interpretacao", "completude")
                    observar({"no": no, "desde_inicio_ms": round((perf_counter() - inicio) * 1000, 3),
                              **{campo: atualizacao[campo] for campo in campos if campo in atualizacao}})
    resposta = estado["resposta"]
    resposta.duracao_ms = round((perf_counter() - inicio) * 1000, 3)
    if auditar:
        registrar_interacao(
            perfil_id=solicitacao.cliente_id or solicitacao.modo,
            tipo_perfil=solicitacao.modo,
            thread_id="" if solicitacao.modo == "pessoal" else contexto.thread_id or "",
            pergunta="" if solicitacao.modo == "pessoal" else solicitacao.pergunta,
            resposta=None if solicitacao.modo == "pessoal" else resposta.texto,
            status=resposta.status, duracao_ms=resposta.duracao_ms, rota=resposta.rota,
            chamadas_llm=resposta.chamadas_llm, fontes_rota=resposta.fontes,
            incluir_conteudo=False if solicitacao.modo == "pessoal" else None,
            resultado=estado.get("resultado_agente"),
        )
    return resposta
