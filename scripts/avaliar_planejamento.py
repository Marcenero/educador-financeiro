import argparse
from pathlib import Path
import sys

raiz = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(raiz / "src"), str(raiz)]

from avaliacao_planos import avaliar, salvar, ESTRATEGIAS

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--modelo")
    parser.add_argument("--grupo", choices=["ajuste", "teste"], default="teste")
    parser.add_argument("--estrategia", choices=ESTRATEGIAS, action="append")
    parser.add_argument("--cenario", action="append")
    args = parser.parse_args()
    metodos = args.estrategia or (ESTRATEGIAS if args.modelo else ESTRATEGIAS[:2])
    rel = avaliar(metodos, args.modelo, args.grupo, args.cenario)
    print(salvar(rel))
    for nome, resultado in rel["estrategias"].items():
        print(nome, resultado["metricas"])
