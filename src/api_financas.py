"""Contratos de leitura da demonstração e da base educativa."""
from __future__ import annotations

from datetime import date
from typing import Annotated

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from conhecimento import recuperar
from consulta_movimentacoes import ConsultaMovimentacoes, PaginaMovimentacoes, consultar_movimentacoes
from data_loader import (
    ErroCarregamentoDados, carregar_cliente, carregar_dividas_cliente, carregar_metas_cliente,
    carregar_transacoes_dataframe, listar_clientes_para_interface,
)
from schemas import Cliente
from seguranca import ErroSeguranca, validar_entrada_visitante
from servicos.servico_dividas import calcular_resumo_dividas
from servicos.servico_metas import calcular_aporte_mensal_necessario, listar_progresso_metas, simular_meta_sem_rentabilidade
from servicos.servico_transacoes import (
    calcular_gastos_por_categoria, calcular_percentual_despesas_essenciais, calcular_resumo_financeiro,
    comparar_meses, consultar_gastos_categoria, listar_gastos_recorrentes,
)

router = APIRouter(prefix="/v1")


class PerfilSintetico(BaseModel):
    cliente_id: str
    nome: str


class ResumoFinanceiro(BaseModel):
    periodo_inicial: str | None
    periodo_final: str | None
    entradas: float
    saidas: float
    saldo: float
    taxa_poupanca_percentual: float | None
    quantidade_transacoes: int


class MesFinanceiro(BaseModel):
    mes: str
    entradas: float
    saidas: float
    saldo: float


class GastoRecorrente(BaseModel):
    descricao: str
    categoria: str
    valor_total: float
    valor_medio: float
    ocorrencias: int


class DespesasEssenciais(BaseModel):
    despesas_totais: float
    despesas_essenciais: float
    percentual_essenciais: float | None


class PainelFinanceiro(BaseModel):
    resumo: ResumoFinanceiro
    evolucao: list[MesFinanceiro]
    categorias: dict[str, float]
    recorrentes: list[GastoRecorrente]
    essenciais: DespesasEssenciais


class CategoriaFinanceira(BaseModel):
    categoria_consultada: str
    categoria_encontrada: bool
    valor_total: float
    quantidade_transacoes: int


class ProgressoMeta(BaseModel):
    meta_id: str
    nome: str
    valor_alvo: float
    valor_atual: float
    valor_faltante: float
    percentual_concluido: float
    prazo: str
    status: str
    categoria: str
    prioridade: str


class ResumoDividas(BaseModel):
    quantidade_dividas_ativas: int
    saldo_devedor_total: float
    parcelas_mensais_total: float
    comprometimento_renda_percentual: float | None


class Compromissos(BaseModel):
    metas: list[ProgressoMeta]
    dividas: ResumoDividas


class ConsultaEducativa(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    pergunta: str = Field(min_length=1, max_length=2000)


class Artigo(BaseModel):
    titulo: str
    texto: str
    fonte: str


class SimulacaoBase(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    valor_meta: float = Field(gt=0, le=10**9)
    valor_atual: float = Field(ge=0, le=10**9)


class SimulacaoPrazo(SimulacaoBase):
    aporte_mensal: float = Field(ge=0.01, le=10**9)


class SimulacaoAporte(SimulacaoBase):
    meses_restantes: int = Field(ge=1, le=1200)


class PrazoEstimado(BaseModel):
    valor_faltante: float
    meses_estimados: int
    data_estimada: date


class AporteEstimado(BaseModel):
    valor_faltante: float
    meses_restantes: int
    aporte_mensal_necessario: float


def _cliente(cliente_id: Annotated[str, Path(pattern=r"^CLI-[0-9]{4}$")]) -> Cliente:
    if cliente_id not in {item.cliente_id for item in listar_clientes()}:
        raise HTTPException(404, "Perfil sintético não encontrado.")
    try:
        return carregar_cliente(cliente_id)
    except ErroCarregamentoDados as erro:
        raise HTTPException(503, "Cadastro sintético indisponível.") from erro


def _recorte(inicio: date | None = None, fim: date | None = None) -> tuple[str | None, str | None]:
    if inicio and fim and inicio > fim:
        raise HTTPException(422, "A data inicial deve ser anterior ou igual à data final.")
    return inicio.isoformat() if inicio else None, fim.isoformat() if fim else None


@router.get("/clientes")
def listar_clientes() -> list[PerfilSintetico]:
    try:
        return [PerfilSintetico(**item) for item in listar_clientes_para_interface()]
    except ErroCarregamentoDados as erro:
        raise HTTPException(503, "Perfis sintéticos indisponíveis.") from erro


@router.get("/clientes/{cliente_id}/painel")
def painel(
    cliente: Annotated[Cliente, Depends(_cliente)],
    recorte: Annotated[tuple[str | None, str | None], Depends(_recorte)],
) -> PainelFinanceiro:
    try:
        return calcular_painel(carregar_transacoes_dataframe(cliente.cliente_id), recorte)
    except (ErroCarregamentoDados, ValueError) as erro:
        raise HTTPException(503, "Indicadores sintéticos indisponíveis.") from erro


def calcular_painel(transacoes: pd.DataFrame, recorte: tuple[str | None, str | None]) -> PainelFinanceiro:
    return PainelFinanceiro(
        resumo=calcular_resumo_financeiro(transacoes, *recorte),
        evolucao=comparar_meses(transacoes, *recorte),
        categorias=calcular_gastos_por_categoria(transacoes, *recorte),
        recorrentes=listar_gastos_recorrentes(transacoes, *recorte),
        essenciais=calcular_percentual_despesas_essenciais(transacoes, *recorte),
    )


@router.post("/clientes/{cliente_id}/transacoes")
def transacoes_sinteticas(cliente: Annotated[Cliente, Depends(_cliente)], consulta: ConsultaMovimentacoes) -> PaginaMovimentacoes:
    try:
        return consultar_movimentacoes(carregar_transacoes_dataframe(cliente.cliente_id), consulta)
    except (ErroCarregamentoDados, ValueError) as erro:
        raise HTTPException(503, "Movimentações sintéticas indisponíveis.") from erro


@router.get("/clientes/{cliente_id}/compromissos")
def compromissos(cliente: Annotated[Cliente, Depends(_cliente)]) -> Compromissos:
    try:
        return Compromissos(
            metas=listar_progresso_metas(carregar_metas_cliente(cliente.cliente_id)),
            dividas=calcular_resumo_dividas(
                carregar_dividas_cliente(cliente.cliente_id), cliente.renda.renda_mensal_media,
            ),
        )
    except (ErroCarregamentoDados, ValueError) as erro:
        raise HTTPException(503, "Metas ou dívidas sintéticas indisponíveis.") from erro


@router.get("/clientes/{cliente_id}/categoria")
def categoria_financeira(
    cliente: Annotated[Cliente, Depends(_cliente)],
    recorte: Annotated[tuple[str | None, str | None], Depends(_recorte)],
    categoria: Annotated[str, Query(min_length=1, max_length=80)],
) -> CategoriaFinanceira:
    if not categoria.strip():
        raise HTTPException(422, "Informe uma categoria.")
    try:
        dados = consultar_gastos_categoria(carregar_transacoes_dataframe(cliente.cliente_id), categoria, *recorte)
        return CategoriaFinanceira(**dados)
    except (ErroCarregamentoDados, ValueError) as erro:
        raise HTTPException(503, "Consulta de categoria indisponível.") from erro


@router.post("/conhecimento")
def base_educativa(consulta: ConsultaEducativa) -> list[Artigo]:
    try:
        pergunta = validar_entrada_visitante(consulta.pergunta)
    except ErroSeguranca as erro:
        raise HTTPException(422, str(erro)) from erro
    return [Artigo(titulo=item.titulo, texto=item.texto, fonte=item.fonte) for item in recuperar(pergunta)]


@router.post("/simulador/prazo")
def simular_prazo(consulta: SimulacaoPrazo) -> PrazoEstimado:
    try:
        return PrazoEstimado(**simular_meta_sem_rentabilidade(**consulta.model_dump()))
    except (OverflowError, ValueError) as erro:
        raise HTTPException(422, "A combinação de valores ultrapassa o horizonte de datas do simulador.") from erro


@router.post("/simulador/aporte")
def simular_aporte(consulta: SimulacaoAporte) -> AporteEstimado:
    return AporteEstimado(**calcular_aporte_mensal_necessario(**consulta.model_dump()))
