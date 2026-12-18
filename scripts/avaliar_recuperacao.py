import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

raiz = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(raiz / "src"))

from avaliacao_recuperacao import avaliar

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ollama", action="store_true")
    resultado = avaliar(parser.parse_args().ollama)
    pasta = raiz / "artifacts" / "recuperacao"
    pasta.mkdir(exist_ok=True, parents=True)
    destino = pasta / f"{resultado['versao']}-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    with destino.open("x", encoding="utf-8") as arquivo:
        json.dump(resultado, arquivo, indent=2, ensure_ascii=False)
    print(destino)
    for nome, linha in resultado["teste"].items():
        print(nome, linha.get("metricas", linha.get("erro")))
