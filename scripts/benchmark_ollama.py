"""Linha de comando do benchmark local do FinGuia."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.benchmark_motor import Configuracao, descobrir, executar_benchmark
from scripts.benchmark_relatorios import comparar


def _progresso(linha):
    detalhe = linha.get("motivo") or ", ".join(linha["falhas"])
    print(f"{linha['rodada']} {linha['modelo'] or 'referencia'} {linha['estrategia']} "
          f"{linha['carga']} {linha['caso']} | {linha['resultado']} {detalhe}", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("saida", nargs="?", type=Path, default=Path("artifacts/benchmark-ollama/execucoes"))
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument("--listar-modelos", action="store_true")
    modo.add_argument("--comparar", nargs=2, type=Path, metavar=("ANTERIOR", "ATUAL"))
    selecao = parser.add_mutually_exclusive_group()
    selecao.add_argument("--modelo", action="append", default=[], help="Tag local. Pode ser repetida.")
    selecao.add_argument("--todos", action="store_true", help="Avalia os modelos elegíveis instalados (padrão).")
    parser.add_argument("--suite", choices=("rapida", "completa"), default="completa")
    parser.add_argument("--ordem", choices=("fixa", "alternada"), default="fixa")
    parser.add_argument("--repeticoes", type=int, default=1)
    parser.add_argument("--integracoes", action="store_true")
    parser.add_argument("--temperatura", type=float, default=0)
    parser.add_argument("--contexto", type=int, default=4096)
    parser.add_argument("--tokens", type=int, default=500)
    parser.add_argument("--timeout", type=float, default=90, help="Timeout do cliente por chamada em segundos.")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
        sys.stderr.reconfigure(errors="backslashreplace")
    try:
        if args.listar_modelos:
            _, estado, inventario = descobrir()
            print(json.dumps({"ollama": estado, "modelos": [
                {k: v for k, v in ficha.items() if k != "metadados"} for ficha in inventario
            ]}, ensure_ascii=False, indent=2))
            return int(estado["status"] != "disponivel")
        if args.comparar:
            print(json.dumps(comparar(*args.comparar), ensure_ascii=False, indent=2))
            return 0
        config = Configuracao(**{k: getattr(args, k) for k in Configuracao.model_fields})
        destino = executar_benchmark(args.saida, config, args.modelo, progresso=_progresso)
    except (OSError, ValueError, RuntimeError) as erro:
        parser.error(str(erro))
    print(destino)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
