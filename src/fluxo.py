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
from roteamento import Modo, ParametrosConsulta, identificar_consulta, recorte_agente_incompleto
from seguranca import ErroSeguranca, extrair_fontes_ferramentas, validar_entrada_usuario, validar_entrada_visitante, validar_saida_agente
from servicos.servico_dividas import calcular_resumo_dividas, identificar_divida_maior_taxa
from servicos.servico_metas import listar_progresso_metas
from servicos.servico_transacoes import (
    calcular_gastos_por_categoria,
    calcular_percentual_despesas_essenciais,
    calcular_resumo_financeiro,
    comparar_meses,
    consultar_gastos_categoria,
    listar_gastos_recorrentes,
    listar_maiores_gastos,
)

Rota = Literal["direta", "conhecimento", "explicacao", "educacao_llm", "agente", "esclarecimento", "bloqueada"]
Status = Literal["sucesso", "esclarecimento", "bloqueado", "erro"]
COMANDOS = (
    'Use /saldo, /resumo, /receitas, /despesas, /categorias, /categoria "nome", '
    '/recorrentes ou /comparar. Para um recorte, acrescente de AAAA-MM-DD a AAAA-MM-DD.'
)
TEMAS = "Pergunte sobre reserva de emergência, orçamento pessoal, liquidez ou juros compostos."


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


def _validar_e_rotear(estado: Estado, runtime: Runtime[Contexto]) -> Estado:
    pedido = estado["solicitacao"]
    contexto = runtime.context
    try:
        if pedido.cliente_id:
            pergunta = validar_entrada_usuario(pedido.pergunta, pedido.cliente_id)
        else:
            pergunta = validar_entrada_visitante(pedido.pergunta)
    except ErroSeguranca as erro:
        return {"rota": "bloqueada", "status": "bloqueado", "texto": str(erro)}

    if pedido.modo != "pessoal":
        conteudos = recuperar(pergunta)
        if conteudos:
            return {"rota": "conhecimento", "conteudos": conteudos}

    if pergunta.startswith("/agente "):
        if pedido.modo == "demonstracao" and contexto.modelo and contexto.suporta_ferramentas:
            if recorte_agente_incompleto(pergunta):
                return _esclarecer(
                    "Informe a categoria, se houver, e escreva cada período completo como de AAAA-MM-DD a AAAA-MM-DD."
                )
            return {"rota": "agente"}
        return _esclarecer("A rota de planejamento requer o modo Demonstração e um modelo com ferramentas verificadas.")

    if pergunta.startswith("/educacao ") and pedido.modo == "visitante":
        return {"rota": "educacao_llm"} if contexto.modelo else _esclarecer(TEMAS)

    if pedido.modo == "visitante":
        return _esclarecer(TEMAS)

    try:
        parametros = identificar_consulta(pergunta)
    except ValueError as erro:
        detalhes = getattr(erro, "errors", None)
        mensagem = detalhes()[0]["msg"] if detalhes else str(erro)
        return _esclarecer(f"{mensagem} {COMANDOS}")

    if parametros is None:
        return _esclarecer(f"Especifique a consulta e o período, se houver. {COMANDOS}")
    if pedido.modo == "pessoal":
        if parametros.operacao in {"metas", "dividas", "divida-taxa"}:
            return _esclarecer("A planilha contém movimentações. Cadastros de metas e dívidas estão disponíveis na Demonstração.")
        if contexto.transacoes is None:
            return _esclarecer("Importe e confirme as movimentações para consultar seus indicadores.")
        if parametros.explicar:
            return _esclarecer("Use o comando de consulta para ver os indicadores da sua planilha.")
    if parametros.explicar and contexto.modelo:
        return {"rota": "explicacao", "parametros": parametros}
    return {"rota": "direta", "parametros": parametros}


def _esclarecer(texto: str) -> Estado:
    return {"rota": "esclarecimento", "status": "esclarecimento", "texto": texto}


def consultar_transacoes(transacoes: pd.DataFrame, parametros: ParametrosConsulta) -> dict[str, Any]:
    operacao = parametros.operacao
    inicio = parametros.inicio.isoformat() if parametros.inicio else None
    fim = parametros.fim.isoformat() if parametros.fim else None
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
        return {"maiores_gastos": listar_maiores_gastos(transacoes, data_inicial=inicio, data_final=fim)}
    resumo = calcular_resumo_financeiro(transacoes, inicio, fim)
    if operacao == "resumo":
        return resumo
    chave = {"receitas": "entradas", "despesas": "saidas", "saldo": "saldo"}[operacao]
    return {chave: resumo[chave], **{campo: resumo[campo] for campo in ("periodo_inicial", "periodo_final", "quantidade_transacoes")}}


def _executar_direto(estado: Estado, runtime: Runtime[Contexto]) -> Estado:
    pedido, parametros = estado["solicitacao"], estado["parametros"]
    cliente = pedido.cliente_id
    try:
        if parametros.operacao == "metas":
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
            if parametros.inicio and parametros.fim:
                dados = {"recorte": f"{parametros.inicio:%d/%m/%Y} a {parametros.fim:%d/%m/%Y}", **dados}
            fonte = "Arquivo da sessão" if pedido.modo == "pessoal" else "transacoes.csv"
    except (ErroCarregamentoDados, OSError, ValueError):
        return {"status": "erro", "texto": "A consulta não pôde acessar ou calcular os indicadores solicitados."}
    texto = formatar_dados(dados)
    if parametros.explicar and not runtime.context.modelo:
        texto += "\n\nSelecione um modelo instalado para acrescentar uma explicação."
        return {"texto": texto, "dados": dados, "fontes": (fonte,), "fallback": "indicadores sem modelo"}
    return {"texto": texto, "dados": dados, "fontes": (fonte,)}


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
        texto=estado["texto"].strip(), rota=estado["rota"], status=estado.get("status", "sucesso"),
        dados=estado.get("dados", {}), fontes=estado.get("fontes", ()),
        chamadas_llm=estado.get("chamadas_llm", 0),
        ferramentas=estado.get("ferramentas", ()),
    )}


_grafo = StateGraph(Estado, context_schema=Contexto)
_grafo.add_node("validar_e_rotear", _validar_e_rotear)
_grafo.add_node("direta", _executar_direto)
_grafo.add_node("conhecimento", _consultar_conhecimento)
_grafo.add_node("explicacao", _chamar_llm)
_grafo.add_node("educacao_llm", _chamar_llm)
_grafo.add_node("agente", _planejar)
_grafo.add_node("calcular_explicacao", _executar_direto)
_grafo.add_node("validar_resposta", _validar_resposta)
_grafo.add_edge(START, "validar_e_rotear")
_grafo.add_conditional_edges("validar_e_rotear", lambda estado: estado["rota"], {
    "direta": "direta", "conhecimento": "conhecimento", "explicacao": "calcular_explicacao",
    "educacao_llm": "educacao_llm", "agente": "agente",
    "esclarecimento": "validar_resposta", "bloqueada": "validar_resposta",
})
_grafo.add_edge("calcular_explicacao", "explicacao")
for _no in ("direta", "conhecimento", "explicacao", "educacao_llm", "agente"):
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
