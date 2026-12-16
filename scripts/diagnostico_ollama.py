from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from model_config import DEFAULT_BASE_URL, DEFAULT_MODEL, criar_modelo_ollama

BASE_URL = os.getenv("OLLAMA_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
MODEL = os.getenv("OLLAMA_MODEL", DEFAULT_MODEL)

def verificar_servidor() -> dict:
    url = f"{BASE_URL}/api/tags"

    try:
        with urllib.request.urlopen(url, timeout=5) as resposta:
            return json.loads(resposta.read().decode("utf-8"))
    except urllib.error.URLError as erro:
        raise RuntimeError(
            f"Não foi possível acessar o Ollama em {BASE_URL}. "
            "Confirme se o aplicativo está aberto."
        ) from erro

def main() -> int:
    try:
        dados = verificar_servidor()
    except RuntimeError as erro:
        print(erro)
        return 1
    modelos = [
        item.get("name", "")
        for item in dados.get("models", [])
    ]

    print("Servidor Ollama acessível.")
    print("Modelos instalados:")

    if modelos:
        for nome in modelos:
            print(f"- {nome}")
    else:
        print("- nenhum")

    nome_esperado = MODEL if ":" in MODEL.rsplit("/", 1)[-1] else f"{MODEL}:latest"
    if MODEL not in modelos and nome_esperado not in modelos:
        print(f"\nModelo {MODEL!r} não encontrado.")
        print(f"Execute: ollama pull {MODEL}")
        return 0

    modelo = criar_modelo_ollama()
    resposta = modelo.invoke("Responda apenas com OK.")

    print("\nTeste LangChain:")
    print(resposta.content)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
