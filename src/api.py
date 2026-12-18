"""Interface HTTP local para os serviços do FinGuia."""
from __future__ import annotations

import shutil
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

import anyio
from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from langsmith import tracing_context
from pydantic import BaseModel, Field, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

import conversas_http
from api_financas import router as router_financas
from api_pessoal import router as router_pessoal
from dados_pessoais import expirar
from conversas_http import Conversa, EscopoConversa, PedidoTurno, ResumoConversa, Turno
from data_loader import listar_clientes_para_interface
from fluxo import Contexto, Resposta, Solicitacao, executar_fluxo
from modelos_locais import (
    CATALOGO, ErroOllama, ModeloCatalogo, ModeloInstalado, OllamaLocal, Recursos,
    SugestaoModelo, detectar_recursos, permite_agente_experimental, qualificar_modelo, recomendar_modelos,
)

async def _expirar_periodicamente():
    while True:
        await anyio.sleep(30)
        await anyio.to_thread.run_sync(expirar)
        await anyio.to_thread.run_sync(conversas_http.expirar)


@asynccontextmanager
async def _ciclo_de_vida(_app: FastAPI):
    async with anyio.create_task_group() as grupo:
        grupo.start_soon(_expirar_periodicamente)
        try:
            yield
        finally:
            grupo.cancel_scope.cancel()


app = FastAPI(title="FinGuia API local", version="0.3.0", docs_url=None, redoc_url=None, lifespan=_ciclo_de_vida)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.include_router(router_financas)
app.include_router(router_pessoal)


@app.exception_handler(RequestValidationError)
async def validar_requisicao(request: Request, erro: RequestValidationError):
    # O erro padrão inclui o valor recebido, inclusive credenciais e perguntas.
    if request.url.path.startswith("/v1/pessoal/"):
        return JSONResponse({"detail": "Confira os campos, o período e a sessão da solicitação."}, status_code=422)
    return await request_validation_exception_handler(request, erro)


@app.middleware("http")
async def restringir_a_loopback(request: Request, call_next):
    if not request.client or request.client.host not in {"127.0.0.1", "::1"}:
        return JSONResponse({"detail": "A API aceita apenas conexões locais."}, status_code=403)
    if request.url.path.startswith("/v1/"):
        origem = request.headers.get("origin")
        contexto = request.headers.get("sec-fetch-site")
        origem_local = f"http://{request.headers.get('host')}"
        if (origem is not None and origem != origem_local) or contexto not in {None, "same-origin", "none"}:
            return JSONResponse({"detail": "Origem não permitida."}, status_code=403)
    resposta = await call_next(request)
    if request.url.path.startswith("/v1/"):
        resposta.headers["Cache-Control"] = "no-store"
    return resposta


class Diagnostico(BaseModel):
    ollama_disponivel: bool
    modelos_instalados: int
    modo_sem_modelo_disponivel: bool = True


class Inventario(BaseModel):
    ollama_disponivel: bool
    instalados: list[ModeloInstalado]
    catalogo: tuple[ModeloCatalogo, ...] = CATALOGO


class Recomendacoes(BaseModel):
    ollama_disponivel: bool
    sugestoes: list[SugestaoModelo]


EstadoOllama = Literal["disponivel", "sem_modelos", "indisponivel", "nao_detectado"]


class AmbienteOnboarding(BaseModel):
    ollama: EstadoOllama
    recursos: Recursos | None = None
    instalados: list[ModeloInstalado]
    recomendado: SugestaoModelo | None = None
    modelo_preferido_disponivel: bool | None = None



class PedidoFluxo(Solicitacao):
    modo: Literal["visitante", "demonstracao"]
    modelo: str | None = Field(default=None, min_length=1, max_length=180)
    agente_experimental: bool = False

    @model_validator(mode="after")
    def validar_planejamento(self) -> PedidoFluxo:
        if self.agente_experimental and (not self.modelo or self.modo != "demonstracao"):
            raise ValueError("O planejamento experimental requer uma tag e o modo Demonstração.")
        return self


class ErroAPI(BaseModel):
    detail: str


def _executavel_ollama_detectado() -> bool:
    pasta_local = Path.home() / "AppData" / "Local" / "Programs" / "Ollama"
    return bool(
        shutil.which("ollama")
        or (pasta_local / "ollama.exe").is_file()
        or Path("/Applications/Ollama.app/Contents/Resources/ollama").is_file()
    )


def _qualificar(
    ollama: OllamaLocal, tag: str, instalados: list[ModeloInstalado],
) -> ModeloInstalado | None:
    try:
        return qualificar_modelo(ollama, tag, instalados)
    except ErroOllama:
        return None


def _inventario() -> tuple[bool, list[ModeloInstalado]]:
    try:
        return True, OllamaLocal().instalados()
    except ErroOllama:
        return False, []


@app.get("/v1/diagnostico")
def diagnostico() -> Diagnostico:
    disponivel, instalados = _inventario()
    return Diagnostico(ollama_disponivel=disponivel, modelos_instalados=len(instalados))


@app.get("/v1/hardware")
def hardware() -> Recursos:
    return detectar_recursos()


@app.get("/v1/modelos")
def modelos() -> Inventario:
    disponivel, instalados = _inventario()
    return Inventario(ollama_disponivel=disponivel, instalados=instalados)


@app.get("/v1/recomendacoes")
def recomendacoes() -> Recomendacoes:
    disponivel, instalados = _inventario()
    return Recomendacoes(ollama_disponivel=disponivel, sugestoes=recomendar_modelos(detectar_recursos(), instalados))


@app.get("/v1/onboarding")
def ambiente_onboarding(
    diagnostico_completo: bool = False,
    modelo_preferido: str | None = Query(default=None, min_length=1, max_length=180),
) -> AmbienteOnboarding:
    recursos = detectar_recursos() if diagnostico_completo else None
    try:
        ollama = OllamaLocal()
        instalados = ollama.instalados()
    except ErroOllama:
        return AmbienteOnboarding(
            ollama="indisponivel" if _executavel_ollama_detectado() else "nao_detectado",
            recursos=recursos, instalados=[],
            modelo_preferido_disponivel=False if modelo_preferido else None,
        )

    preferido = _qualificar(ollama, modelo_preferido, instalados) if modelo_preferido else None
    recomendado = None
    if recursos:
        candidatos = [item for item in recomendar_modelos(recursos, instalados) if item.instalado]
        for candidato in candidatos[:3]:
            modelo = preferido if candidato.tag == modelo_preferido else _qualificar(ollama, candidato.tag, instalados)
            if modelo:
                recomendado = replace(
                    candidato, capacidades=modelo.capacidades,
                    agente_experimental=permite_agente_experimental(modelo),
                )
                break
    return AmbienteOnboarding(
        ollama="disponivel" if instalados else "sem_modelos",
        recursos=recursos, instalados=instalados, recomendado=recomendado,
        modelo_preferido_disponivel=preferido is not None if modelo_preferido else None,
    )


def _contexto_modelo(tag: str | None, experimental: bool, thread_id: str | None = None) -> Contexto:
    if tag:
        try:
            ollama = OllamaLocal()
            instalados = ollama.instalados()
        except ErroOllama as erro:
            raise HTTPException(503, "Ollama local indisponível.") from erro
        try:
            modelo = qualificar_modelo(ollama, tag, instalados)
        except ErroOllama as erro:
            raise HTTPException(409, "Modelo local indisponível ou incompatível.") from erro
        if experimental and not permite_agente_experimental(modelo):
            raise HTTPException(409, "A instalação atual não atende ao critério para planejamento experimental.")
        return Contexto(modelo=modelo.tag, suporta_ferramentas=experimental, thread_id=thread_id)
    return Contexto(thread_id=thread_id)


@app.post("/v1/fluxo", responses={409: {"model": ErroAPI}, 503: {"model": ErroAPI}})
def fluxo(pedido: PedidoFluxo) -> Resposta:
    contexto = _contexto_modelo(pedido.modelo, pedido.agente_experimental)
    solicitacao = Solicitacao(pergunta=pedido.pergunta, modo=pedido.modo, cliente_id=pedido.cliente_id)
    with tracing_context(enabled=False):
        return executar_fluxo(solicitacao, contexto, auditar=False)


SessaoHTTP = Annotated[str, Header(alias="X-FinGuia-Sessao", pattern=r"^[a-f0-9]{64}$")]


@app.get("/v1/conversas")
def listar_conversas(sessao: SessaoHTTP, escopo: Annotated[EscopoConversa, Query()]) -> list[ResumoConversa]:
    return conversas_http.listar(sessao, escopo)


@app.post("/v1/conversas", status_code=201)
def criar_conversa(sessao: SessaoHTTP, escopo: EscopoConversa) -> Conversa:
    if escopo.cliente_id and escopo.cliente_id not in {
        item["cliente_id"] for item in listar_clientes_para_interface()
    }:
        raise HTTPException(404, "Perfil sintético não encontrado.")
    return conversas_http.criar(sessao, escopo)


@app.get("/v1/conversas/{conversa_id}")
def ler_conversa(sessao: SessaoHTTP, conversa_id: UUID) -> Conversa:
    return conversas_http.ler(sessao, conversa_id)


@app.delete("/v1/conversas", status_code=204, response_class=Response)
def limpar_conversas(sessao: SessaoHTTP) -> Response:
    conversas_http.limpar(sessao)
    return Response(status_code=204)


def _executar_conversa(escopo: EscopoConversa, pergunta: str, thread_id: str) -> tuple[Resposta, str | None]:
    aviso = None
    try:
        contexto = _contexto_modelo(escopo.modelo, escopo.agente_experimental, thread_id)
    except HTTPException as erro:
        contexto = Contexto(thread_id=thread_id)
        aviso = f"{erro.detail} A consulta seguiu pelo modo sem modelo."
    pedido = Solicitacao(pergunta=pergunta, modo=escopo.modo, cliente_id=escopo.cliente_id)
    with tracing_context(enabled=False):
        return executar_fluxo(pedido, contexto, auditar=False), aviso


@app.post("/v1/conversas/{conversa_id}/turnos")
def enviar_turno(sessao: SessaoHTTP, conversa_id: UUID, pedido: PedidoTurno) -> Turno:
    return conversas_http.enviar(sessao, conversa_id, pedido, _executar_conversa)
