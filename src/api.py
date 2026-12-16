"""Interface HTTP local para os serviços do FinGuia."""
from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from langsmith import tracing_context
from pydantic import BaseModel, Field, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from fluxo import Contexto, Resposta, Solicitacao, executar_fluxo
from modelos_locais import (
    CATALOGO, ErroOllama, ModeloCatalogo, ModeloInstalado, OllamaLocal, Recursos,
    SugestaoModelo, detectar_recursos, permite_agente_experimental, qualificar_modelo, recomendar_modelos,
)

app = FastAPI(title="FinGuia API local", version="0.1.0", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def restringir_a_loopback(request: Request, call_next):
    if not request.client or request.client.host not in {"127.0.0.1", "::1"}:
        return JSONResponse({"detail": "A API aceita apenas conexões locais."}, status_code=403)
    return await call_next(request)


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


@app.post("/v1/fluxo", responses={409: {"model": ErroAPI}, 503: {"model": ErroAPI}})
def fluxo(pedido: PedidoFluxo) -> Resposta:
    contexto = Contexto()
    if pedido.modelo:
        try:
            ollama = OllamaLocal()
            instalados = ollama.instalados()
        except ErroOllama as erro:
            raise HTTPException(503, "Ollama local indisponível.") from erro
        try:
            modelo = qualificar_modelo(ollama, pedido.modelo, instalados)
        except ErroOllama as erro:
            raise HTTPException(409, "Modelo local indisponível ou incompatível.") from erro
        if pedido.agente_experimental and not permite_agente_experimental(modelo):
            raise HTTPException(409, "A instalação atual não atende ao critério para planejamento experimental.")
        contexto = Contexto(modelo=modelo.tag, suporta_ferramentas=pedido.agente_experimental)

    solicitacao = Solicitacao(pergunta=pedido.pergunta, modo=pedido.modo, cliente_id=pedido.cliente_id)
    with tracing_context(enabled=False):
        return executar_fluxo(solicitacao, contexto, auditar=False)
