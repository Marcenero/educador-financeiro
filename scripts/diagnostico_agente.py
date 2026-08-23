from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"

sys.path.insert(0, str(SRC))

from agent import criar_agente_financeiro
from memoria import criar_configuracao

agente = criar_agente_financeiro("CLI-0001")

resultado = agente.invoke(
    {
        "messages": [
            {
                "role": "user",
                "content": "Quanto entrou no período?",
            }
        ]
    },
    config=criar_configuracao(
        "diagnostico-entradas-cli0001"
    ),
)

print()
print("=" * 70)
print("DIAGNÓSTICO")
print("=" * 70)

for i, mensagem in enumerate(resultado["messages"]):

    print()
    print(
        f"[{i}] {type(mensagem).__name__}"
    )

    tool_calls = getattr(
        mensagem,
        "tool_calls",
        None,
    )

    if tool_calls:
        print("TOOL CALLS:")

        for chamada in tool_calls:
            print(chamada)

    if type(mensagem).__name__ == "ToolMessage":
        print("RETORNO DA FERRAMENTA:")
        print(mensagem.content)

    if type(mensagem).__name__ == "AIMessage":
        if not tool_calls:
            print("RESPOSTA DO MODELO:")
            print(mensagem.content)