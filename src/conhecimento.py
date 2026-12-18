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
    id: str
    sinonimos: tuple[str, ...]
    versao: int = 1
    revisao: str = "2026-12-18"


CONTEUDOS = (
    Conteudo("Reserva de emergência", "É o dinheiro separado para despesas inesperadas ou perda de renda. Um orçamento ajuda a estimar os gastos que a reserva deve cobrir. Considere a facilidade de resgate ao avaliar onde guardar a reserva.",
             "https://www.bcb.gov.br/cidadaniafinanceira/lidando-imprevistos", ("reserva de emergencia", "fundo de emergencia"),
             "reserva", ("reserva para imprevistos", "colchao financeiro", "reserva emergencial", "fundo para imprevistos", "dinheiro para emergencias", "gastos inesperados")),
    Conteudo("Orçamento pessoal", "Registre receitas e despesas, agrupe os gastos e compare os totais. O saldo do orçamento mostra quanto sobrou ou faltou no período e ajuda a planejar pagamentos e metas.",
             "https://www.bcb.gov.br/meubc/faqs/s/educacao-financeira-sub", ("orcamento pessoal", "orcamento"),
             "orcamento", ("orcamento familiar", "controle financeiro", "organizar as financas", "planejamento de gastos", "controlar gastos", "organizar receitas e despesas")),
    Conteudo("Liquidez", "Liquidez descreve a facilidade e a rapidez de converter um ativo em dinheiro. Observe o prazo de resgate, eventuais períodos de carência e o risco de perda na venda.",
             "https://www.gov.br/investidor/pt-br/investir/antes-de-investir/entenda-as-caracteristicas-dos-investimentos/liquidez", ("liquidez",),
             "liquidez", ("facilidade de resgate", "prazo de resgate", "converter um ativo em dinheiro", "resgate rapido", "rapidez de resgate")),
    Conteudo("Juros compostos", "Ao fim de cada período, os juros se somam ao principal. No período seguinte, os juros incidem sobre esse novo saldo. O mesmo mecanismo pode aumentar tanto o rendimento de uma aplicação quanto o custo de uma dívida.",
             "https://www.bcb.gov.br/meubc/faqs/s/calculadora-do-cidadao", ("juros compostos", "juros sobre juros"),
             "juros", ("capitalizacao composta", "juro composto", "rendimentos sobre rendimentos", "juros acumulados")),
    Conteudo("Inflação", "Quando os preços de bens e serviços sobem de forma generalizada, uma mesma quantia compra menos. Índices como o IPCA acompanham a variação dos preços de uma cesta de consumo.",
             "https://www.bcb.gov.br/controleinflacao/oqueinflacao", ("inflacao",),
             "inflacao", ("perda de poder de compra", "aumento geral dos precos", "alta dos precos", "dinheiro perde valor", "ipca")),
    Conteudo("Diversificação", "Distribuir uma carteira entre ativos com riscos diferentes reduz a dependência do desempenho de um único investimento. A diversificação não elimina a possibilidade de perdas.",
             "https://www.gov.br/investidor/pt-br/penso-logo-invisto/nocoes-fundamentais-de-investimento-construindo-um-futuro-financeiro-solido",
             ("diversificacao",), "diversificacao", ("diversificar investimentos", "diversificar a carteira", "distribuir o risco", "concentracao de risco")),
)
_POR_TERMO = {termo: item for item in CONTEUDOS for termo in item.termos}
_DEFINICAO = re.compile(r"(?:/conceito |o que (?:e|sao) |o que significa |explique (?:em uma frase )?(?:o que e )?)?(?:(?:um|uma|o|a|os|as) )?(.+)")


def bm25_original(pergunta: str) -> list[tuple[Conteudo, float]]:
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
            linhas = conexao.execute("SELECT rowid, bm25(base) FROM base WHERE base MATCH ? ORDER BY bm25(base), rowid", (consulta,))
            return [(CONTEUDOS[linha - 1], -nota) for linha, nota in linhas if CONTEUDOS[linha - 1] in candidatos]
    except sqlite3.OperationalError as erro:
        if "no such module: fts5" not in str(erro):
            raise
        return [(item, 0.0) for item in CONTEUDOS if item in candidatos]


def recuperar(pergunta: str) -> list[Conteudo]:
    from recuperacao import buscar
    return [item.documento for item in buscar(pergunta).itens]
