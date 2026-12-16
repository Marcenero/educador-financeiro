"""Agregação, exportação e comparação de artefatos."""
import csv
import json
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import mean, median, quantiles

CHAVES = ("modelo", "estrategia", "carga")
CONTAGENS = ("chamadas_llm", "acertos_numericos", "total_numericos",
             "ferramentas_previstas", "nomes_corretos", "argumentos_corretos")


def _estado(linha):
    return linha.get("resultado") or ("falha" if linha["falhas"] else "aprovado")


def resumir(linhas, por=CHAVES):
    grupos = defaultdict(list)
    for linha in linhas:
        grupos[tuple(linha.get(chave) for chave in por)].append(linha)
    resumo = []
    for chave, grupo in grupos.items():
        contagem = Counter(map(_estado, grupo))
        executadas = [linha for linha in grupo if _estado(linha) in {"aprovado", "falha"}]
        tempos = [linha["duracao_ms"] for linha in executadas]
        categorias = Counter(c for linha in executadas for c in linha.get("categorias_falha", []))
        meta = [m.get("response_metadata", {}) for linha in executadas for m in linha.get("respostas_llm", [])]
        geracao = sum(m.get("eval_duration") or 0 for m in meta)
        picos_ram = [linha.get("picos", {}).get("pico_ram_bytes") for linha in executadas]
        picos_vram = {}
        for linha in executadas:
            for gpu, pico in linha.get("picos", {}).get("pico_vram_mib", {}).items():
                picos_vram[gpu] = max(picos_vram.get(gpu, 0), pico)
        n = len(executadas)
        resumo.append(dict(
            zip(por, chave), n=len(grupo), executadas=n, aprovados=contagem["aprovado"],
            falhas=contagem["falha"], ignorados=contagem["ignorado"], nao_suportados=contagem["nao_suportado"],
            observacoes_latencia=len(tempos), media_ms=mean(tempos) if tempos else None,
            mediana_ms=median(tempos) if tempos else None,
            p95_ms=quantiles(tempos, n=20, method="inclusive")[-1] if len(tempos) > 1 else next(iter(tempos), None),
            taxa_falhas=contagem["falha"] / n if n else None,
            categorias_falha={c: {"n": total, "taxa": total / n} for c, total in categorias.items()},
            timeouts=sum(bool(linha.get("timeout")) for linha in executadas),
            pico_ram_bytes=max((p for p in picos_ram if p is not None), default=None), pico_vram_mib=picos_vram,
            tokens_s=sum(m.get("eval_count") or 0 for m in meta) * 1e9 / geracao if geracao else None,
            **{k: sum(linha.get(k, 0) for linha in executadas) for k in CONTAGENS},
            ferramentas_planejadas=sum(linha.get("ferramentas_previstas", 0) for linha in grupo),
            numericos_planejados=sum(linha.get("total_numericos", 0) for linha in grupo),
        ))
    return resumo


def _json(saida, nome, dados):
    (saida / nome).write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


def exportar(saida, linhas, inventario, falhas_operacionais):
    resumo = resumir(linhas)
    detalhado = resumir(linhas, (*CHAVES, "rota_esperada", "complexidade"))
    _json(saida, "resumo.json", resumo)
    _json(saida, "por_rota_complexidade.json", detalhado)
    _json(saida, "falhas_operacionais.json", falhas_operacionais)
    evidencias = []
    for ficha in inventario:
        medidas = [grupo for grupo in resumo if grupo["modelo"] == ficha["tag"] and grupo["executadas"]]
        evidencias.append(dict(tag=ficha["tag"], digest=ficha.get("digest"),
                               quantizacao=ficha.get("quantizacao"), capacidades=ficha.get("capacidades", []),
                               estado=ficha["estado"], motivo=ficha["motivo"], avaliado=bool(medidas),
                               medidas=medidas))
    _json(saida, "evidencias.json", evidencias)
    with (saida / "resumo.csv").open("w", encoding="utf-8-sig", newline="") as arquivo:
        cabecalho = ("agrupamento", *(resumo[0] if resumo else CHAVES), "rota_esperada", "complexidade")
        escritor = csv.DictWriter(arquivo, fieldnames=cabecalho)
        escritor.writeheader()
        for nivel, grupos in (("estrategia", resumo), ("rota_complexidade", detalhado)):
            for grupo in grupos:
                escritor.writerow(dict(agrupamento=nivel, **{
                    k: json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v for k, v in grupo.items()
                }))
    md = ["# Benchmark FinGuia", "", "| Modelo | Estratégia | Carga | Aprovações | Executadas | Planejadas | Ignoradas | Sem suporte | Falhas (%) | Mediana (ms) | p95 (ms) |",
          "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for grupo in resumo:
        def fmt(campo, fator=1):
            valor = grupo[campo]
            return f"{valor * fator:.2f}" if valor is not None else "—"

        md.append(f"| {grupo['modelo'] or 'Referência'} | {grupo['estrategia']} | {grupo['carga']} | "
                  f"{grupo['aprovados']} | {grupo['executadas']} | {grupo['n']} | {grupo['ignorados']} | "
                  f"{grupo['nao_suportados']} | {fmt('taxa_falhas', 100)} | {fmt('mediana_ms')} | {fmt('p95_ms')} |")
    (saida / "resumo.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def ler_tentativas(pasta):
    caminho = pasta / "tentativas.jsonl"
    if caminho.is_symlink() or not caminho.is_file():
        return []
    with caminho.open("rb") as arquivo:
        return [json.loads(linha) for linha in arquivo if linha.endswith(b"\n") and linha.strip()]


def _historico(pasta):
    ambiente = json.loads((pasta / "ambiente.json").read_text(encoding="utf-8"))
    linhas = ler_tentativas(pasta)
    digests = {item.get("name"): item.get("digest") for item in ambiente.get("instalados", [])}
    grupos = defaultdict(list)
    for linha in linhas:
        if _estado(linha) in {"aprovado", "falha"}:
            grupos[tuple(linha[k] for k in CHAVES)].append(linha)
    return ambiente, digests, grupos


def _configuracao(ambiente):
    config = ambiente.get("config", {})
    return (*(config.get(k) for k in ("OLLAMA_TEMPERATURE", "OLLAMA_NUM_CTX", "OLLAMA_NUM_PREDICT")),
            ambiente.get("reasoning"), ambiente.get("timeout_s"))


def _fixtures(ambiente):
    return {k.replace("\\", "/"): v for k, v in ambiente.get("arquivos", {}).items()
            if k.replace("\\", "/").startswith("dados/")}


def _composicao(linhas):
    contagem = Counter(json.dumps(linha.get("esperado"), sort_keys=True) for linha in linhas)
    return {caso: Fraction(n, len(linhas)) for caso, n in contagem.items()}


def comparar(anterior: Path, atual: Path):
    ambientes, digests, grupos = zip(*(_historico(pasta) for pasta in (anterior, atual)))
    resultados, incompatibilidades = [], []
    for chave in dict.fromkeys((*grupos[0], *grupos[1])):
        ident = dict(zip(CHAVES, chave))
        if not all(chave in grupo for grupo in grupos):
            incompatibilidades.append(dict(ident, motivo="Grupo ausente em uma execução"))
            continue
        par = [grupo[chave] for grupo in grupos]
        cenarios = [_composicao(linhas) for linhas in par]
        ids = [(linhas[0].get("digest") or d.get(chave[0]) or "").removeprefix("sha256:")
               for linhas, d in zip(par, digests)]
        if (cenarios[0] != cenarios[1] or "null" in cenarios[0] or _fixtures(ambientes[0]) != _fixtures(ambientes[1])):
            motivo = "Cenários ou fixtures diferentes"
        elif chave[0] and (not ids[0] or ids[0] != ids[1] or _configuracao(ambientes[0]) != _configuracao(ambientes[1])):
            motivo = "Digest ou configuração de geração diferente"
        else:
            antes, depois = [resumir(linhas)[0] for linhas in par]
            resultados.append(dict(ident, anterior=antes, atual=depois,
                                   delta_mediana_ms=depois["mediana_ms"] - antes["mediana_ms"],
                                   delta_taxa_falhas=depois["taxa_falhas"] - antes["taxa_falhas"]))
            continue
        incompatibilidades.append(dict(ident, motivo=motivo))
    campos = ("head", "arquivos", "ollama", "versoes", "plataforma", "cpu", "cpus", "avaliacao")
    variacoes = [k for k in campos if ambientes[0].get(k) != ambientes[1].get(k)]
    return dict(comparaveis=resultados, incompatibilidades=incompatibilidades, variacoes_ambiente=variacoes)
