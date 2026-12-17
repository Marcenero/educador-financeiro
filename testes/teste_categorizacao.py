from collections import Counter

import pytest

from avaliacao_categorias import avaliar, cenarios
from categorizacao import SEM_CATEGORIA, TERMOS, limpar, sugerir


def teste_normalizacao_prioridade_e_similaridade():
    assert limpar("  PGTO*FARMÁCIA   - 091  ") == "pgto farmacia"
    assert sugerir("Cinema", "Meu lazer").categoria == "Meu lazer"
    assert sugerir("Cinema", "Meu lazer", manual="Cultura").categoria == "Cultura"
    assert sugerir("UBER EATS 01").categoria == "alimentacao"
    assert sugerir("Uber viagem").categoria == "transporte"
    assert sugerir("PIX SUPERMKT").categoria == "alimentacao"
    assert sugerir("Salário").categoria == "renda"
    assert sugerir("Conta de luz").categoria == "moradia"
    assert sugerir("Supermercdo Centro", aproximada=False).revisao
    sugestao = sugerir("Supermercdo Centro")
    assert sugestao.origem == "similaridade" and 90 <= sugestao.score < 100
    assert sugestao.categoria == "alimentacao"


@pytest.mark.parametrize("texto", [
    "PIX 4321", "Mercado Pago", "Transferência aluguel", "TED mesma titularidade",
    "Fatura cartão", "Estorno Uber", "Farmácia restaurante", "Restaurane estacionament",
    "Sem descrição", "Loja desconhecida", "SupermercadosXYZ",
])
def teste_abstencao(texto):
    resultado = sugerir(texto)
    assert resultado.revisao and resultado.categoria == SEM_CATEGORIA


def teste_corpus_sem_vazamento_e_comparativo():
    grupos, descricoes = set(), set()
    for parte, casos in cenarios().items():
        atuais = {limpar(base) for _, _, base in casos}
        assert grupos.isdisjoint(atuais)
        grupos.update(atuais)
        distribuicao = Counter(c for _, c, _ in casos)
        assert set(TERMOS) <= distribuicao.keys()
        assert len(set(distribuicao.values())) > 1
        for descricao, _, _ in casos:
            assert limpar(descricao) not in descricoes
            descricoes.add(limpar(descricao))
    resultado = avaliar()
    for parte, tabela in resultado["resultados"].items():
        assert len(tabela) == 7
        for medidas in tabela.values():
            assert sum(map(sum, medidas["matriz"])) == resultado["tamanhos"][parte]
            assert medidas["cobertura"] + medidas["abstencao"] == pytest.approx(1)
        assert tabela["Híbrido"]["indevidos"] == 0
        assert tabela["Híbrido"]["f1_macro"] > tabela["Regras"]["f1_macro"]
