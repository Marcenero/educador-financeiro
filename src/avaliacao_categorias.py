"""Experimento offline restrito ao corpus sintético versionado."""
import csv
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter, process_time
import tracemalloc

from categorizacao import SEM_CATEGORIA, TERMOS, limpar, sugerir

VERSAO = "categorias-v1"
CORPUS = Path(__file__).resolve().parents[1] / "dados" / f"{VERSAO}.csv"
PARTES = ("treino", "validacao", "teste")
REPETICOES = 30


def cenarios():
    partes = {parte: [] for parte in PARTES}
    vistos = set()
    with CORPUS.open(encoding="utf-8-sig") as arquivo:
        for linha in csv.DictReader(arquivo, delimiter=";"):
            for parte in PARTES:
                for base in filter(None, linha[parte].split("|")):
                    termo, _, resto = base.partition(" ")
                    variantes = [base, f"PGTO {termo[:4]}. {resto} 092", f"{termo[:2]}{termo[3:]} * {resto}"]
                    if linha["categoria"] == SEM_CATEGORIA:
                        variantes = [base]
                    for descricao in variantes:
                        chave = limpar(descricao)
                        if chave in vistos:
                            raise ValueError("Descrição sintética repetida.")
                        vistos.add(chave)
                        partes[parte].append((descricao, linha["categoria"], base))
    return partes


def _metricas(reais, previstos):
    from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

    classes = list(TERMOS)
    rotulos = [*classes, SEM_CATEGORIA]
    p, r, f, _ = precision_recall_fscore_support(reais, previstos, labels=classes, average="macro", zero_division=0)
    aceitos = sum(c != SEM_CATEGORIA for c in previstos)
    corretos = sum(a == b and b != SEM_CATEGORIA for a, b in zip(reais, previstos))
    falsos = sum(a == SEM_CATEGORIA and b != SEM_CATEGORIA for a, b in zip(reais, previstos))
    return {
        "acuracia": sum(a == b for a, b in zip(reais, previstos)) / len(reais),
        "precisao_macro": p, "recall_macro": r, "f1_macro": f,
        "cobertura": aceitos / len(reais), "abstencao": 1 - aceitos / len(reais),
        "precisao_aceitos": corretos / aceitos if aceitos else 0, "indevidos": falsos,
        "matriz": confusion_matrix(reais, previstos, labels=rotulos).tolist(),
    }


def avaliar():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.naive_bayes import MultinomialNB
    from sklearn.pipeline import FeatureUnion
    from sklearn.svm import LinearSVC
    from sklearn.metrics.pairwise import cosine_similarity
    from threadpoolctl import threadpool_limits

    partes = cenarios()
    treino, y, _ = zip(*partes["treino"])
    relatorio = {
        "versao": VERSAO, "classes": [*TERMOS, SEM_CATEGORIA],
        "sha256": sha256(CORPUS.read_bytes()).hexdigest(),
        "repeticoes": REPETICOES,
        "tamanhos": {k: len(v) for k, v in partes.items()},
        "resultados": {},
    }

    def medir(funcao, textos, reais):
        previstos = funcao(textos)
        tempos = []
        inicio_cpu = process_time()
        for _ in range(REPETICOES):
            inicio = perf_counter()
            funcao(textos)
            tempos.append((perf_counter() - inicio) * 1000)
        cpu = (process_time() - inicio_cpu) * 1000 / REPETICOES
        medir_memoria = not tracemalloc.is_tracing()
        if medir_memoria:
            tracemalloc.start()
        try:
            funcao(textos)
            pico = tracemalloc.get_traced_memory()[1] / 1024 if medir_memoria else None
        finally:
            if medir_memoria:
                tracemalloc.stop()
        valores = _metricas(reais, previstos)
        valores.update(ms_item=median(tempos) / len(textos), cpu_ms=cpu, pico_python_kib=pico)
        return {k: round(float(v), 4) if isinstance(v, float) else v for k, v in valores.items()}

    with threadpool_limits(limits=1):
        vetores = FeatureUnion([
            ("palavras", TfidfVectorizer(ngram_range=(1, 2), preprocessor=limpar)),
            ("caracteres", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), preprocessor=limpar)),
        ])
        x = vetores.fit_transform(treino)
        modelos = {
            "Naive Bayes": MultinomialNB(alpha=0.1),
            "Logística": LogisticRegression(class_weight="balanced", random_state=14),
            "SVM linear": LinearSVC(class_weight="balanced", random_state=14),
        }
        for modelo in modelos.values():
            modelo.fit(x, y)

        def vizinhos(textos):
            matriz = cosine_similarity(vetores.transform(textos), x)
            return [y[linha.argmax()] if linha.max() >= 0.35 else SEM_CATEGORIA for linha in matriz]

        estrategias = {
            "Regras": lambda lote: [sugerir(t, aproximada=False).categoria for t in lote],
            "RapidFuzz": lambda lote: [sugerir(t, regras=False).categoria for t in lote],
            "Híbrido": lambda lote: [sugerir(t).categoria for t in lote],
            "TF-IDF cosseno": vizinhos,
        }
        for nome, modelo in modelos.items():
            estrategias[nome] = lambda lote, m=modelo: m.predict(vetores.transform(lote)).tolist()

        for parte in PARTES[1:]:
            textos, reais, _ = zip(*partes[parte])
            relatorio["resultados"][parte] = {
                nome: medir(funcao, textos, reais) for nome, funcao in estrategias.items()
            }
    return relatorio
