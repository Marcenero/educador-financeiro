from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Modo = Literal["demonstracao", "pessoal", "visitante"]
Operacao = Literal[
    "saldo", "resumo", "receitas", "despesas", "categorias", "categoria", "recorrentes",
    "comparar", "essenciais", "maiores", "metas", "dividas", "divida-taxa",
]


class ParametrosConsulta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operacao: Operacao
    inicio: date | None = None
    fim: date | None = None
    categoria: str | None = Field(default=None, min_length=1, max_length=80)
    explicar: bool = False

    @model_validator(mode="after")
    def validar_escopo(self) -> ParametrosConsulta:
        if self.inicio and self.fim and self.inicio > self.fim:
            raise ValueError("A data inicial deve ser anterior ou igual à data final.")
        if self.operacao in {"metas", "dividas", "divida-taxa"} and (self.inicio or self.fim):
            raise ValueError("A consulta de metas e dívidas usa o cadastro atual.")
        if self.operacao == "categoria" and not self.categoria:
            raise ValueError("Informe uma categoria.")
        if self.explicar and self.operacao not in {"saldo", "resumo", "receitas", "despesas"}:
            raise ValueError("A explicação está disponível para saldo, resumo, receitas e despesas.")
        return self


_DATA = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_PERIODO = re.compile(rf"(?:de|entre) (?P<inicio>{_DATA}) (?:a|e) (?P<fim>{_DATA})$")
_INTERVALOS = re.compile(rf"(?:de|entre) ({_DATA}) (?:a|e) ({_DATA})\b")
_RECORTE_IMPLICITO = re.compile(
    r"\b(?:janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro|"
    r"anteontem|ontem|hoje|(?:parte|inicio|fim) do mes|"
    r"(?:semana|mes|ano|trimestre|semestre) (?:passad[oa]|atual|anterior)|"
    r"(?:neste|nesta|desse|deste|dessa|desta|no ultimo|na ultima) (?:mes|semana|ano|trimestre|semestre)|"
    r"ultim[oa]s? (?:[0-9]+ )?(?:dias?|semanas?|mes(?:es)?|anos?)|"
    r"(?:em|de|ano) [0-9]{4}|[0-9]{1,2}/[0-9]{1,2}(?:/[0-9]{2,4})?)\b"
)
_CONTINUACAO = re.compile(r"\b(?:mesm[oa]s? (?:periodo|recorte|categoria)|"
                          r"(?:periodo|recorte|categoria) (?:anterior|acima)|dess[ea] (?:periodo|categoria))\b")
_CATEGORIAS_COMUNS = "alimentacao|compras|educacao|imprevistos|investimento|lazer|moradia|saude|trabalho|transporte"
_ATALHOS = {
    "saldo": r"(?:qual (?:e|foi) )?(?:(?:o|meu) )?saldo(?: no periodo)?",
    "resumo": r"(?:meu )?resumo financeiro",
    "receitas": r"(?:quanto entrou(?: no periodo)?|(?:minhas )?receitas|entradas)",
    "despesas": r"(?:quanto saiu(?: no periodo)?|(?:minhas )?despesas|saidas)",
    "categorias": r"(?:gastos|despesas) por categoria",
    "recorrentes": r"(?:(?:meus|minhas) )?(?:gastos|despesas) recorrentes",
    "comparar": r"(?:comparar meses|comparacao mensal)",
    "essenciais": r"(?:percentual de )?despesas essenciais",
    "maiores": r"(?:(?:quais sao|quais foram) )?(?:meus )?maiores gastos",
    "metas": r"(?:quais sao )?(?:minhas )?metas financeiras",
    "dividas": r"(?:resumo (?:das|de) dividas|minhas dividas|qual e o saldo devedor total das minhas dividas|qual e o total mensal das parcelas das minhas dividas)",
    "divida-taxa": r"qual divida (?:possui|tem) a maior taxa",
}
_OPERACOES = {*_ATALHOS, "categoria"}


def normalizar(texto: str) -> str:
    decomposicao = unicodedata.normalize("NFKD", texto.casefold())
    return " ".join("".join(c for c in decomposicao if not unicodedata.combining(c)).split())


def intervalos_explicitos(pergunta: str) -> set[tuple[str, str]]:
    return set(_INTERVALOS.findall(normalizar(pergunta)))


def recorte_agente_incompleto(pergunta: str) -> bool:
    texto = normalizar(pergunta)
    for inicio, fim in _INTERVALOS.findall(texto):
        try:
            if date.fromisoformat(inicio) > date.fromisoformat(fim):
                return True
        except ValueError:
            return True
    restante = _INTERVALOS.sub(" ", texto)
    return bool(re.search(rf"\b{_DATA}\b", restante) or _RECORTE_IMPLICITO.search(restante) or _CONTINUACAO.search(restante))


def identificar_consulta(pergunta: str) -> ParametrosConsulta | None:
    texto = re.sub(r"[?.!]+$", "", normalizar(pergunta))
    explicar = texto.startswith("/explicar ")
    comando = texto.startswith("/")
    if explicar:
        texto = texto.removeprefix("/explicar ").removeprefix("/")
    elif comando:
        texto = texto.removeprefix("/")
    periodo = _PERIODO.search(texto)
    datas = periodo.groupdict() if periodo else {}
    if periodo:
        texto = texto[:periodo.start()].strip()
    if comando:
        operacao, _, categoria = texto.partition(" ")
        if operacao == "categoria":
            # O delimitador torna explícito onde termina o nome da categoria.
            rotulo = re.fullmatch(r'"([^"]+)"', categoria)
            if not rotulo:
                raise ValueError('Use /categoria "nome" com o período opcional de AAAA-MM-DD a AAAA-MM-DD.')
            categoria = rotulo[1]
        elif categoria or operacao not in _OPERACOES:
            raise ValueError("Comando inválido. Confira o nome do comando e use datas no formato AAAA-MM-DD.")
        return ParametrosConsulta(operacao=operacao, categoria=categoria or None, explicar=explicar, **datas)

    for operacao, padrao in _ATALHOS.items():
        if re.fullmatch(padrao, texto):
            return ParametrosConsulta(operacao=operacao, **datas)
    categoria = re.fullmatch(rf'(?:quanto gastei (?:em|com)|gastos em) (?:"([^"]+)"|({_CATEGORIAS_COMUNS}))', texto)
    if categoria:
        return ParametrosConsulta(operacao="categoria", categoria=categoria[1] or categoria[2], **datas)
    return None
