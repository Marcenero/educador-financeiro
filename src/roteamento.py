from __future__ import annotations

import re
import unicodedata
from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Modo = Literal["demonstracao", "pessoal", "visitante"]
Operacao = Literal[
    "saldo", "resumo", "receitas", "despesas", "categorias", "categoria", "recorrentes",
    "comparar", "essenciais", "maiores", "metas", "dividas", "divida-taxa",
    "transacoes", "orcamento", "simulacao", "comparacao", "indicadores",
]

Indicador = Literal["saldo", "receitas", "despesas"]


class Periodo(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    inicio: date
    fim: date

    @model_validator(mode="after")
    def validar(self):
        if self.inicio > self.fim:
            raise ValueError("A data inicial deve ser anterior ou igual à data final.")
        return self


class SimulacaoBase(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True, strict=True)
    valor_meta: float = Field(gt=0, le=10**9)
    valor_atual: float = Field(ge=0, le=10**9)


class SimulacaoPrazo(SimulacaoBase):
    aporte_mensal: float = Field(ge=0.01, le=10**9)


class SimulacaoAporte(SimulacaoBase):
    meses_restantes: int = Field(ge=1, le=1200)


class ParametrosConsulta(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    operacao: Operacao
    inicio: date | None = None
    fim: date | None = None
    categoria: str | None = Field(default=None, min_length=1, max_length=80)
    explicar: bool = False
    quantidade: int | None = Field(default=None, ge=1, le=20, strict=True)
    simulacao: SimulacaoPrazo | SimulacaoAporte | None = None
    criterio: Indicador | None = None
    segundo_periodo: Periodo | None = None
    indicadores: tuple[Indicador, ...] = ()

    @model_validator(mode="after")
    def validar_escopo(self) -> ParametrosConsulta:
        if bool(self.inicio) != bool(self.fim):
            raise ValueError("Informe as duas datas do período.")
        if self.inicio:
            Periodo(inicio=self.inicio, fim=self.fim)
        if self.operacao in {"metas", "dividas", "divida-taxa", "simulacao"} and self.inicio:
            raise ValueError("A consulta de metas e dívidas usa o cadastro atual.")
        if (self.operacao == "categoria") != (self.categoria is not None) or (
            self.categoria is not None and not self.categoria.strip()
        ):
            raise ValueError("Confira a categoria da consulta.")
        if self.quantidade is not None and self.operacao not in {"maiores", "transacoes"}:
            raise ValueError("A quantidade exige uma listagem.")
        if (self.operacao == "simulacao") != bool(self.simulacao):
            raise ValueError("Confira os parâmetros da simulação.")
        if self.operacao == "comparacao":
            if not self.criterio or not self.inicio or not self.segundo_periodo:
                raise ValueError("Informe um indicador e dois períodos.")
        elif self.criterio or self.segundo_periodo:
            raise ValueError("Comparação incompatível com a operação.")
        if self.operacao == "indicadores":
            if len(set(self.indicadores)) < 2 or len(set(self.indicadores)) != len(self.indicadores):
                raise ValueError("Informe indicadores distintos.")
        elif self.indicadores:
            raise ValueError("Indicadores incompatíveis com a operação.")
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
    r"(?:este|esta|neste|nesta|desse|deste|dessa|desta|no ultimo|na ultima) (?:mes|semana|ano|trimestre|semestre)|"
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


def consulta_v14(pergunta: str) -> ParametrosConsulta | None:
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


_MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
_MES_ANO = rf"(?:{'|'.join(_MESES)}) (?:de )?[0-9]{{4}}"
_DIA = rf"(?:{_DATA}|[0-9]{{2}}/[0-9]{{2}}/[0-9]{{4}})"
_RELATIVO = (r"(?:hoje|ontem|anteontem|(?:este|neste) (?:mes|ano)|(?:no )?(?:mes|ano) (?:passado|atual)|"
             r"(?:esta|nesta) semana|(?:na )?semana (?:passada|atual)|(?:nos )?ultimos [0-9]{1,3} dias)")
_FAIXA = rf"(?:de|entre) {_DIA} (?:a|e|ate) {_DIA}"
_TEMPO = rf"(?:{_FAIXA}|(?:em |de )?{_MES_ANO}|{_RELATIVO}|em {_DIA}|em [0-9]{{4}})"
_DINHEIRO = r"(?:r\$ ?)?(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+)(?:,[0-9]{1,2})?"
_SIMULAR = re.compile(
    rf"(?:simular|simule) (?:meta de )?({_DINHEIRO}),? com ({_DINHEIRO}) (?:guardados|ja poupados)"
    rf"(?: e (?:aporte de )?({_DINHEIRO}) por mes| em ([0-9]{{1,4}}) meses?)"
)
_FRASES = {
    "saldo": r"(?:quanto (?:sobrou|restou)|saldo (?:final|disponivel)|qual o meu saldo|como esta meu saldo)",
    "receitas": r"(?:quanto (?:recebi|ganhei)|total de (?:entradas|receitas)|minhas entradas)",
    "despesas": r"(?:quanto (?:gastei|paguei)|meus gastos|total de (?:saidas|gastos|despesas))",
    "categorias": r"(?:categorias|gastos por categorias|como se dividem (?:os )?meus gastos)",
    "recorrentes": r"(?:pagamentos recorrentes|quais sao (?:os )?meus gastos recorrentes)",
    "metas": r"(?:minhas metas|progresso das minhas metas|como estao minhas metas)",
    "dividas": r"(?:quanto devo|saldo devedor|dividas|quanto estou devendo)",
    "orcamento": r"(?:meu orcamento|orcamento realizado|como esta meu orcamento)",
    "comparar": r"(?:compare os meses|evolucao mensal|comparar (?:os )?meses)",
}


def _dia(texto: str) -> date:
    return datetime.strptime(texto, "%d/%m/%Y").date() if "/" in texto else date.fromisoformat(texto)


def periodo(texto: str, hoje: date) -> Periodo:
    if re.fullmatch(_FAIXA, texto):
        primeira, ultima = re.findall(_DIA, texto)
        return Periodo(inicio=_dia(primeira), fim=_dia(ultima))
    if re.fullmatch(r"em [0-9]{4}", texto):
        ano = int(texto[-4:])
        return Periodo(inicio=date(ano, 1, 1), fim=date(ano, 12, 31))
    if re.fullmatch(rf"em {_DIA}", texto):
        dia = _dia(texto[3:])
        return Periodo(inicio=dia, fim=dia)
    if texto in {"hoje", "ontem", "anteontem"}:
        dia = hoje - timedelta(days={"hoje": 0, "ontem": 1, "anteontem": 2}[texto])
        return Periodo(inicio=dia, fim=dia)
    if dias := re.fullmatch(r"(?:nos )?ultimos ([0-9]{1,3}) dias", texto):
        return Periodo(inicio=hoje - timedelta(days=int(dias[1]) - 1), fim=hoje)
    if texto in {"esta semana", "nesta semana", "semana atual", "na semana atual", "semana passada", "na semana passada"}:
        segunda = hoje - timedelta(days=hoje.weekday())
        if texto.endswith("passada"):
            return Periodo(inicio=segunda - timedelta(days=7), fim=segunda - timedelta(days=1))
        return Periodo(inicio=segunda, fim=hoje)
    if texto in {"ano passado", "no ano passado"}:
        return Periodo(inicio=date(hoje.year - 1, 1, 1), fim=date(hoje.year - 1, 12, 31))
    if texto in {"este ano", "neste ano", "ano atual", "no ano atual"}:
        return Periodo(inicio=date(hoje.year, 1, 1), fim=hoje)
    if re.fullmatch(rf"(?:em |de )?{_MES_ANO}", texto):
        mes = texto.removeprefix("em ").removeprefix("de ").split()[0]
        inicio = date(int(texto[-4:]), _MESES.index(mes) + 1, 1)
    elif texto in {"mes passado", "no mes passado"}:
        inicio = (hoje.replace(day=1) - timedelta(days=1)).replace(day=1)
    elif texto in {"este mes", "neste mes", "mes atual", "no mes atual"}:
        return Periodo(inicio=hoje.replace(day=1), fim=hoje)
    else:
        raise ValueError("Período incompleto.")
    return Periodo(inicio=inicio, fim=inicio.replace(day=monthrange(inicio.year, inicio.month)[1]))


def identificar_consulta(pergunta: str, *, hoje: date | None = None) -> ParametrosConsulta | None:
    texto = normalizar(pergunta).rstrip("?.!")
    hoje = hoje or date.today()
    if simulacao := _SIMULAR.fullmatch(texto):
        def valor(campo):
            return float(campo.removeprefix("r$").replace(".", "").replace(",", "."))
        base = dict(valor_meta=valor(simulacao[1]), valor_atual=valor(simulacao[2]))
        dados = (SimulacaoPrazo(**base, aporte_mensal=valor(simulacao[3])) if simulacao[3]
                 else SimulacaoAporte(**base, meses_restantes=int(simulacao[4])))
        return ParametrosConsulta(operacao="simulacao", simulacao=dados)
    comparacao = re.fullmatch(
        rf"(?:compare|comparar) (?:o |as |os )?(saldo|receitas|despesas|gastos|entradas|saidas) "
        rf"({_TEMPO}) (?:com|versus) ({_TEMPO})", texto)
    if comparacao:
        primeiro = periodo(comparacao[2], hoje)
        criterio = {"gastos": "despesas", "saidas": "despesas", "entradas": "receitas"}.get(comparacao[1], comparacao[1])
        return ParametrosConsulta(operacao="comparacao", criterio=criterio,
                                  segundo_periodo=periodo(comparacao[3], hoje), **primeiro.model_dump())

    datas = {}
    if recorte := re.search(rf" ({_TEMPO})$", texto):
        datas = periodo(recorte[1], hoje).model_dump()
        texto = texto[:recorte.start()]
    texto = re.sub(r"^(?:por favor,? )?(?:mostre|listar|liste|exiba|me diga) (?:o |as |os )?", "", texto)
    explicar = re.fullmatch(r"explique (?:meu |minhas |o |as )?(saldo|resumo|receitas|despesas)", texto)
    if explicar:
        return ParametrosConsulta(operacao=explicar[1], explicar=True, **datas)
    if texto in {"/transacoes", "/orcamento"}:
        return ParametrosConsulta(operacao=texto[1:], **datas)
    legado = consulta_v14(texto)
    if legado:
        if legado.inicio and datas:
            raise ValueError("Informe um único período por consulta.")
        return ParametrosConsulta(**{**legado.model_dump(), **datas})
    for operacao, padrao in _FRASES.items():
        if re.fullmatch(padrao, texto):
            return ParametrosConsulta(operacao=operacao, **datas)
    if lista := re.fullmatch(r"(?:minhas )?(?:ultimas )?(?:([0-9]{1,3}) )?(transacoes|movimentacoes|maiores gastos)", texto):
        return ParametrosConsulta(operacao="maiores" if lista[2] == "maiores gastos" else "transacoes",
                                  quantidade=int(lista[1]) if lista[1] else None, **datas)
    if categoria := re.fullmatch(rf'(?:despesas|gastos|quanto gastei) (?:com|em) (?:"([^"]+)"|({_CATEGORIAS_COMUNS}|dividas|renda))', texto):
        return ParametrosConsulta(operacao="categoria", categoria=categoria[1] or categoria[2], **datas)
    partes = re.split(r", | e ", texto)
    if 2 <= len(partes) <= 3 and all(p in {"saldo", "receitas", "despesas"} for p in partes):
        return ParametrosConsulta(operacao="indicadores", indicadores=tuple(partes), **datas)
    return None
