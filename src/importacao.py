from __future__ import annotations

import csv
import re
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import pandas as pd
from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from roteamento import normalizar
from schemas import TipoMovimentacao

MAX_BYTES = 5 * 1024**2
MAX_LINHAS = 10_000
MAX_COLUNAS = 30
_MAX_XLSX_EXPANDIDO = 40 * 1024**2
_MAX_PARTES_XLSX = 300

CAMPOS = {
    "data": ("Data", "data transacao", "data movimentacao"),
    "valor": ("Valor", "montante", "quantia", "valor r$"),
    "descricao": ("Descrição", "historico", "lancamento"),
    "tipo": ("Tipo", "movimento", "entrada saida"),
    "categoria": ("Categoria", "grupo"),
    "subcategoria": ("Subcategoria",),
    "recorrente": ("Recorrente", "recorrencia"),
    "essencial": ("Essencial",),
    "forma_pagamento": ("Forma de pagamento", "forma pagamento"),
}
OBRIGATORIOS = {"data", "valor"}


class ErroImportacao(ValueError):
    """Arquivo ou mapeamento inválido."""


def _rotulo(texto: str) -> str:
    return normalizar(re.sub(r"[_/]+", " ", texto))


def sugerir_colunas(colunas: list[str]) -> dict[str, str]:
    por_rotulo = {_rotulo(coluna): coluna for coluna in colunas}
    return {
        campo: por_rotulo[alias]
        for campo, nomes in CAMPOS.items()
        if (alias := next((_rotulo(nome) for nome in nomes if _rotulo(nome) in por_rotulo), None)) is not None
    }


def _ler_csv(conteudo: bytes) -> list[tuple]:
    try:
        texto = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = conteudo.decode("cp1252")
    if "\x00" in texto:
        raise ErroImportacao("O CSV contém caracteres inválidos.")
    cabecalho = next((linha for linha in texto.splitlines() if linha.strip()), "")
    separador = max(
        (";", ",", "\t"),
        key=lambda candidato: len(next(csv.reader([cabecalho], delimiter=candidato), [])),
    )
    leitor = csv.reader(StringIO(texto, newline=""), delimiter=separador, strict=True)
    linhas = []
    for numero, linha in enumerate(leitor, 1):
        if numero > MAX_LINHAS + 1 or len(linha) > MAX_COLUNAS:
            raise ErroImportacao(f"O arquivo excede {MAX_LINHAS} linhas ou {MAX_COLUNAS} colunas.")
        if any(celula.strip() for celula in linha):
            linhas.append(tuple(linha))
    return linhas


def _ler_xlsx(conteudo: bytes) -> list[tuple]:
    buffer = BytesIO(conteudo)
    with ZipFile(buffer) as pacote:
        partes = pacote.infolist()
        if len(partes) > _MAX_PARTES_XLSX or sum(parte.file_size for parte in partes) > _MAX_XLSX_EXPANDIDO:
            raise ErroImportacao("O XLSX excede o limite de conteúdo descompactado.")
        if any(parte.flag_bits & 1 or parte.filename.lower().endswith("vbaproject.bin") for parte in partes):
            raise ErroImportacao("Envie um XLSX sem criptografia ou macros.")
        if "xl/workbook.xml" not in pacote.namelist():
            raise ErroImportacao("O arquivo não contém uma pasta de trabalho XLSX.")
    buffer.seek(0)
    livro = load_workbook(buffer, read_only=True, data_only=False, keep_links=False)
    try:
        if not livro.worksheets:
            raise ErroImportacao("O XLSX não possui abas de dados.")
        aba = livro.worksheets[0]
        aba.reset_dimensions()
        linhas = []
        for numero, linha in enumerate(aba.iter_rows(), 1):
            if numero > MAX_LINHAS + 1 or len(linha) > MAX_COLUNAS:
                raise ErroImportacao(f"O arquivo excede {MAX_LINHAS} linhas ou {MAX_COLUNAS} colunas.")
            if any(celula.data_type == "f" for celula in linha):
                raise ErroImportacao(f"A linha {numero} contém fórmulas. Exporte os valores calculados.")
            valores = tuple(celula.value for celula in linha)
            if any(valor is not None for valor in valores):
                linhas.append(valores)
        return linhas
    finally:
        livro.close()


def ler_arquivo(nome: str, conteudo: bytes) -> pd.DataFrame:
    if not 0 < len(conteudo) <= MAX_BYTES:
        raise ErroImportacao("Envie um arquivo de até 5 MiB com pelo menos uma movimentação.")
    extensao = Path(nome).suffix.lower()
    if extensao not in {".csv", ".xlsx"}:
        raise ErroImportacao("Formatos aceitos: CSV e XLSX.")
    try:
        linhas = _ler_csv(conteudo) if extensao == ".csv" else _ler_xlsx(conteudo)
    except ErroImportacao:
        raise
    except (BadZipFile, DefusedXmlException, InvalidFileException, OSError, ValueError, csv.Error, KeyError, SyntaxError) as erro:
        raise ErroImportacao("Não foi possível ler o arquivo. Confira o formato e exporte novamente.") from erro
    if len(linhas) < 2:
        raise ErroImportacao("Informe um cabeçalho e pelo menos uma movimentação.")
    colunas = [str(valor).strip() if valor is not None else "" for valor in linhas[0]]
    if not all(colunas) or len({_rotulo(coluna) for coluna in colunas}) != len(colunas):
        raise ErroImportacao("O cabeçalho deve ter nomes de colunas preenchidos e distintos.")
    if extensao == ".csv" and any(len(linha) != len(colunas) for linha in linhas[1:]):
        raise ErroImportacao("Todas as linhas do CSV devem ter o mesmo número de campos do cabeçalho.")
    if any(len(linha) > len(colunas) for linha in linhas[1:]):
        raise ErroImportacao("Existem valores fora das colunas do cabeçalho.")
    registros = [dict(zip(colunas, linha)) for linha in linhas[1:]]
    return pd.DataFrame(registros, columns=colunas, dtype=object).where(lambda tabela: tabela.notna(), None)


def _valor_monetario(valor) -> Decimal:
    if isinstance(valor, bool) or valor is None:
        raise ValueError("Informe um valor monetário.")
    if isinstance(valor, (int, float, Decimal)):
        quantia = Decimal(str(valor))
    else:
        texto = re.sub(r"\s+", "", str(valor)).replace("R$", "").replace("−", "-")
        if texto.startswith("(") and texto.endswith(")"):
            texto = "-" + texto[1:-1]
        if re.fullmatch(r"[+-]?[0-9]{1,3}(?:\.[0-9]{3})+,[0-9]{1,2}", texto):
            texto = texto.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"[+-]?[0-9]{1,3}(?:,[0-9]{3})+\.[0-9]{1,2}", texto):
            texto = texto.replace(",", "")
        elif re.fullmatch(r"[+-]?[0-9]+(?:[.,][0-9]{1,2})?", texto):
            texto = texto.replace(",", ".")
        else:
            raise ValueError("Use um valor como 1234,00, 1.234,00 ou -49,90.")
        quantia = Decimal(texto)
    if not quantia.is_finite() or not 0 < abs(quantia) <= 10**9:
        raise ValueError("O valor deve ser diferente de zero e de até R$ 1 bilhão.")
    if quantia != quantia.quantize(Decimal("0.01")):
        raise ValueError("Use no máximo duas casas decimais.")
    return quantia


_TIPOS = {
    "entrada": "entrada", "receita": "entrada", "credito": "entrada",
    "saida": "saida", "despesa": "saida", "debito": "saida",
}


class MovimentacaoImportada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: date
    valor: Decimal
    descricao: str = Field(default="Sem descrição", max_length=200)
    tipo: TipoMovimentacao | None = None
    categoria: str = Field(default="Sem categoria", max_length=80)
    subcategoria: str = Field(default="", max_length=80)
    recorrente: bool = False
    essencial: bool = False
    forma_pagamento: str = Field(default="", max_length=80)

    @field_validator("data", mode="before")
    @classmethod
    def validar_data(cls, valor):
        if isinstance(valor, datetime):
            return valor.date()
        if isinstance(valor, date):
            return valor
        texto = str(valor).strip()
        for padrao, formato in ((r"[0-9]{4}-[0-9]{2}-[0-9]{2}", "%Y-%m-%d"), (r"[0-9]{2}/[0-9]{2}/[0-9]{4}", "%d/%m/%Y")):
            if re.fullmatch(padrao, texto):
                return datetime.strptime(texto, formato).date()
        raise ValueError("Use datas válidas em AAAA-MM-DD ou DD/MM/AAAA.")

    @field_validator("valor", mode="before")
    @classmethod
    def validar_valor(cls, valor):
        return _valor_monetario(valor)

    @field_validator("tipo", mode="before")
    @classmethod
    def validar_tipo(cls, valor):
        if valor is None:
            return None
        tipo = _TIPOS.get(normalizar(str(valor)))
        if tipo is None:
            raise ValueError("Use entrada/receita/crédito ou saída/despesa/débito.")
        return tipo

    @field_validator("recorrente", "essencial", mode="before")
    @classmethod
    def validar_marcador(cls, valor):
        marcador = normalizar(str(valor))
        if marcador in {"1", "sim", "s", "true"}:
            return True
        if marcador in {"0", "nao", "n", "false"}:
            return False
        raise ValueError("Use sim/não, true/false ou 1/0.")

    @model_validator(mode="after")
    def classificar_sinal(self) -> MovimentacaoImportada:
        if self.tipo is None:
            self.tipo = TipoMovimentacao("saida" if self.valor < 0 else "entrada")
        if self.tipo == TipoMovimentacao("entrada") and self.valor < 0:
            raise ValueError("O sinal negativo é incompatível com uma entrada.")
        self.valor = abs(self.valor)
        return self


def preparar_movimentacoes(origem: pd.DataFrame, mapeamento: dict[str, str]) -> pd.DataFrame:
    if OBRIGATORIOS - mapeamento.keys() or mapeamento.keys() - CAMPOS.keys():
        raise ErroImportacao("Mapeie as colunas de data e valor.")
    colunas = list(mapeamento.values())
    if len(set(colunas)) != len(colunas) or not set(colunas) <= set(origem.columns):
        raise ErroImportacao("Associe cada campo a uma coluna distinta do arquivo.")
    dados = origem[colunas].rename(columns={coluna: campo for campo, coluna in mapeamento.items()})
    registros, erros = [], []
    for numero, linha in enumerate(dados.to_dict("records"), 1):
        registro = {
            campo: valor.strip() if isinstance(valor, str) else valor
            for campo, valor in linha.items()
            if valor is not None and (not isinstance(valor, str) or valor.strip())
        }
        for campo in {"descricao", "categoria", "subcategoria", "forma_pagamento"} & registro.keys():
            registro[campo] = str(registro[campo])
        if "tipo" in mapeamento and "tipo" not in registro:
            erros.append(f"Movimentação {numero} — tipo: preencha o campo mapeado.")
            if len(erros) >= 8:
                break
            continue
        try:
            item = MovimentacaoImportada.model_validate(registro).model_dump(mode="json")
            item["valor"] = float(item["valor"])
            registros.append(item)
        except ValidationError as erro:
            for detalhe in erro.errors(include_input=False)[:8 - len(erros)]:
                campo = ".".join(str(parte) for parte in detalhe["loc"]) or "registro"
                erros.append(f"Movimentação {numero} — {campo}: {detalhe['msg']}")
            if len(erros) >= 8:
                break
    if erros:
        raise ErroImportacao("\n".join(erros))
    if not registros:
        raise ErroImportacao("O arquivo não contém movimentações válidas.")
    return pd.DataFrame.from_records(registros)
