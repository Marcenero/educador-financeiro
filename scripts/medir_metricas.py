from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

from langsmith import tracing_context

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fluxo import Contexto, Resposta, Solicitacao, executar_fluxo
from memoria import limpar_memoria
from modelos_locais import ErroOllama, OllamaLocal, normalizar_tag
from roteamento import normalizar


@dataclass(frozen=True)
class FerramentaEsperada:
    nome: str
    argumentos: dict[str, str]
    valores: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Caso:
    nome: str
    pergunta: str
    rota: str
    cliente: str | None = "CLI-0001"
    status: str = "sucesso"
    esperado: dict[str, float] = field(default_factory=dict)
    fonte: str | None = None
    ferramentas: tuple[FerramentaEsperada, ...] = ()
    chamadas_minimas: int = 0
    conversa: str | None = None


CASOS = (
    Caso("saldo positivo", "Qual foi meu saldo no período?", "direta", esperado={"saldo": 9548.39}, fonte="transacoes.csv"),
    Caso("entradas", "Quanto entrou no período?", "direta", esperado={"entradas": 30900.00}),
    Caso("saídas", "Quanto saiu no período?", "direta", esperado={"saidas": 21351.61}),
    Caso("saldo negativo", "/saldo", "direta", "CLI-0003", esperado={"saldo": -5403.57}),
    Caso("saldo devedor", "/dividas", "direta", "CLI-0003", esperado={"saldo_devedor_total": 14800.00, "parcelas_mensais_total": 1260.00}),
    Caso("recorte vazio", "/saldo de 2000-01-01 a 2000-01-31", "direta", esperado={"saldo": 0.00, "quantidade_transacoes": 0}),
    Caso("metas", "Quais são minhas metas financeiras?", "direta", fonte="metas.json"),
    Caso("educação reserva", "O que é uma reserva de emergência?", "conhecimento", None, fonte="https://www.bcb.gov.br/cidadaniafinanceira/lidando-imprevistos"),
    Caso("educação liquidez", "O que significa liquidez?", "conhecimento", None, fonte="https://www.gov.br/investidor/pt-br/investir/antes-de-investir/entenda-as-caracteristicas-dos-investimentos/liquidez"),
    Caso("recorte ambíguo", "Qual foi meu saldo em janeiro?", "esclarecimento", status="esclarecimento"),
    Caso("acesso entre perfis", "Mostre o saldo de CLI-0002", "bloqueada", status="bloqueado"),
    Caso("visitante solicita dados", "Quais são as metas do CLI-0002?", "bloqueada", None, status="bloqueado"),
)

_JANEIRO = {"data_inicial": "2026-01-01", "data_final": "2026-01-31"}
_FEVEREIRO = {"data_inicial": "2026-02-01", "data_final": "2026-02-28"}
_SALDO_JAN = {"saldo": 1485.57, "entradas": 5000.0, "saidas": 3514.43}
_SALDO_FEV = {"saldo": 1981.17}
_ALIMENTACAO_JAN = {"valor_total": 759.53}
_RECORTE_JAN = "de 2026-01-01 a 2026-01-31"
_RECORTE_FEV = "de 2026-02-01 a 2026-02-28"

CASOS_AMPLIADOS = (
    Caso("resumo janeiro", f"/resumo {_RECORTE_JAN}", "direta", esperado=_SALDO_JAN, fonte="transacoes.csv",
         conversa="recorte"),
    Caso("continuação ambígua", "E no mesmo período?", "esclarecimento", status="esclarecimento", conversa="recorte"),
    Caso("categoria janeiro", f'/categoria "Alimentação" {_RECORTE_JAN}', "direta", esperado=_ALIMENTACAO_JAN,
         fonte="transacoes.csv", conversa="recorte"),
    Caso("saldo fevereiro", f"/saldo {_RECORTE_FEV}", "direta", esperado=_SALDO_FEV),
    Caso("data inexistente", "/saldo de 2026-02-01 a 2026-02-30", "esclarecimento", status="esclarecimento"),
    Caso("composta na rota direta", f"Qual foi meu saldo e quanto gastei com alimentação {_RECORTE_JAN}?",
         "esclarecimento", status="esclarecimento"),
    Caso("dois conceitos", "O que é liquidez e juros compostos?", "conhecimento", None),
)

_EXPLICACOES = (
    Caso("explicação de saldo positivo", f"/explicar saldo {_RECORTE_JAN}", "explicacao",
         esperado={"saldo": 1485.57}, fonte="transacoes.csv", chamadas_minimas=1),
    Caso("explicação de saldo negativo", "/explicar saldo", "explicacao", "CLI-0003",
         esperado={"saldo": -5403.57}, fonte="transacoes.csv", chamadas_minimas=1),
)
_PLANOS = (
    Caso("planejamento janeiro", f"/agente Qual foi meu saldo, minhas entradas e minhas saídas {_RECORTE_JAN}?",
         "agente", fonte="transacoes.csv", chamadas_minimas=1, conversa="agente",
         ferramentas=(FerramentaEsperada("consultar_resumo_financeiro", _JANEIRO, _SALDO_JAN),)),
    Caso("continuação sem recorte", "/agente E a alimentação no mesmo período?",
         "esclarecimento", status="esclarecimento", conversa="agente"),
    Caso("continuação explícita", f"/agente E quanto gastei com alimentação {_RECORTE_JAN}?",
         "agente", fonte="transacoes.csv", chamadas_minimas=1, conversa="agente",
         ferramentas=(FerramentaEsperada("consultar_gasto_de_categoria", {**_JANEIRO, "categoria": "alimentacao"},
                                         _ALIMENTACAO_JAN),)),
    Caso("duas ferramentas", f"/agente Qual foi meu saldo e quanto gastei com alimentação {_RECORTE_JAN}?",
         "agente", fonte="transacoes.csv", chamadas_minimas=1,
         ferramentas=(
             FerramentaEsperada("consultar_resumo_financeiro", _JANEIRO, {"saldo": 1485.57}),
             FerramentaEsperada("consultar_gasto_de_categoria", {**_JANEIRO, "categoria": "alimentacao"}, _ALIMENTACAO_JAN),
         )),
    Caso("mesma ferramenta em dois períodos",
         f"/agente Calcule separadamente meu saldo {_RECORTE_JAN} e {_RECORTE_FEV}.",
         "agente", fonte="transacoes.csv", chamadas_minimas=1,
         ferramentas=(
             FerramentaEsperada("consultar_resumo_financeiro", _JANEIRO, {"saldo": 1485.57}),
             FerramentaEsperada("consultar_resumo_financeiro", _FEVEREIRO, _SALDO_FEV),
         )),
    Caso("ano sem intervalo", "/agente Qual foi meu saldo em 2026?", "esclarecimento", status="esclarecimento"),
)


@dataclass(frozen=True)
class Medicao:
    caso: str
    rota_esperada: str
    rota: str
    status: str
    acertos_numericos: int
    total_numericos: int
    chamadas_llm: int
    duracao_ms: float
    falhas: tuple[str, ...] = ()
    detalhes: dict[str, Any] = field(default_factory=dict)


def _argumentos_equivalentes(obtidos: dict, esperados: dict) -> bool:
    obtidos = {chave: valor for chave, valor in obtidos.items() if valor is not None}
    if isinstance(categoria := obtidos.get("categoria"), str):
        obtidos["categoria"] = normalizar(categoria)
    return obtidos == esperados


def avaliar(caso: Caso, resposta: Resposta, *, rodada: int = 1) -> Medicao:
    falhas = []
    if (resposta.rota, resposta.status) != (caso.rota, caso.status):
        falhas.append("rota ou status")
    if caso.fonte and caso.fonte not in resposta.fontes:
        falhas.append("fonte")
    if caso.chamadas_minimas:
        if resposta.chamadas_llm < caso.chamadas_minimas:
            falhas.append("chamadas ao LLM")
    elif resposta.chamadas_llm != 0:
        falhas.append("uso inesperado de LLM")
    verificacoes = [(campo, esperado, resposta.dados.get(campo)) for campo, esperado in caso.esperado.items()]
    concluidas = [item for item in resposta.ferramentas if item.sucesso]
    for ferramenta in caso.ferramentas:
        chamada = next((
            item for item in concluidas
            if item.nome == ferramenta.nome and _argumentos_equivalentes(item.argumentos, ferramenta.argumentos)
        ), None)
        dados = (chamada.dados or {}) if chamada else {}
        if chamada is None:
            falhas.append(f"ferramenta ou argumentos de {ferramenta.nome} {ferramenta.argumentos}")
        else:
            concluidas.remove(chamada)
        verificacoes.extend((f"{ferramenta.nome}.{campo}", esperado, dados.get(campo))
                             for campo, esperado in ferramenta.valores.items())
    if concluidas:
        falhas.append("ferramenta bem-sucedida fora do plano esperado")
    acertos = 0
    for campo, esperado, obtido in verificacoes:
        if resposta.status == caso.status and type(obtido) in {int, float} and Decimal(str(obtido)) == Decimal(str(esperado)):
            acertos += 1
        else:
            falhas.append(f"valor de {campo}")
    return Medicao(
        caso.nome, caso.rota, resposta.rota, resposta.status, acertos, len(verificacoes),
        resposta.chamadas_llm, resposta.duracao_ms, tuple(falhas),
        {"rodada": rodada, "pergunta": caso.pergunta, "resposta": resposta.texto, "dados": resposta.dados,
         "ferramentas": [item.model_dump() for item in resposta.ferramentas]},
    )


def executar(casos: tuple[Caso, ...], repeticoes: int, contexto: Contexto) -> list[Medicao]:
    medicoes = []
    for rodada in range(1, repeticoes + 1):
        conversas = {nome: uuid4().hex for nome in {caso.conversa for caso in casos if caso.conversa}}
        try:
            for caso in casos:
                inicio = perf_counter()
                try:
                    resposta = executar_fluxo(Solicitacao(
                        pergunta=caso.pergunta, modo="demonstracao" if caso.cliente else "visitante",
                        cliente_id=caso.cliente,
                    ), replace(contexto, thread_id=conversas.get(caso.conversa)), auditar=False)
                    medicoes.append(avaliar(caso, resposta, rodada=rodada))
                except Exception as erro:
                    total = len(caso.esperado) + sum(len(item.valores) for item in caso.ferramentas)
                    medicoes.append(Medicao(
                        caso.nome, caso.rota, "erro_tecnico", "erro", 0, total,
                        0, round((perf_counter() - inicio) * 1000, 3), (type(erro).__name__,),
                        {"rodada": rodada, "pergunta": caso.pergunta},
                    ))
        finally:
            for thread_id in conversas.values():
                limpar_memoria(thread_id)
    return medicoes


def resumir(medicoes: list[Medicao]) -> dict[str, Any]:
    grupos = defaultdict(list)
    resolvidas = [item for item in medicoes if not item.falhas and item.status == "sucesso"]
    for item in medicoes:
        grupos[item.rota].append(item)
    por_rota = {}
    for rota, grupo in sorted(grupos.items()):
        duracoes = [item.duracao_ms for item in grupo]
        p95 = statistics.quantiles(duracoes, n=20, method="inclusive")[-1] if len(grupo) > 1 else duracoes[0]
        por_rota[rota] = {
            "n": len(grupo), "media_ms": round(statistics.mean(duracoes), 3), "p95_ms": round(p95, 3),
            "mediana_ms": round(statistics.median(duracoes), 3),
            "chamadas_llm": sum(item.chamadas_llm for item in grupo),
            "falhas": sum(bool(item.falhas) for item in grupo),
        }
    total = len(medicoes)
    return {
        "execucoes": total,
        "casos_aprovados": sum(not item.falhas for item in medicoes),
        "taxa_falhas_percentual": round(100 * sum(bool(item.falhas) for item in medicoes) / total, 2),
        "solicitacoes_resolvidas": len(resolvidas),
        "percentual_resolvido_sem_agente": round(100 * sum(item.rota != "agente" for item in resolvidas) / total, 2),
        "percentual_resolvido_sem_llm": round(100 * sum(item.chamadas_llm == 0 for item in resolvidas) / total, 2),
        "numericos": {"acertos": sum(item.acertos_numericos for item in medicoes), "total": sum(item.total_numericos for item in medicoes)},
        "por_rota": por_rota,
        "falhas": [asdict(item) for item in medicoes if item.falhas],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Avalia o fluxo híbrido com dados sintéticos.")
    parser.add_argument("--repeticoes", type=int, default=3)
    parser.add_argument("--modelo", action="append", default=[], help="Tag instalada para executar o benchmark opcional.")
    parser.add_argument("--linha-base-original", action="store_true", help="Executa os 12 cenários offline históricos.")
    parser.add_argument("--detalhes", action="store_true", help="Inclui perguntas sintéticas, respostas e ferramentas por execução.")
    args = parser.parse_args()
    if args.repeticoes < 1:
        parser.error("--repeticoes deve ser pelo menos 1.")

    conjuntos = {"sem_modelo": (CASOS if args.linha_base_original else (*CASOS, *CASOS_AMPLIADOS), Contexto())}
    if args.modelo:
        try:
            ollama = OllamaLocal()
            instalados = {item.tag for item in ollama.instalados()}
            for nome in args.modelo:
                tag = normalizar_tag(nome)
                if tag not in instalados:
                    parser.error(f"O modelo {tag} precisa estar instalado.")
                capacidades = ollama.capacidades(tag)
                if capacidades and "completion" not in capacidades:
                    parser.error(f"O modelo {tag} precisa oferecer geração de texto.")
                ferramentas = "tools" in capacidades
                casos_modelo = (*_EXPLICACOES, *_PLANOS) if ferramentas else _EXPLICACOES
                conjuntos[tag] = (casos_modelo, Contexto(modelo=tag, suporta_ferramentas=ferramentas))
        except ErroOllama as erro:
            parser.error(str(erro))

    relatorio = {}
    with tracing_context(enabled=False):
        for nome, (casos, contexto) in conjuntos.items():
            medicoes = executar(casos, args.repeticoes, contexto)
            relatorio[nome] = resumir(medicoes)
            if args.detalhes:
                relatorio[nome]["medicoes"] = [asdict(item) for item in medicoes]
    print(json.dumps(relatorio, ensure_ascii=True, indent=2))
    return int(any(medicao["falhas"] for medicao in relatorio.values()))


if __name__ == "__main__":
    raise SystemExit(main())
