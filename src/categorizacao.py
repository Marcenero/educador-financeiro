"""Sugestões locais. Nenhum estado, aprendizado ou cache por descrição."""
from dataclasses import dataclass
import re

from rapidfuzz.fuzz import ratio
from rapidfuzz.process import extract

from roteamento import normalizar

TERMOS = {
    "alimentacao": "supermercado|mercado|restaurante|padaria|delivery|lanchonete|hortifruti|ifood|uber eats|pizzaria|cafeteria",
    "moradia": "aluguel|energia eletrica|conta de luz|internet|condominio|financiamento da casa|conta de agua",
    "saude": "farmacia|drogaria|academia|plano de saude|consulta medica|dentista|hospital",
    "lazer": "cinema|streaming|netflix|teatro|lazer|spotify",
    "compras": "vestuario|calcados|roupas|parcela notebook|eletrodomesticos",
    "transporte": "combustivel|gasolina|estacionamento|onibus|metro|transporte por aplicativo|pedagio|taxi",
    "investimento": "aporte reserva|aporte cdb|tesouro direto|aplicacao financeira",
    "trabalho": "coworking|software de design|material de escritorio",
    "imprevistos": "conserto do carro|manutencao do notebook|reparo emergencial",
    "educacao": "escola|faculdade|universidade|mensalidade escolar|curso|livraria",
    "dividas": "parcela emprestimo|cartao renegociado|renegociacao de divida|parcela de emprestimo",
    "renda": "salario|comissoes|freelance|recebimentos de projetos|venda de ilustracoes|folha de pagamento",
}
PADROES = {
    categoria: re.compile(r"\b(?:" + termos + r")\b")
    for categoria, termos in TERMOS.items()
}
APROXIMAVEIS = {
    termo: categoria for categoria, termos in TERMOS.items()
    for termo in termos.split("|") if " " not in termo and len(termo) >= 7
}
VOCABULARIO = tuple(APROXIMAVEIS)
MOVIMENTO = re.compile(
    r"\b(?:transferencia|transf|ted|doc|entre contas|mesma titularidade|estorno|reembolso|"
    r"resgate|fatura|saque|devolucao)\b"
)
SEM_CATEGORIA = "Sem categoria"


@dataclass(frozen=True)
class Sugestao:
    categoria: str
    origem: str
    motivo: str
    revisao: bool = False
    score: float | None = None


def limpar(descricao: str) -> str:
    texto = re.sub(r"[^a-z0-9]+", " ", normalizar(descricao))
    return " ".join(token for token in texto.split() if not token.isdigit())


def aproximar(texto: str) -> Sugestao:
    melhores = {}
    for palavra in texto.split():
        if len(palavra) < 6:
            continue
        for termo, nota, _ in extract(palavra, VOCABULARIO, scorer=ratio,
                                      limit=None, score_cutoff=82):
            classe = APROXIMAVEIS[termo]
            melhores[classe] = max(melhores.get(classe, 0), nota)
    if melhores:
        classe = max(melhores, key=melhores.get)
        nota = melhores.pop(classe)
        if nota >= 90 and nota - max(melhores.values(), default=0) >= 8:
            return Sugestao(classe, "similaridade", "Grafia semelhante", score=round(nota, 1))
        return Sugestao(SEM_CATEGORIA, "abstencao", "Semelhança inconclusiva", True, round(nota, 1))
    return Sugestao(SEM_CATEGORIA, "abstencao", "Descrição insuficiente", True)


def sugerir(descricao: str, informada: str = "", *, manual="", aproximada=True, regras=True) -> Sugestao:
    if manual:
        return Sugestao(manual, "manual", "Categoria confirmada")
    texto = limpar(descricao)
    movimento = MOVIMENTO.search(texto)
    if informada:
        motivo = "Confira a natureza do movimento" if movimento else "Categoria informada"
        return Sugestao(informada, "arquivo", motivo, bool(movimento))
    if movimento:
        return Sugestao(SEM_CATEGORIA, "abstencao", "Possível transferência ou ajuste", True)
    if regras:
        candidatas = {nome for nome, padrao in PADROES.items() if padrao.search(texto)}
        if re.search(r"\buber\b(?! eats\b)", texto):
            candidatas.add("transporte")
        if re.search(r"\b(?:supermkt|supermerc|restaur)\b", texto):
            candidatas.add("alimentacao")
        if len(candidatas) > 1 or re.search(r"\bmercado (?:pago|livre)\b", texto):
            return Sugestao(SEM_CATEGORIA, "abstencao", "Descrição ambígua", True)
        if candidatas:
            return Sugestao(candidatas.pop(), "regra", "Termo reconhecido")
    if aproximada:
        return aproximar(texto)
    return Sugestao(SEM_CATEGORIA, "abstencao", "Descrição insuficiente", True)
