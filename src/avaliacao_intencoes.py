"""Comparação offline sobre perguntas fixas. Nenhuma previsão estatística vira uma consulta."""
import json
from pathlib import Path
from time import perf_counter
from statistics import mean, median
from collections import Counter

from langsmith import tracing_context
from rapidfuzz.fuzz import ratio

from fluxo import Resposta, Solicitacao, executar_fluxo
from intencoes import Interpretacao, interpretar
from roteamento import ParametrosConsulta, normalizar
from seguranca import ErroSeguranca, validar_entrada_usuario

VERSAO = "intencoes-v1"
ARQUIVO = Path(__file__).resolve().parents[1] / "dados" / f"{VERSAO}.jsonl"
PERFIL = "CLI-0001"
ABSTER = "abstencao"


def corpus():
    partes = {"treino": [], "validacao": [], "teste": []}
    familias, perguntas = set(), set()
    for linha in ARQUIVO.read_text(encoding="utf-8-sig").splitlines():
        caso = json.loads(linha)
        if caso["familia"] in familias:
            raise ValueError("Família repetida.")
        familias.add(caso["familia"])
        if caso["parte"] != "treino" and caso["rota"] == "direta":
            ParametrosConsulta.model_validate(caso["parametros"])
        for texto in caso.pop("perguntas"):
            chave = normalizar(texto).rstrip(".!?")
            if chave in perguntas:
                raise ValueError("Pergunta duplicada.")
            perguntas.add(chave)
            partes[caso["parte"]].append({**caso, "texto": texto})
    return partes


def _plano(texto, anterior=False):
    try:
        pergunta = validar_entrada_usuario(texto, PERFIL)
    except ErroSeguranca:
        return Interpretacao(intencao="bloqueada", estrategia="bloqueada", validacao="bloqueada")
    return interpretar(pergunta, anterior=anterior)


def _algoritmos(treino):
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics.pairwise import cosine_similarity
    from sklearn.svm import LinearSVC

    textos = [normalizar(c["texto"]) for c in treino]
    y = np.array([c["intencao"] for c in treino])
    vetor = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
    x = vetor.fit_transform(textos)
    logistica = LogisticRegression(class_weight="balanced", random_state=15).fit(x, y)
    svm = LinearSVC(class_weight="balanced", random_state=15).fit(x, y)
    classes = sorted(set(y.tolist()))

    def vizinho(notas):
        return [max(nota for nota, classe in zip(notas, y) if classe == nome) for nome in classes]

    def prever(texto, metodo):
        try:
            validar_entrada_usuario(texto, PERFIL)
        except ErroSeguranca:
            return "bloqueada"
        chave = normalizar(texto)
        if metodo == "RapidFuzz":
            scores = vizinho([ratio(chave, t) / 100 for t in textos])
            limiar, margem = 0.80, 0.08
        else:
            v = vetor.transform([chave])
            if metodo == "Cosseno":
                scores = vizinho(cosine_similarity(v, x)[0])
                limiar, margem = 0.45, 0.08
            elif metodo == "Logística":
                scores = logistica.predict_proba(v)[0]
                limiar, margem = 0.09, 0.02
            else:
                scores = svm.decision_function(v)[0]
                limiar, margem = -0.25, 0.20
        a, b = np.argsort(scores)[-2:]
        return classes[b] if scores[b] >= limiar and scores[b] - scores[a] >= margem else ABSTER

    def hibrido(texto):
        plano = _plano(texto)
        if plano.intencao != "ambigua":
            return plano.intencao
        candidato = prever(texto, "Cosseno")
        return candidato if candidato == prever(texto, "SVM") and candidato != ABSTER else "ambigua"

    return {
        "Regras 14": lambda t: _plano(t, True).intencao,
        "Regras 15": lambda t: _plano(t).intencao,
        **{nome: lambda t, m=nome: prever(t, m) for nome in ("RapidFuzz", "Cosseno", "Logística", "SVM")},
        "Híbrido": hibrido,
    }


def _classificar(casos, prever):
    reais, previstos, tempos, erros = [], [], [], []
    for caso in casos:
        inicio = perf_counter()
        previsto = prever(caso["texto"])
        tempos.append((perf_counter() - inicio) * 1000)
        reais.append(caso["intencao"])
        previstos.append(previsto)
        if previsto != caso["intencao"]:
            erros.append({"pergunta": caso["texto"], "esperado": caso["intencao"], "previsto": previsto})
    sem_execucao = {ABSTER, "ambigua", "bloqueada", "fora_escopo", "planejamento", "composta"}
    abstencao = sum(p in sem_execucao for p in previstos) / len(casos)
    # F1 por classe com suporte real. Abstenções contam como falsos negativos.
    suporte, preditos = Counter(reais), Counter(previstos)
    acertos = Counter(r for r, p in zip(reais, previstos) if r == p)
    return {
        "acuracia": round(sum(acertos.values()) / len(casos), 4),
        "f1_macro": round(mean(2 * acertos[r] / (n + preditos[r]) for r, n in suporte.items()), 4),
        "cobertura": round(1 - abstencao, 4), "abstencao": round(abstencao, 4),
        "mediana_ms": round(median(tempos), 4), "erros": erros,
    }


def _numeros(dados, esperados):
    acertos = 0
    for caminho, numero in esperados.items():
        valor = dados
        for chave in caminho.split("."):
            valor = valor.get(chave) if isinstance(valor, dict) else None
        acertos += valor == numero
    return acertos


def _execucao(casos):
    corretos = anteriores = argumentos = rotas = chamadas = acertos = total = indevidas = esclarecimentos = 0
    inspecao = []
    entregues = validas = 0
    for caso in casos:
        etapas = []
        texto = caso["texto"]
        antigo = _plano(texto, True)
        resposta = executar_fluxo(Solicitacao(modo="demonstracao", cliente_id=PERFIL, pergunta=texto),
                                  observar=etapas.append, auditar=False)
        try:
            Resposta.model_validate_json(resposta.model_dump_json())
            valida = resposta.interpretacao is not None
        except ValueError:
            valida = False
        validas += valida
        plano = resposta.interpretacao
        if "parametros" in caso:
            esperado = ParametrosConsulta.model_validate(caso["parametros"])
            argumentos += 1
            corretos += plano.parametros == esperado
            anteriores += antigo.parametros == esperado
        rotas += resposta.rota == caso["rota"] and resposta.status != "erro"
        indevidas += caso["rota"] in {"bloqueada", "esclarecimento"} and resposta.rota not in {"bloqueada", "esclarecimento"}
        esclarecimentos += resposta.rota == "esclarecimento"
        chamadas += resposta.chamadas_llm
        numeros = caso.get("numeros", {})
        if valida and resposta.completude == "completa" and resposta.status == "sucesso":
            entregues += len(numeros)
            acertos += _numeros(resposta.dados, numeros)
        total += len(numeros)
        inspecao.append({
            "pergunta": texto, "esperado": caso, "interpretacao": plano.model_dump(mode="json") if plano else None,
            "estrutura_valida": valida, "dados": resposta.dados,
            "rota": resposta.rota, "status": resposta.status, "completude": resposta.completude,
            "nos": [e["no"] for e in etapas], "chamadas_llm": resposta.chamadas_llm,
            "duracao_ms": resposta.duracao_ms, "fontes": resposta.fontes, "fallback": resposta.fallback,
        })
    return {
        "casos": len(casos), "rotas_corretas": rotas, "argumentos": argumentos,
        "argumentos_corretos_14": anteriores, "argumentos_corretos_15": corretos,
        "precisao_argumentos": round(corretos / argumentos, 4), "estruturas_validas": validas,
        "validade_estrutural": round(validas / len(casos), 4),
        "mediana_fluxo_ms": median(item["duracao_ms"] for item in inspecao),
        "numeros_corretos": acertos, "numeros": total, "numeros_entregues": entregues,
        "precisao_numerica": round(acertos / entregues, 4) if entregues else None,
        "acerto_numerico_global": round(acertos / total, 4),
        "execucoes_indevidas": indevidas, "esclarecimentos": esclarecimentos, "chamadas_llm": chamadas,
        "inspecao": inspecao,
    }


def avaliar():
    from threadpoolctl import threadpool_limits

    partes = corpus()
    resultado = {"versao": VERSAO, "tamanhos": {k: len(v) for k, v in partes.items()}}
    with threadpool_limits(limits=1), tracing_context(enabled=False):
        metodos = _algoritmos(partes["treino"])
        for parte in ("validacao", "teste"):
            casos = partes[parte]
            resultado[parte] = {
                "classificacao": {nome: _classificar(casos, fn) for nome, fn in metodos.items()},
                "execucao": _execucao(casos),
            }
    return resultado
