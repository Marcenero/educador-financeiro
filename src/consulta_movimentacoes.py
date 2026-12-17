from datetime import date
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from roteamento import normalizar
from servicos.servico_transacoes import calcular_resumo_financeiro, filtrar_periodo


class Recorte(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    inicio: date | None = None
    fim: date | None = None

    @model_validator(mode="after")
    def validar_periodo(self):
        if self.inicio and self.fim and self.inicio > self.fim:
            raise ValueError("A data inicial deve ser anterior ou igual à data final.")
        return self

    def datas(self) -> tuple[str | None, str | None]:
        return self.inicio.isoformat() if self.inicio else None, self.fim.isoformat() if self.fim else None


class ConsultaMovimentacoes(Recorte):
    categoria: str = Field(default="", max_length=80)
    descricao: str = Field(default="", max_length=120)
    tipo: Literal["", "entrada", "saida"] = ""
    ordem: Literal["data", "descricao", "categoria", "valor"] = "data"
    direcao: Literal["asc", "desc"] = "desc"
    pagina: int = Field(default=1, ge=1, le=10_000)
    tamanho: int = Field(default=25, ge=1, le=100)


class RegistroMovimentacao(BaseModel):
    linha: int
    data: date
    descricao: str
    categoria: str
    tipo: Literal["entrada", "saida"]
    valor: float
    possivel_duplicidade: bool


class PaginaMovimentacoes(BaseModel):
    itens: list[RegistroMovimentacao]
    categorias: list[str]
    total: int
    pagina: int
    tamanho: int
    receitas: float
    despesas: float
    saldo: float


def _marcar(dados: pd.DataFrame) -> pd.DataFrame:
    dados = dados.assign(linha=dados.index + 1)
    assinatura = dados[["data", "tipo", "valor"]].assign(
        descricao=dados["descricao"].fillna("").astype(str).map(normalizar),
    )
    return dados.assign(possivel_duplicidade=assinatura.duplicated(keep=False))


def contar_duplicidades(tabela: pd.DataFrame) -> int:
    return int(_marcar(filtrar_periodo(tabela.reset_index(drop=True)))["possivel_duplicidade"].sum())


def consultar_movimentacoes(tabela: pd.DataFrame, consulta: ConsultaMovimentacoes) -> PaginaMovimentacoes:
    completos = _marcar(filtrar_periodo(tabela.reset_index(drop=True)))
    categorias = sorted(completos["categoria"].dropna().unique())
    dados = filtrar_periodo(completos, *consulta.datas())
    if consulta.categoria:
        dados = dados[dados["categoria"] == normalizar(consulta.categoria)]
    if consulta.tipo:
        dados = dados[dados["tipo"] == consulta.tipo]
    if consulta.descricao:
        texto = dados["descricao"].fillna("").astype(str).map(normalizar)
        dados = dados[texto.str.contains(normalizar(consulta.descricao), regex=False)]
    resumo = calcular_resumo_financeiro(dados)
    dados = dados.sort_values([consulta.ordem, "linha"], ascending=[consulta.direcao == "asc", True])
    inicio = (consulta.pagina - 1) * consulta.tamanho
    registros = [
        RegistroMovimentacao(
            linha=item.linha, data=item.data.date(), descricao=str(item.descricao), categoria=item.categoria,
            tipo=item.tipo, valor=item.valor, possivel_duplicidade=item.possivel_duplicidade,
        )
        for item in dados.iloc[inicio:inicio + consulta.tamanho].itertuples(index=False)
    ]
    return PaginaMovimentacoes(
        itens=registros, categorias=categorias, total=len(dados), pagina=consulta.pagina, tamanho=consulta.tamanho,
        receitas=resumo["entradas"], despesas=resumo["saidas"], saldo=resumo["saldo"],
    )
