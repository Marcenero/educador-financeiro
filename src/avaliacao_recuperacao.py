"""Avaliação fechada em perguntas sintéticas, sem consultar sessões."""
import csv
from math import log2
from pathlib import Path
from statistics import mean, median
from time import perf_counter, process_time

from conhecimento import CONTEUDOS
from recuperacao import LIMIAR, MODELO, buscar

VERSAO = "recuperacao-v1"
K = 2


def metricas(linhas):
    positivas = [r for r in linhas if r["alvos"]]
    negativas = [r for r in linhas if not r["alvos"]]
    medidas = []
    for r in positivas:
        relevantes = set(r["alvos"])
        pos = [d["posição"] for d in r["documentos"] if d["id"] in relevantes]
        dcg = sum(1 / log2(p + 1) for p in pos)
        ideal = sum(1 / log2(p + 2) for p in range(min(K, len(relevantes))))
        medidas.append((len(pos) / K, len(pos) / len(relevantes),
                        1 / pos[0] if pos else 0, dcg / ideal))
    return {
        **dict(zip(("P@2", "Recall@2", "MRR@2", "nDCG@2"),
                   [round(mean(col), 4) for col in zip(*medidas)])),
        "recusas corretas": sum(not r["documentos"] for r in negativas),
        "negativas": len(negativas),
        "mediana ms": round(median(r["ms"] for r in linhas), 2),
        "máximo ms": round(max(r["ms"] for r in linhas), 2),
        "CPU Python ms": round(sum(r["cpu"] for r in linhas), 2),
        "matriz bytes": max(r["bytes"] for r in linhas),
    }


def avaliar(ollama=False):
    with (Path(__file__).resolve().parents[1] / "dados" / f"{VERSAO}.csv").open(encoding="utf-8") as f:
        perguntas = list(csv.DictReader(f, delimiter=";"))
    metodos = {"BM25": ("bm25", False), "Lexical": ("lexical", False)}
    if ollama:
        metodos.update({"Semântica": ("semantica", False), "Híbrida": ("hibrida", False),
                        "Semântica por frase": ("semantica", True)})
    saida = {"versao": VERSAO, "modelo": MODELO if ollama else None, "limiar": LIMIAR,
             "acervo": {d.id: d.versao for d in CONTEUDOS}}
    for grupo in ("ajuste", "teste"):
        resultados = saida[grupo] = {}
        for nome, (metodo, frases) in metodos.items():
            linhas = []
            for caso in perguntas:
                if caso["divisao"] != grupo:
                    continue
                inicio, cpu = perf_counter(), process_time()
                res = buscar(caso["pergunta"], metodo, K, frases=frases)
                if res.fallback:
                    break
                linhas.append({
                    "ms": (perf_counter() - inicio) * 1000, "cpu": (process_time() - cpu) * 1000,
                    "bytes": res.bytes_indice, "pergunta": caso["pergunta"],
                    "alvos": caso["relevantes"].split(",") if caso["relevantes"] else [],
                    "documentos": [{"posição": i, "id": item.documento.id,
                                    "título": item.documento.titulo, "fonte": item.documento.fonte,
                                    "score": item.score} for i, item in enumerate(res.itens, 1)]
                })
            else:
                resultados[nome] = {"metricas": metricas(linhas), "casos": linhas}
                continue
            resultados[nome] = {"erro": "Embedding indisponível ou inválido. Rodada descartada."}
    return saida
