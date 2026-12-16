"""Leitura dos resultados históricos, inclusive execuções parciais."""
import json
from pathlib import Path

from lab_experimentos import RAIZ_BENCHMARKS
from scripts.benchmark_relatorios import ler_tentativas, resumir

EXPORTAVEIS = {
    "resumo.md": "text/markdown",
    "resumo.csv": "text/csv",
    "resumo.json": "application/json",
    "tentativas.jsonl": "application/x-ndjson",
    "ambiente.json": "application/json",
    "por_rota_complexidade.json": "application/json",
    "evidencias.json": "application/json",
    "integracoes.json": "application/json",
    "execucao.json": "application/json",
    "falhas_operacionais.json": "application/json",
}


def listar_execucoes(raiz=None):
    raiz = (raiz or RAIZ_BENCHMARKS).resolve()
    manifestos = [p for p in raiz.rglob("ambiente.json") if p.resolve().is_relative_to(raiz)]
    return [p.parent for p in sorted(manifestos, key=lambda p: (p.stat().st_mtime, str(p)), reverse=True)]


def ler_json(pasta, nome, padrao=None):
    caminho = pasta / nome
    if caminho.is_symlink() or not caminho.is_file():
        return padrao
    return json.loads(caminho.read_text(encoding="utf-8"))


def ler_resumo(pasta):
    resumo = ler_json(pasta, "resumo.json")
    return resumo if resumo is not None else resumir(ler_tentativas(pasta))


def nome_execucao(pasta: Path):
    try:
        return pasta.relative_to(RAIZ_BENCHMARKS).as_posix()
    except ValueError:
        return pasta.name
