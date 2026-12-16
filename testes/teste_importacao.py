from datetime import date
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from openpyxl import Workbook

import importacao
from importacao import ErroImportacao, ler_arquivo, preparar_movimentacoes, sugerir_colunas
from servicos.servico_transacoes import calcular_resumo_financeiro


def teste_exemplo_entrega_balanco_com_periodo_e_campos_mapeados():
    caminho = Path(__file__).resolve().parents[1] / "dados" / "exemplo_importacao.csv"
    brutos = ler_arquivo(caminho.name, caminho.read_bytes())
    dados = preparar_movimentacoes(brutos, sugerir_colunas(list(brutos.columns)))
    resumo = calcular_resumo_financeiro(dados)
    assert resumo["saldo"] == 4308.50
    assert resumo["periodo_inicial"] == "05/01/2026"
    assert dados.loc[2, "categoria"] == "Alimentação"
    assert bool(dados.loc[1, "recorrente"])


def teste_csv_mapeamento_manual_com_sinal_e_acentos():
    arquivo = 'DIA;QUANTIA;TEXTO\n31/01/2026;R$ 1.500,30;Salário\n2026-02-01;(49,90);Farmácia\n'.encode("cp1252")
    tabela = ler_arquivo("extrato.csv", arquivo)
    dados = preparar_movimentacoes(tabela, {"data": "DIA", "valor": "QUANTIA", "descricao": "TEXTO"})
    assert dados["data"].tolist() == ["2026-01-31", "2026-02-01"]
    assert dados["tipo"].tolist() == ["entrada", "saida"]
    assert dados["valor"].tolist() == [1500.30, 49.90]
    assert dados["categoria"].tolist() == ["Sem categoria", "Sem categoria"]
    assert dados["descricao"].tolist() == ["Salário", "Farmácia"]


def _xlsx(*linhas) -> bytes:
    livro = Workbook()
    for linha in linhas:
        livro.active.append(linha)
    destino = BytesIO()
    livro.save(destino)
    livro.close()
    return destino.getvalue()


def teste_xlsx_datas_e_numeros_nativos():
    tabela = ler_arquivo("extrato.XLSX", _xlsx(("Data", "Valor", "Tipo"), (date(2026, 1, 31), 12.5, "débito")))
    dados = preparar_movimentacoes(tabela, sugerir_colunas(list(tabela.columns)))
    assert calcular_resumo_financeiro(dados)["saldo"] == -12.50


@pytest.mark.parametrize("linha, mensagem", [
    ("31/02/2026;12,00;entrada", "data"),
    ("01/02/2026;1.234;entrada", "valor"),
    ("01/02/2026;-1,20;entrada", "sinal negativo"),
    ("01/02/2026;0;saida", "diferente de zero"),
    ("01/02/2026;12,00;incerto", "tipo"),
    ("01/02/2026;12,00;", "preencha o campo"),
])
def teste_rejeita_linhas_invalidas_sem_importar_parcialmente(linha, mensagem):
    tabela = ler_arquivo("arquivo.csv", f"data;valor;tipo\n2026-02-01;12;saida\n{linha}".encode())
    with pytest.raises(ErroImportacao, match=mensagem):
        preparar_movimentacoes(tabela, sugerir_colunas(list(tabela.columns)))


def teste_rejeita_arquivo_invalido_e_limites(monkeypatch):
    with pytest.raises(ErroImportacao, match="XLSX"):
        ler_arquivo("arquivo.xls", b"data")
    with pytest.raises(ErroImportacao, match="não foi possível|Não foi possível"):
        ler_arquivo("arquivo.xlsx", b"arquivo corrompido")
    with pytest.raises(ErroImportacao, match="mesmo número"):
        ler_arquivo("arquivo.csv", b"data;valor\n2026-01-01;1;extra")
    with pytest.raises(ErroImportacao, match="fórmulas"):
        ler_arquivo("arquivo.xlsx", _xlsx(("data", "valor"), (date(2026, 1, 1), "=2+2")))
    monkeypatch.setattr(importacao, "MAX_LINHAS", 1)
    with pytest.raises(ErroImportacao, match="excede"):
        ler_arquivo("arquivo.csv", b"data;valor\n2026-01-01;1\n2026-01-02;2")
    monkeypatch.setattr(importacao, "MAX_BYTES", 20)
    with pytest.raises(ErroImportacao, match="5 MiB"):
        ler_arquivo("arquivo.csv", b"x" * 21)


def teste_rejeita_xlsx_com_conteudo_expandido_excessivo(monkeypatch):
    saida = BytesIO()
    with ZipFile(saida, "w", ZIP_DEFLATED) as arquivo:
        arquivo.writestr("xl/workbook.xml", "x" * 2000)
    monkeypatch.setattr(importacao, "_MAX_XLSX_EXPANDIDO", 1000)
    with pytest.raises(ErroImportacao, match="descompactado"):
        ler_arquivo("arquivo.xlsx", saida.getvalue())
