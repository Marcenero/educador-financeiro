"""Índice fechado de textos educativos. Apenas a matriz do acervo é reutilizada."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import numpy as np
from rapidfuzz.fuzz import ratio

from conhecimento import CONTEUDOS, Conteudo, bm25_original
from modelos_locais import ErroOllama, OllamaLocal
from roteamento import normalizar

Metodo = Literal["bm25", "lexical", "semantica", "hibrida"]
MODELO = "embeddinggemma:300m"
LIMIAR = 0.50
ALIAS = {t: d for d in CONTEUDOS for t in (*d.termos, *d.sinonimos)}
_PREFIXO = re.compile(
    r"^(?:o que (?:e|sao|significa)|(?:me )?explique(?: em uma frase)?(?: o que e)?|"
    r"como (?:funciona[m]?|entender)|para que serve|qual (?:a diferenca entre|o significado de)|"
    r"defina|fale sobre|quero entender|como) "
)


@dataclass(frozen=True)
class Item:
    documento: Conteudo
    score: float


@dataclass(frozen=True)
class Resultado:
    itens: tuple[Item, ...]
    metodo: Metodo
    fallback: bool = False
    bytes_indice: int = 0


def _conceito(t: str) -> Conteudo | None:
    t = re.sub(r"^(?:um|uma|o|a|os|as) ", "", t)
    if t in ALIAS:
        return ALIAS[t]
    # Uma única palavra longa com pequeno erro, sem aproximação de frases livres.
    if t.isalpha() and len(t) >= 6:
        candidatos = {d for termo, d in ALIAS.items()
                      if termo.isalpha() and ratio(t, termo) >= 86}
        if len(candidatos) == 1:
            return candidatos.pop()
    return None


def _lexical(texto: str) -> list[Item]:
    conceito = _PREFIXO.sub("", texto.rstrip("?.!"))
    partes = [conceito] if conceito in ALIAS else conceito.split(" e ")
    docs = [_conceito(t) for t in partes]
    if None in docs:
        return []
    termos = dict.fromkeys(d.termos[0] for d in docs)
    return [Item(*par) for par in bm25_original(" e ".join(termos))]


def _matriz(cliente, textos):
    vetores = np.asarray(cliente.embeddings(MODELO, textos), dtype=np.float32)
    if vetores.ndim != 2 or len(vetores) != len(textos):
        raise ValueError("Formato inválido")
    normas = np.linalg.norm(vetores, axis=1, keepdims=True)
    if not np.isfinite(normas).all() or (normas <= 0).any():
        raise ValueError("Norma inválida")
    return vetores / normas


@lru_cache(maxsize=2)
def _indice(url, digest, frases, acervo):
    trechos = [(d, t) for d in acervo
               for t in (re.split(r"(?<=\.) ", d.texto) if frases else [d.texto])]
    matriz = _matriz(OllamaLocal(url), [f"title: {d.titulo} | text: {t}" for d, t in trechos])
    return [d for d, _ in trechos], matriz


def _vetorial(texto, frases):
    cliente = OllamaLocal()
    digest = next((m.digest for m in cliente.instalados(incluir_embeddings=True) if m.tag == MODELO), None)
    if not digest or "embedding" not in cliente.capacidades(MODELO):
        raise ErroOllama("Embedding local indisponível")
    docs, matriz = _indice(cliente.base_url, digest, frases, CONTEUDOS)
    consulta = _matriz(cliente, ["task: search result | query: " + texto])
    notas = {}
    for doc, nota in zip(docs, matriz @ consulta[0]):
        notas[doc] = max(notas.get(doc, -1.), float(nota))
    return sorted((Item(d, n) for d, n in notas.items()), key=lambda i: -i.score), matriz.nbytes


def fundir(*listas):
    pontos = {}
    for lista in listas:
        for posicao, item in enumerate(lista, 1):
            d = item.documento
            pontos[d] = pontos.get(d, 0.) + 1 / (60 + posicao)
    return sorted((Item(d, n) for d, n in pontos.items()), key=lambda i: -i.score)


def buscar(pergunta: str, metodo: Metodo = "lexical", k: int = 6, *,
           frases=False, limiar=LIMIAR) -> Resultado:
    if not 1 <= k <= len(CONTEUDOS) or metodo not in ("bm25", "lexical", "semantica", "hibrida"):
        raise ValueError("Consulta inválida")
    if metodo == "bm25":
        return Resultado(tuple(Item(*p) for p in bm25_original(pergunta)[:k]), metodo)
    texto = normalizar(pergunta).removeprefix("/educacao ").removeprefix("/conceito ")
    lexical = _lexical(texto)
    if metodo == "lexical":
        return Resultado(tuple(lexical[:k]), metodo)
    if not texto or len(texto) > 300:
        return Resultado((), metodo)
    try:
        vetores, tamanho = _vetorial(texto, frases)
    except (ErroOllama, ValueError, TypeError, OverflowError, OSError):
        return Resultado(tuple(lexical[:k]), "lexical", True)
    itens = [i for i in vetores if i.score >= limiar]
    if metodo == "hibrida":
        itens = fundir(lexical, itens)
    return Resultado(tuple(itens[:k]), metodo, bytes_indice=tamanho)
