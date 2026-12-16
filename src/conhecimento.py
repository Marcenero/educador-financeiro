from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass

from roteamento import normalizar


@dataclass(frozen=True)
class Conteudo:
    titulo: str
    texto: str
    fonte: str
    termos: tuple[str, ...]


CONTEUDOS = (
    Conteudo("Reserva de emergência", "É o dinheiro separado para despesas inesperadas ou perda de renda. Um orçamento ajuda a estimar os gastos que a reserva deve cobrir. Considere a facilidade de resgate ao avaliar onde guardar a reserva.",
             "https://www.bcb.gov.br/cidadaniafinanceira/lidando-imprevistos", ("reserva de emergencia", "fundo de emergencia")),
    Conteudo("Orçamento pessoal", "Registre receitas e despesas, agrupe os gastos e compare os totais. O saldo do orçamento mostra quanto sobrou ou faltou no período e ajuda a planejar pagamentos e metas.",
             "https://www.bcb.gov.br/meubc/faqs/s/educacao-financeira-sub", ("orcamento pessoal", "orcamento")),
    Conteudo("Liquidez", "Liquidez descreve a facilidade e a rapidez de converter um ativo em dinheiro. Observe o prazo de resgate, eventuais períodos de carência e o risco de perda na venda.",
             "https://www.gov.br/investidor/pt-br/investir/antes-de-investir/entenda-as-caracteristicas-dos-investimentos/liquidez", ("liquidez",)),
    Conteudo("Juros compostos", "Ao fim de cada período, os juros se somam ao principal. No período seguinte, os juros incidem sobre esse novo saldo. O mesmo mecanismo pode aumentar tanto o rendimento de uma aplicação quanto o custo de uma dívida.",
             "https://www.bcb.gov.br/meubc/faqs/s/calculadora-do-cidadao", ("juros compostos", "juros sobre juros")),
)
_POR_TERMO = {termo: item for item in CONTEUDOS for termo in item.termos}
_DEFINICAO = re.compile(r"(?:/conceito |o que (?:e|sao) |o que significa |explique (?:em uma frase )?(?:o que e )?)?(?:(?:um|uma|o|a|os|as) )?(.+)")


def recuperar(pergunta: str) -> list[Conteudo]:
    texto = normalizar(pergunta).rstrip("?.!")
    definicao = _DEFINICAO.fullmatch(texto)
    if not definicao:
        return []
    termos = definicao[1].split(" e ")
    if any(termo not in _POR_TERMO for termo in termos):
        return []
    candidatos = {_POR_TERMO[termo] for termo in termos}
    try:
        with closing(sqlite3.connect(":memory:")) as conexao:
            conexao.execute("CREATE VIRTUAL TABLE base USING fts5(termos, tokenize='unicode61 remove_diacritics 2')")
            conexao.executemany(
                "INSERT INTO base(rowid, termos) VALUES (?, ?)",
                [(indice, " ".join(item.termos)) for indice, item in enumerate(CONTEUDOS, 1)],
            )
            consulta = " OR ".join(f'"{termo}"' for termo in termos)
            linhas = conexao.execute("SELECT rowid FROM base WHERE base MATCH ? ORDER BY bm25(base), rowid", (consulta,))
            return [CONTEUDOS[linha - 1] for (linha,) in linhas if CONTEUDOS[linha - 1] in candidatos]
    except sqlite3.OperationalError as erro:
        if "no such module: fts5" not in str(erro):
            raise
        return [item for item in CONTEUDOS if item in candidatos]
