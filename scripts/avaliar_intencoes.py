"""Grava uma rodada sintética sem substituir resultados anteriores."""
from datetime import datetime
import json
from pathlib import Path
import sys

raiz = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(raiz / "src"))

from avaliacao_intencoes import avaliar


if __name__ == "__main__":
    resultado = avaliar()
    pasta = raiz / "artifacts" / "intencoes"
    pasta.mkdir(exist_ok=True, parents=True)
    destino = pasta / f"{resultado['versao']}-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    with destino.open("x", encoding="utf-8") as arquivo:
        json.dump(resultado, arquivo, ensure_ascii=False, indent=2)
    print(destino, resultado["tamanhos"])
    for parte in ("validacao", "teste"):
        for nome, linha in resultado[parte]["classificacao"].items():
            print(parte, nome, *(v for k, v in linha.items() if k != "erros"))
        print({k: v for k, v in resultado[parte]["execucao"].items() if k != "inspecao"})
