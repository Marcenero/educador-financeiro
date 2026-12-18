"""Interpretação local. Somente o servidor produz o plano de consulta."""
from __future__ import annotations

from datetime import date
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from conhecimento import recuperar
from roteamento import Operacao, ParametrosConsulta, consulta_v14, identificar_consulta, normalizar

Intencao = Operacao | Literal[
    "educacao", "explicacao", "planejamento", "ambigua", "fora_escopo", "bloqueada", "composta",
]
Rota = Literal["direta", "conhecimento", "explicacao", "educacao_llm", "agente", "plano", "esclarecimento", "bloqueada"]
Natureza = Literal["simples", "composta", "incompleta", "contextual"]
COMANDOS = (
    'Use /saldo, /resumo, /receitas, /despesas, /categorias, /categoria "nome", '
    '/recorrentes ou /comparar. Para um recorte, acrescente de AAAA-MM-DD a AAAA-MM-DD.'
)
TEMAS = "Pergunte sobre reserva de emergência, orçamento pessoal, liquidez, juros compostos, inflação ou diversificação."
CHAVES = {"receitas": "entradas", "despesas": "saidas", "saldo": "saldo"}


class Interpretacao(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    origem: Literal["deterministica"] = "deterministica"
    intencao: Intencao
    natureza: Natureza = "simples"
    parametros: ParametrosConsulta | None = None
    estrategia: Rota
    validacao: Literal["valida", "pendente", "bloqueada"]
    esclarecimento: str | None = None
    subconsultas: tuple[str, ...] = ()

    @model_validator(mode="after")
    def conferir(self):
        pendente = self.estrategia == "esclarecimento"
        bloqueada = self.estrategia == "bloqueada"
        if pendente != bool(self.esclarecimento):
            raise ValueError("Esclarecimento incompatível com a estratégia.")
        if self.validacao != ("pendente" if pendente else "bloqueada" if bloqueada else "valida"):
            raise ValueError("Estado de validação incompatível.")
        vinculadas = {"plano": "planejamento", "agente": "planejamento", "educacao_llm": "educacao",
                      "conhecimento": "educacao", "bloqueada": "bloqueada"}
        if self.estrategia in vinculadas and self.intencao != vinculadas[self.estrategia]:
            raise ValueError("Intenção incompatível com a estratégia.")
        if self.estrategia in {"direta", "explicacao"}:
            p = self.parametros
            if not p or self.intencao != ("explicacao" if p.explicar else p.operacao):
                raise ValueError("Operação incompatível com a intenção.")
            if self.estrategia == "explicacao" and not p.explicar:
                raise ValueError("Explicação não solicitada.")
            if self.subconsultas != obrigatorias(p):
                raise ValueError("Subconsultas incompletas.")
        elif self.parametros or self.subconsultas:
            raise ValueError("Rota sem execução financeira direta.")
        return self


def obrigatorias(p: ParametrosConsulta) -> tuple[str, ...]:
    if p.operacao == "indicadores":
        return p.indicadores
    if p.operacao == "comparacao":
        return ("primeiro_periodo", "segundo_periodo")
    if p.operacao == "orcamento":
        return ("essenciais", "categorias")
    return (p.operacao,)


def pendente(intencao: Intencao, mensagem: str, natureza: Natureza = "incompleta"):
    return Interpretacao(intencao=intencao, natureza=natureza, estrategia="esclarecimento",
                         validacao="pendente", esclarecimento=mensagem)


def _indefinida(texto: str) -> Interpretacao:
    if re.search(r"\b(mesmo periodo|mesma categoria|anterior|esse indicador|mesmo indicador|nesse periodo)\b", texto):
        return pendente("ambigua", "Indique o indicador e as duas datas que deseja consultar.", "contextual")
    if texto.startswith(("simule", "simular")):
        return pendente("simulacao", "Informe a meta, o valor guardado e o prazo ou aporte mensal. "
                        "Por exemplo, simular meta de R$ 1.200,00 com R$ 200,00 guardados em 4 meses.")
    if re.search(r"\b(clima|previsao do tempo|futebol|receita de bolo|capital da franca|poema|horoscopo)\b", texto):
        return pendente("fora_escopo", "Posso ajudar com movimentações, indicadores e educação financeira.")
    if re.search(r"\b(?:e|mais|tambem)\s+(?:quanto|gastos|saldo|despesas|receitas|metas|dividas|qual)\b", texto):
        return pendente("composta", "Separe as consultas e informe o período de cada uma.", "composta")
    if re.search(r"\b(?:janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)\b", texto):
        return pendente("ambigua", "Informe o mês com o ano e, para comparar, um indicador e dois períodos completos.")
    if texto.startswith(("planeje", "monte um plano", "planejamento")):
        return pendente("planejamento", "Especifique um indicador ou use o planejamento supervisionado na Demonstração.")
    return pendente("ambigua", f"Especifique a consulta e o período, se houver. {COMANDOS}")


def interpretar(pergunta: str, *, hoje: date | None = None, anterior=False, conteudos=None) -> Interpretacao:
    """Classifica texto já autorizado. A permissão para executar é decidida pelo grafo."""
    texto = normalizar(pergunta).rstrip("?.!")
    if conteudos is None:
        conteudos = recuperar(pergunta)
    if conteudos:
        return Interpretacao(intencao="educacao", estrategia="conhecimento", validacao="valida",
                             natureza="composta" if len(conteudos) > 1 else "simples")
    if pergunta.startswith("/agente "):
        return pendente("planejamento", "A rota de planejamento requer o modo Demonstração e um modelo com ferramentas verificadas.")
    if pergunta.startswith("/educacao "):
        return pendente("educacao", TEMAS)
    try:
        p = consulta_v14(pergunta) if anterior else identificar_consulta(pergunta, hoje=hoje)
    except (ValueError, OverflowError):
        if texto.startswith(("simule", "simular")):
            return _indefinida(texto)
        return pendente("ambigua", f"Confira as datas, os limites e o formato dos parâmetros. {COMANDOS}")
    if p is None:
        if anterior:
            return pendente("ambigua", COMANDOS)
        return _indefinida(texto)
    partes = obrigatorias(p)
    return Interpretacao(intencao="explicacao" if p.explicar else p.operacao,
                         natureza="composta" if len(partes) > 1 else "simples",
                         estrategia="direta", validacao="valida", parametros=p, subconsultas=partes)
