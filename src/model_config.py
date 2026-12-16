from __future__ import annotations

import os
from urllib.parse import urlsplit

from dotenv import load_dotenv
from langchain_ollama import ChatOllama

load_dotenv()

DEFAULT_MODEL = "qwen3:4b-instruct"
DEFAULT_BASE_URL = "http://localhost:11434"

def modelo_efetivo(modelo: str | None = None) -> str:
    return modelo or os.getenv("OLLAMA_MODEL") or DEFAULT_MODEL


def endereco_ollama_local(base_url: str | None = None) -> str:
    endereco = (base_url or os.getenv("OLLAMA_BASE_URL", DEFAULT_BASE_URL)).rstrip("/")
    url = urlsplit(endereco)
    if (url.scheme not in {"http", "https"} or url.hostname not in {"localhost", "127.0.0.1", "::1"}
            or url.username or url.password or url.path or url.query or url.fragment):
        raise ValueError("Configure OLLAMA_BASE_URL com um endereço de loopback do Ollama.")
    return endereco


def criar_modelo_ollama(modelo: str | None = None, **opcoes) -> ChatOllama:
    """Cria e configura o modelo local usado pelo MVP"""
    modelo = modelo_efetivo(modelo)
    familia = modelo.rsplit("/", 1)[-1].split(":", 1)[0]
    configuracao = dict(
        model=modelo,
        base_url=endereco_ollama_local(opcoes.pop("base_url", None)),
        temperature=float(opcoes.pop("temperature", os.getenv("OLLAMA_TEMPERATURE", "0"))),
        num_ctx=int(opcoes.pop("num_ctx", os.getenv("OLLAMA_NUM_CTX", "4096"))),
        num_predict=int(opcoes.pop("num_predict", os.getenv("OLLAMA_NUM_PREDICT", "500"))),
        reasoning="low" if familia == "gpt-oss" else False,
        client_kwargs={"timeout": 90, "trust_env": False, "follow_redirects": False},
    )
    return ChatOllama(**(configuracao | opcoes))
