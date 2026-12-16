from __future__ import annotations

import re
from collections import OrderedDict
from hashlib import sha256
from threading import Lock
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

CHECKPOINTER = InMemorySaver()
_HISTORICOS: OrderedDict[tuple[str, str, str], list[BaseMessage]] = OrderedDict()
_LOCK = Lock()
_MAX_CONVERSAS = 128
_MAX_MENSAGENS = 4
_MAX_TEXTO = 800

_CARACTERES_INVALIDOS = re.compile(r"[^A-Za-z0-9_.:-]+")

def criar_id_sessao() -> str:
    """Cria um identificador aleatório para a sessão do navegador."""
    return uuid4().hex

def construir_thread_id(sessao_id: str, perfil_id: str) -> str:
    """Combina a sessão e o perfil para isolar a memória."""
    if not sessao_id or not sessao_id.strip():
        raise ValueError("sessao_id deve ser informado.")

    if not perfil_id or not perfil_id.strip():
        raise ValueError("perfil_id deve ser informado.")

    sessao = _normalizar_identificador(sessao_id)
    perfil = _normalizar_identificador(perfil_id.upper())

    # O hash distingue identificadores que resultam na mesma normalização.
    identificador = sha256(sessao_id.strip().encode()).hexdigest()
    return f"{sessao}:{identificador}:{perfil}"

def criar_thread_temporaria(perfil_id: str) -> str:
    """Cria uma conversa isolada para chamadas sem sessão persistente."""
    return construir_thread_id(
        sessao_id=f"temporaria-{uuid4().hex}",
        perfil_id=perfil_id,
    )

def criar_configuracao(thread_id: str) -> dict:
    """Monta a configuração exigida pelo checkpointer."""
    if not thread_id or not thread_id.strip():
        raise ValueError("thread_id deve ser informado.")

    return {
        "configurable": {
            "thread_id": thread_id.strip(),
        }
    }

def limpar_memoria(thread_id: str) -> None:
    """Apaga todos os checkpoints associados à conversa."""
    if thread_id and thread_id.strip():
        CHECKPOINTER.delete_thread(thread_id.strip())
        with _LOCK:
            for chave in list(_HISTORICOS):
                if chave[0] == thread_id.strip():
                    del _HISTORICOS[chave]


def ler_historico(chave: tuple[str, str, str]) -> list[BaseMessage]:
    with _LOCK:
        turno = _HISTORICOS.get(chave)
        if turno is None:
            return []
        _HISTORICOS.move_to_end(chave)
        return list(turno)


def guardar_turno(chave: tuple[str, str, str], pergunta: HumanMessage, resposta: AIMessage) -> None:
    turno = [HumanMessage(content=pergunta.text), AIMessage(content=resposta.text)]
    with _LOCK:
        if any(len(mensagem.text) > _MAX_TEXTO for mensagem in turno):
            # Um turno parcial deixaria datas, valores ou referências fora do contexto.
            _HISTORICOS.pop(chave, None)
            return
        _HISTORICOS[chave] = [*_HISTORICOS.get(chave, ()), *turno][-_MAX_MENSAGENS:]
        _HISTORICOS.move_to_end(chave)
        if len(_HISTORICOS) > _MAX_CONVERSAS:
            _HISTORICOS.popitem(last=False)

def _normalizar_identificador(valor: str) -> str:
    normalizado = valor.strip().replace(" ", "-")
    normalizado = _CARACTERES_INVALIDOS.sub("-", normalizado)
    return normalizado.strip("-")
