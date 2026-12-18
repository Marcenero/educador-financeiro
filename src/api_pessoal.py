"""Importação e consultas determinísticas do conjunto pessoal da sessão."""
from __future__ import annotations

from math import ceil
from threading import BoundedSemaphore
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Request, Response
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from api_financas import CategoriaFinanceira, PainelFinanceiro, calcular_painel
from categorizacao import TERMOS, sugerir
from consulta_movimentacoes import (
    ConsultaMovimentacoes, PaginaMovimentacoes, Recorte, consultar_movimentacoes, contar_duplicidades,
)
from conversas_http import PedidoTurno, Turno, completar_periodo
from dialogos import RevisaoInvalida
from dados_pessoais import INATIVIDADE, VIDA_MAXIMA, VIDA_RASCUNHO, Rascunho, SessaoPessoal, autorizada, criar
from fluxo import Contexto, Solicitacao, executar_fluxo
from importacao import (
    CAMPOS, MAX_BYTES, OBRIGATORIOS, ErroImportacao, ler_arquivo, preparar_movimentacoes, sugerir_colunas,
)
from servicos.servico_transacoes import consultar_gastos_categoria

router = APIRouter(prefix="/v1/pessoal")
_UPLOADS = BoundedSemaphore(3)
Dono = Annotated[str, Header(alias="X-FinGuia-Sessao", pattern=r"^[a-f0-9]{64}$")]
Autorizacao = Annotated[str, Header(alias="X-FinGuia-Pessoal", pattern=r"^[a-f0-9]{64}$")]


class Credencial(BaseModel):
    token: str


class EstadoImportacao(BaseModel):
    dataset_id: UUID | None = None
    rascunho_id: UUID | None = None
    movimentacoes: int = 0
    segundos_restantes: int


class ArquivoLido(BaseModel):
    id: UUID
    colunas: list[str]
    amostra: list[list[str]]
    campos: dict[str, str]
    obrigatorios: list[str]
    sugeridas: dict[str, str]
    movimentacoes: int
    previa: Previa | None = None


class Mapeamento(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rascunho_id: UUID
    colunas: dict[str, str] = Field(max_length=len(CAMPOS))


class LinhaPrevia(BaseModel):
    linha: int
    data: str
    descricao: str
    tipo: str
    valor: float
    subcategoria: str
    recorrente: bool
    essencial: bool
    forma_pagamento: str
    categoria: str
    origem: Literal["arquivo", "regra", "similaridade", "abstencao", "manual"]
    motivo: str
    revisao: bool
    score: float | None


class Previa(BaseModel):
    id: UUID
    movimentacoes: int
    possiveis_duplicatas: int
    amostra: list[LinhaPrevia]
    pendentes: int
    pagina: int
    paginas: int
    somente_pendentes: bool
    categorias: list[str]


class Confirmacao(BaseModel):
    model_config = ConfigDict(extra="forbid")
    previa_id: UUID


class Correcao(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    linha: int = Field(ge=1, le=10_000)
    categoria: str = Field(min_length=1, max_length=80)

    @field_validator("categoria")
    @classmethod
    def validar_categoria(cls, valor):
        if not valor.isprintable():
            raise ValueError("Informe uma categoria em uma linha.")
        return valor


class Revisao(Confirmacao):
    pagina: int = Field(default=1, ge=1, le=10_000)
    somente_pendentes: bool = False
    correcao: Correcao | None = None


def _pagina(rascunho: Rascunho, pagina=1, somente_pendentes=False) -> Previa:
    tabela = rascunho.previa
    pendentes = tabela[tabela["revisao"]]
    recorte = pendentes if somente_pendentes else tabela
    paginas = max(1, ceil(len(recorte) / 15))
    pagina = min(pagina, paginas)
    amostra = recorte.iloc[(pagina - 1) * 15:pagina * 15]
    return Previa(
        id=rascunho.previa_id, movimentacoes=len(tabela), possiveis_duplicatas=rascunho.duplicatas,
        pagina=pagina, paginas=paginas, pendentes=len(pendentes), somente_pendentes=somente_pendentes,
        categorias=sorted(TERMOS), amostra=[
            LinhaPrevia(linha=i + 1, **linha.to_dict()) for i, linha in amostra.iterrows()
        ],
    )


class ConsultaPessoal(Recorte):
    dataset_id: UUID


class CategoriaPessoal(ConsultaPessoal):
    categoria: str = Field(min_length=1, max_length=80)


class MovimentacoesPessoais(ConsultaMovimentacoes):
    dataset_id: UUID


class TurnoPessoal(PedidoTurno):
    dataset_id: UUID


def _estado(sessao: SessaoPessoal) -> EstadoImportacao:
    prazo = min(sessao.acesso + INATIVIDADE, sessao.criado + VIDA_MAXIMA)
    if sessao.rascunho:
        prazo = min(prazo, sessao.rascunho.expira)
    return EstadoImportacao(
        dataset_id=sessao.dataset_id, rascunho_id=sessao.rascunho.id if sessao.rascunho else None,
        movimentacoes=len(sessao.dados) if sessao.dados is not None else 0,
        segundos_restantes=max(0, min(INATIVIDADE, ceil(prazo - monotonic()))),
    )


def _rascunho(sessao: SessaoPessoal) -> Rascunho:
    if sessao.rascunho is None:
        raise HTTPException(409, "Prévia indisponível. Envie um arquivo novamente.")
    return sessao.rascunho


def _confirmados(sessao: SessaoPessoal, dataset_id: UUID):
    dados = sessao.confirmados()
    if sessao.dataset_id != dataset_id:
        raise HTTPException(409, "A importação mudou nesta sessão. Atualize a página para continuar.")
    return dados


def _descrever(rascunho: Rascunho) -> ArquivoLido:
    tabela = rascunho.tabela
    colunas = list(tabela.columns)
    return ArquivoLido(
        id=rascunho.id, colunas=colunas,
        amostra=[["" if valor is None else str(valor)[:120] for valor in linha] for linha in tabela.head(8).itertuples(index=False, name=None)],
        campos={campo: nomes[0] for campo, nomes in CAMPOS.items()},
        obrigatorios=sorted(OBRIGATORIOS), sugeridas=rascunho.mapeamento or sugerir_colunas(colunas),
        movimentacoes=len(tabela), previa=_pagina(rascunho) if rascunho.previa is not None else None,
    )


@router.post("/sessao", status_code=201)
def iniciar_sessao(dono: Dono) -> Credencial:
    return Credencial(token=criar(dono))


@router.get("/estado")
def estado(dono: Dono, token: Autorizacao) -> EstadoImportacao:
    with autorizada(dono, token, renovar=False) as sessao:
        return _estado(sessao)


def _edicao(dono: str, token: str) -> int:
    with autorizada(dono, token) as sessao:
        return sessao.edicao


def _salvar_arquivo(dono: str, token: str, edicao: int, formato: str, conteudo: bytes) -> ArquivoLido:
    try:
        tabela = ler_arquivo(f"arquivo.{formato}", conteudo)
    except ErroImportacao as erro:
        raise HTTPException(422, str(erro)) from erro
    if any(len(coluna) > 120 or any(ord(letra) < 32 for letra in coluna) for coluna in tabela.columns):
        raise HTTPException(422, "Use cabeçalhos de até 120 caracteres em uma única linha.")
    with autorizada(dono, token) as sessao:
        if edicao != sessao.edicao:
            raise HTTPException(409, "A importação mudou durante o envio. Envie novamente se desejar substituí-la.")
        sessao.edicao += 1
        sessao.rascunho = Rascunho(uuid4(), tabela, monotonic() + VIDA_RASCUNHO)
        return _descrever(sessao.rascunho)


@router.post("/arquivo", status_code=201, openapi_extra={
    "requestBody": {"required": True, "content": {"application/octet-stream": {
        "schema": {"type": "string", "format": "binary", "maxLength": MAX_BYTES},
    }}},
})
async def receber_arquivo(
    request: Request, dono: Dono, token: Autorizacao,
    formato: Annotated[Literal["csv", "xlsx"], Header(alias="X-FinGuia-Formato")],
) -> ArquivoLido:
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Envie o conteúdo binário de um CSV ou XLSX.")
    if not _UPLOADS.acquire(blocking=False):
        raise HTTPException(429, "Há importações em andamento. Aguarde e tente novamente.")
    try:
        edicao = await run_in_threadpool(_edicao, dono, token)
        conteudo = bytearray()
        try:
            async for bloco in request.stream():
                if len(conteudo) + len(bloco) > MAX_BYTES:
                    raise HTTPException(413, "O arquivo excede o limite de 5 MiB.")
                conteudo.extend(bloco)
        except ClientDisconnect as erro:
            raise HTTPException(400, "O envio do arquivo foi interrompido.") from erro
        return await run_in_threadpool(_salvar_arquivo, dono, token, edicao, formato, bytes(conteudo))
    finally:
        _UPLOADS.release()


@router.get("/rascunho")
def ler_rascunho(dono: Dono, token: Autorizacao) -> ArquivoLido:
    with autorizada(dono, token, renovar=False) as sessao:
        return _descrever(_rascunho(sessao))


@router.delete("/rascunho", status_code=204, response_class=Response)
def descartar_rascunho(dono: Dono, token: Autorizacao) -> Response:
    with autorizada(dono, token) as sessao:
        sessao.edicao += 1
        sessao.rascunho = None
    return Response(status_code=204)


@router.post("/previa")
def validar_mapeamento(dono: Dono, token: Autorizacao, pedido: Mapeamento) -> Previa:
    with autorizada(dono, token) as sessao:
        rascunho = _rascunho(sessao)
        if rascunho.id != pedido.rascunho_id:
            raise HTTPException(409, "O arquivo foi substituído. Revise o novo mapeamento.")
        if rascunho.previa is not None and rascunho.mapeamento == pedido.colunas:
            return _pagina(rascunho)
        rascunho.previa = None
        rascunho.previa_id = None
        try:
            previa = preparar_movimentacoes(rascunho.tabela, pedido.colunas)
            duplicatas = contar_duplicidades(previa)
        except ErroImportacao as erro:
            raise HTTPException(422, str(erro)) from erro
        except ValueError as erro:
            raise HTTPException(422, "Há datas ou valores fora do intervalo aceito para análise financeira.") from erro
        campo = pedido.colunas.get("categoria")
        originais = rascunho.tabela[campo] if campo else [None] * len(previa)
        sugestoes = [
            sugerir(item.descricao, item.categoria if original is not None and str(original).strip() else "",
                    manual=rascunho.correcoes.get(item.Index, ""))
            for item, original in zip(previa.itertuples(), originais, strict=True)
        ]
        for atributo in ("categoria", "origem", "motivo", "revisao", "score"):
            previa[atributo] = [getattr(s, atributo) for s in sugestoes]
        previa["score"] = previa["score"].astype(object).where(previa["score"].notna(), None)
        rascunho.duplicatas = duplicatas
        rascunho.mapeamento = pedido.colunas
        rascunho.previa_id = uuid4()
        rascunho.previa = previa
        return _pagina(rascunho)


@router.post("/revisao")
def revisar(dono: Dono, token: Autorizacao, pedido: Revisao) -> Previa:
    with autorizada(dono, token) as sessao:
        rascunho = _rascunho(sessao)
        tabela = rascunho.previa
        if tabela is None or rascunho.previa_id != pedido.previa_id:
            raise HTTPException(409, "A prévia mudou. Revise a versão atual antes de confirmar.")
        if ajuste := pedido.correcao:
            if ajuste.linha > len(tabela):
                raise HTTPException(422, "Movimentação ausente na prévia.")
            indice = ajuste.linha - 1
            decisao = sugerir("", manual=ajuste.categoria)
            for atributo, valor in vars(decisao).items():
                tabela.at[indice, atributo] = valor
            rascunho.correcoes[indice] = ajuste.categoria
            rascunho.previa_id = uuid4()
        return _pagina(rascunho, pedido.pagina, pedido.somente_pendentes)


@router.post("/confirmacao")
def confirmar(dono: Dono, token: Autorizacao, pedido: Confirmacao) -> EstadoImportacao:
    with autorizada(dono, token) as sessao:
        if sessao.dataset_id == pedido.previa_id:
            return _estado(sessao)
        rascunho = _rascunho(sessao)
        if rascunho.previa_id != pedido.previa_id or rascunho.previa is None:
            raise HTTPException(409, "A prévia mudou. Valide o mapeamento novamente antes de confirmar.")
        previa = rascunho.previa
        sessao.apagar()
        sessao.dataset_id = pedido.previa_id
        sessao.dados = previa
        return _estado(sessao)


@router.delete("/dados", status_code=204, response_class=Response)
def apagar(dono: Dono, token: Autorizacao) -> Response:
    with autorizada(dono, token) as sessao:
        sessao.apagar()
    return Response(status_code=204)


@router.post("/painel")
def painel(dono: Dono, token: Autorizacao, consulta: ConsultaPessoal) -> PainelFinanceiro:
    with autorizada(dono, token) as sessao:
        return calcular_painel(_confirmados(sessao, consulta.dataset_id), consulta.datas())


@router.post("/categoria")
def categoria(dono: Dono, token: Autorizacao, consulta: CategoriaPessoal) -> CategoriaFinanceira:
    with autorizada(dono, token) as sessao:
        dados = _confirmados(sessao, consulta.dataset_id)
        return CategoriaFinanceira(**consultar_gastos_categoria(dados, consulta.categoria, *consulta.datas()))


@router.post("/transacoes")
def transacoes(dono: Dono, token: Autorizacao, consulta: MovimentacoesPessoais) -> PaginaMovimentacoes:
    with autorizada(dono, token) as sessao:
        return consultar_movimentacoes(_confirmados(sessao, consulta.dataset_id), consulta)


@router.get("/conversa")
def conversa(dono: Dono, token: Autorizacao, dataset_id: UUID) -> list[Turno]:
    with autorizada(dono, token) as sessao:
        _confirmados(sessao, dataset_id)
        return list(sessao.turnos.values())


@router.delete("/conversa", status_code=204, response_class=Response)
def limpar_conversa(dono: Dono, token: Autorizacao, dataset_id: UUID) -> Response:
    with autorizada(dono, token) as sessao:
        _confirmados(sessao, dataset_id)
        sessao.turnos.clear()
        sessao.dialogo.limpar()
    return Response(status_code=204)


@router.post("/conversa")
def enviar_conversa(dono: Dono, token: Autorizacao, pedido: TurnoPessoal) -> Turno:
    with autorizada(dono, token) as sessao:
        dados = _confirmados(sessao, pedido.dataset_id)
        anterior = sessao.turnos.get(pedido.id)
        if anterior:
            if anterior.pergunta != pedido.pergunta or anterior.revisao != pedido.revisao:
                raise HTTPException(409, "Identificador de mensagem já utilizado.")
            return anterior
        if len(sessao.turnos) >= 40:
            raise HTTPException(429, "Limite da conversa atingido. Limpe o histórico para continuar.")
        consulta = completar_periodo(sessao.turnos, pedido.pergunta)
        with tracing_context(enabled=False):
            contexto = Contexto(transacoes=dados)
            try:
                resultado = sessao.dialogo.processar(
                    Solicitacao(pergunta=pedido.pergunta, modo="pessoal"), contexto, pedido.revisao)
            except RevisaoInvalida as erro:
                raise HTTPException(409, str(erro)) from erro
            if resultado:
                consulta = pedido.pergunta
                resposta = resultado.resposta
            else:
                resposta = executar_fluxo(Solicitacao(pergunta=consulta, modo="pessoal"), contexto, auditar=False)
        turno = Turno(id=pedido.id, pergunta=pedido.pergunta, resposta=resposta, revisao=pedido.revisao,
                      planejamento=resultado.progresso if resultado else None,
                      consulta=consulta if consulta != pedido.pergunta else None)
        sessao.turnos[pedido.id] = turno
        return turno
