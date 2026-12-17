"""Gera um novo relatório local sem sobrescrever experimentos anteriores."""
import json
from datetime import datetime
from pathlib import Path
import sys

raiz = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(raiz / "src"))

from avaliacao_categorias import avaliar

if __name__ == "__main__":
    relatorio = avaliar()
    pasta = raiz / "artifacts" / "categorias"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{relatorio['versao']}-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    with destino.open("x", encoding="utf-8") as arquivo:
        json.dump(relatorio, arquivo, ensure_ascii=False, indent=2)
    print(destino, relatorio["tamanhos"])
    for parte, resultados in relatorio["resultados"].items():
        for nome, linha in resultados.items():
            print(parte, nome, *(v for k, v in linha.items() if k != "matriz"))
