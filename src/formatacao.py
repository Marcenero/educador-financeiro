from __future__ import annotations

import re
from html import escape
from typing import Any


def moeda(valor: float) -> str:
    numero = f"{abs(valor):,.2f}".translate(str.maketrans(",.", ".,"))
    sinal = "-" if valor < 0 else ""
    return f"{sinal}R$ {numero}"


def formatar_dados(dados: Any, nivel: int = 0) -> str:
    """Apresenta os dados estruturados dos serviços sem reprocessar valores."""
    if isinstance(dados, dict):
        linhas = []
        prefixo = "  " * nivel
        campos = {chave: valor for chave, valor in dados.items()
                  if chave not in {"cliente_id", "tipo_resultado", "fonte", "transacoes"}}
        for chave, valor in list(campos.items())[:50]:
            rotulo = _texto_markdown(chave.replace("_", " ").capitalize())
            if isinstance(valor, (dict, list)):
                linhas.append(f"{prefixo}- **{rotulo}**\n{formatar_dados(valor, nivel + 1)}")
            else:
                exibicao = _formatar_campo(chave, valor)
                linhas.append(f"{prefixo}- **{rotulo}** — {exibicao}")
        if len(campos) > 50:
            linhas.append(f"{prefixo}- Mais {len(campos) - 50} campos.")
        return "\n".join(linhas) or f"{prefixo}- Sem registros."
    if isinstance(dados, list):
        blocos = [formatar_dados(item, nivel) for item in dados[:20]]
        if len(dados) > 20:
            blocos.append("  " * nivel + f"- Mais {len(dados) - 20} registros.")
        return "\n\n".join(blocos) or "  " * nivel + "- Sem registros."
    return _texto_markdown(str(dados))


def _formatar_campo(chave: str, valor: Any) -> str:
    if valor is None:
        return "sem informação"
    if isinstance(valor, bool):
        return "sim" if valor else "não"
    if isinstance(valor, float):
        if "percentual" in chave or "taxa" in chave:
            return f"{valor:.2f}%".replace(".", ",")
        return moeda(valor)
    return _texto_markdown(str(valor))


def _texto_markdown(valor: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()#!|])", r"\\\1", escape(" ".join(valor.split()), quote=False))
