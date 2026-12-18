"""Conversas HTTP locais, vinculadas à sessão e mantidas em memória."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from fluxo import Contexto, Resposta, Solicitacao
from dialogos import Dialogo, Progresso, RevisaoInvalida
from memoria import construir_thread_id, limpar_memoria
from roteamento import normalizar, periodo
from modelos_locais import ErroOllama, normalizar_tag


class EscopoConversa(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    modo: Literal["visitante", "demonstracao"]
    cliente_id: str | None = Field(default=None, pattern=r"^CLI-[0-9]{4}$")
    modelo: str | None = Field(default=None, min_length=1, max_length=180)
    agente_experimental: bool = False

    @model_validator(mode="after")
    def validar(self) -> EscopoConversa:
        if (self.modo == "demonstracao") != bool(self.cliente_id):
            raise ValueError("Selecione um perfil sintético somente na Demonstração.")
        if self.modelo:
            try:
                normalizada = normalizar_tag(self.modelo)
            except ErroOllama as erro:
                raise ValueError(str(erro)) from erro
            if normalizada != self.modelo:
                raise ValueError("Informe a tag completa do modelo instalado.")
        if self.agente_experimental and not (self.modelo and self.cliente_id):
            raise ValueError("O planejamento experimental requer um modelo e o modo Demonstração.")
        return self


class PedidoTurno(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: UUID
    revisao: UUID | None = None
    pergunta: str = Field(min_length=1, max_length=2000)


class Turno(BaseModel):
    id: UUID
    revisao: UUID | None = None
    planejamento: Progresso | None = None
    pergunta: str
    consulta: str | None = None
    resposta: Resposta
    aviso: str | None = None

    @model_validator(mode="after")
    def marcar_contexto(self):
        plano = self.resposta.interpretacao
        if self.consulta and plano and plano.natureza != "contextual":
            self.resposta = self.resposta.model_copy(update={
                "interpretacao": plano.model_copy(update={"natureza": "contextual"})
            })
        return self


class ResumoConversa(BaseModel):
    id: UUID
    titulo: str


class Conversa(ResumoConversa):
    escopo: EscopoConversa
    turnos: tuple[Turno, ...]


@dataclass
class _Conversa:
    dono: str
    escopo: EscopoConversa
    id: UUID = field(default_factory=uuid4)
    turnos: dict[UUID, Turno] = field(default_factory=dict)
    acesso: float = field(default_factory=monotonic)
    ocupada: bool = False
    dialogo: Dialogo = field(default_factory=Dialogo)

    @property
    def thread_id(self) -> str:
        return construir_thread_id(f"http-{self.id.hex}", self.escopo.cliente_id or "VISITANTE")

    def resumo(self) -> ResumoConversa:
        primeiro = next(iter(self.turnos.values()), None)
        titulo = " ".join(primeiro.pergunta.split())[:65] if primeiro else "Nova conversa"
        return ResumoConversa(id=self.id, titulo=titulo)

    def resposta(self) -> Conversa:
        return Conversa(**self.resumo().model_dump(), escopo=self.escopo, turnos=tuple(self.turnos.values()))


_CONVERSAS: dict[UUID, _Conversa] = {}
_LOCK = Lock()
_LIMITE_SESSAO = 12
_LIMITE_TOTAL = 128
_LIMITE_TURNOS = 40
_INATIVIDADE = 2 * 60 * 60
_RECORTE = re.compile(r"de \d{4}-\d{2}-\d{2} a \d{4}-\d{2}-\d{2}", re.ASCII | re.I)
_PEDIDO_PERIODO = re.compile(
    r"(/(?:saldo|resumo|receitas|despesas|categorias|recorrentes|comparar|maiores|essenciais))"
    r"(?:\s+de(?:\s+\d{4}-\d{2}-\d{2}(?:\s+a)?)?)?", re.ASCII | re.I,
)


def _remover(conversa: _Conversa) -> None:
    conversa.dialogo.limpar()
    limpar_memoria(conversa.thread_id)
    del _CONVERSAS[conversa.id]


def _expirar() -> None:
    agora = monotonic()
    for conversa in tuple(_CONVERSAS.values()):
        if not conversa.ocupada and agora - conversa.acesso > _INATIVIDADE:
            _remover(conversa)


def expirar() -> None:
    with _LOCK:
        _expirar()


def _obter(dono: str, conversa_id: UUID) -> _Conversa:
    _expirar()
    conversa = _CONVERSAS.get(conversa_id)
    if conversa is None or conversa.dono != dono:
        raise HTTPException(404, "Conversa indisponível nesta sessão.")
    conversa.acesso = monotonic()
    return conversa


def listar(dono: str, escopo: EscopoConversa) -> list[ResumoConversa]:
    with _LOCK:
        _expirar()
        conversas = [
            conversa for conversa in _CONVERSAS.values()
            if conversa.dono == dono and conversa.escopo == escopo
        ]
        return [item.resumo() for item in sorted(conversas, key=lambda item: item.acesso, reverse=True)]


def criar(dono: str, escopo: EscopoConversa) -> Conversa:
    with _LOCK:
        _expirar()
        if len(_CONVERSAS) >= _LIMITE_TOTAL or sum(item.dono == dono for item in _CONVERSAS.values()) >= _LIMITE_SESSAO:
            raise HTTPException(429, "Limite de conversas atingido. Apague o histórico da sessão para liberar espaço.")
        conversa = _Conversa(dono=dono, escopo=escopo)
        _CONVERSAS[conversa.id] = conversa
        return conversa.resposta()


def ler(dono: str, conversa_id: UUID) -> Conversa:
    with _LOCK:
        return _obter(dono, conversa_id).resposta()


def limpar(dono: str) -> None:
    with _LOCK:
        _expirar()
        conversas = [item for item in _CONVERSAS.values() if item.dono == dono]
        if any(item.ocupada for item in conversas):
            raise HTTPException(409, "Aguarde a resposta em andamento antes de apagar o histórico.")
        for conversa in conversas:
            _remover(conversa)


def completar_periodo(turnos: dict[UUID, Turno], pergunta: str) -> str:
    ultimo = next(reversed(turnos.values()), None)
    if not ultimo:
        return pergunta
    plano = ultimo.resposta.interpretacao
    if ultimo.resposta.status == "sucesso" and plano and plano.parametros:
        p = plano.parametros
        texto = normalizar(pergunta).rstrip("?.!")
        # Nunca herdar um recorte de uma comparação ou de outro turno mais antigo.
        if p.inicio and not p.segundo_periodo:
            pedido = re.fullmatch(r"(?:e )?(saldo|receitas|despesas|categorias|recorrentes) (?:no mesmo|nesse) periodo", texto)
            if pedido:
                return f"/{pedido[1]} de {p.inicio} a {p.fim}"
        complemento = re.fullmatch(r"(?:e )?((?:o )?mesmo indicador|(?:na )?mesma categoria) (.+)", texto)
        if complemento:
            try:
                recorte = periodo(complemento[2], date.today())
            except (ValueError, OverflowError):
                return pergunta
            intervalo = f"de {recorte.inicio} a {recorte.fim}"
            if complemento[1].endswith("indicador") and p.operacao in {"saldo", "receitas", "despesas", "resumo"}:
                return f"/{p.operacao} {intervalo}"
            if complemento[1].endswith("categoria") and p.categoria:
                return f'/categoria "{p.categoria}" {intervalo}'
    if ultimo.resposta.status != "esclarecimento" or not _RECORTE.fullmatch(pergunta):
        return pergunta
    anterior = _PEDIDO_PERIODO.fullmatch(ultimo.pergunta)
    if anterior:
        return f"{anterior[1].lower()} {pergunta.lower()}"
    return pergunta


def enviar(
    dono: str, conversa_id: UUID, pedido: PedidoTurno,
    executar: Callable[[EscopoConversa, str, str], tuple[Resposta, str | None]],
) -> Turno:
    with _LOCK:
        conversa = _obter(dono, conversa_id)
        anterior = conversa.turnos.get(pedido.id)
        if anterior and anterior.pergunta == pedido.pergunta and anterior.revisao == pedido.revisao:
            return anterior
        if anterior or conversa.ocupada:
            raise HTTPException(409, "Já existe uma mensagem com esse identificador ou em processamento.")
        if len(conversa.turnos) >= _LIMITE_TURNOS:
            raise HTTPException(429, "Esta conversa atingiu o limite de mensagens. Inicie uma nova conversa.")
        consulta = (completar_periodo(conversa.turnos, pedido.pergunta)
                    if conversa.escopo.modo == "demonstracao" else pedido.pergunta)
        conversa.ocupada = True
    try:
        escopo = conversa.escopo
        try:
            resultado = conversa.dialogo.processar(
                Solicitacao(modo=escopo.modo, cliente_id=escopo.cliente_id, pergunta=pedido.pergunta),
                Contexto(modelo=escopo.modelo, suporta_ferramentas=escopo.agente_experimental),
                pedido.revisao)
        except RevisaoInvalida as erro:
            raise HTTPException(409, str(erro)) from erro
        if resultado:
            resposta, aviso = resultado.resposta, None
            consulta = pedido.pergunta
        else:
            resposta, aviso = executar(escopo, consulta, conversa.thread_id)
        turno = Turno(
            planejamento=resultado.progresso if resultado else None, revisao=pedido.revisao,
            id=pedido.id, pergunta=pedido.pergunta, consulta=consulta if consulta != pedido.pergunta else None,
            resposta=resposta, aviso=aviso,
        )
        with _LOCK:
            conversa.turnos[pedido.id] = turno
        return turno
    finally:
        with _LOCK:
            conversa.acesso = monotonic()
            conversa.ocupada = False
