"""Dados importados em memória, vinculados a uma autorização emitida pela API."""
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from secrets import compare_digest, token_hex
from threading import RLock
from time import monotonic
from uuid import UUID

import pandas as pd
from fastapi import HTTPException

from conversas_http import Turno
from dialogos import Dialogo


LIMITE_SESSOES = 16
INATIVIDADE = 30 * 60
VIDA_MAXIMA = 4 * 60 * 60
VIDA_RASCUNHO = 15 * 60


@dataclass
class Rascunho:
    id: UUID
    tabela: pd.DataFrame
    expira: float
    previa_id: UUID | None = None
    previa: pd.DataFrame | None = None
    duplicatas: int = 0
    mapeamento: dict[str, str] = field(default_factory=dict)
    correcoes: dict[int, str] = field(default_factory=dict)


@dataclass
class SessaoPessoal:
    dono: str
    criado: float
    acesso: float
    edicao: int = 0
    rascunho: Rascunho | None = None
    dataset_id: UUID | None = None
    dados: pd.DataFrame | None = None
    turnos: dict[UUID, Turno] = field(default_factory=dict)
    dialogo: Dialogo = field(default_factory=Dialogo)

    def apagar(self) -> None:
        self.edicao += 1
        self.rascunho = None
        self.dataset_id = None
        self.dados = None
        self.turnos.clear()
        self.dialogo.limpar()

    def confirmados(self) -> pd.DataFrame:
        if self.dados is None:
            raise HTTPException(409, "Confirme a importação antes de consultar as movimentações.")
        return self.dados


_LOCK = RLock()
_SESSOES: dict[bytes, SessaoPessoal] = {}


def expirar() -> None:
    with _LOCK:
        agora = monotonic()
        for chave, sessao in tuple(_SESSOES.items()):
            if agora - sessao.acesso >= INATIVIDADE or agora - sessao.criado >= VIDA_MAXIMA:
                sessao.apagar()
                del _SESSOES[chave]
            elif sessao.rascunho and agora >= sessao.rascunho.expira:
                sessao.edicao += 1
                sessao.rascunho = None


def criar(dono: str) -> str:
    with _LOCK:
        expirar()
        if len(_SESSOES) >= LIMITE_SESSOES:
            raise HTTPException(429, "Limite de sessões pessoais ativas atingido.")
        token = token_hex(32)
        agora = monotonic()
        _SESSOES[sha256(token.encode()).digest()] = SessaoPessoal(dono, agora, agora)
        return token


@contextmanager
def autorizada(dono: str, token: str, *, renovar: bool = True):
    with _LOCK:
        expirar()
        sessao = _SESSOES.get(sha256(token.encode()).digest())
        if sessao is None or not compare_digest(sessao.dono, dono):
            raise HTTPException(401, "Sessão pessoal indisponível. Envie um arquivo para iniciar outra sessão.")
        if renovar:
            sessao.acesso = monotonic()
        yield sessao
