from datetime import date
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

import fluxo
from avaliacao_intencoes import corpus
from conversas_http import Turno, completar_periodo
from data_loader import carregar_transacoes_dataframe
from fluxo import Contexto, Resposta, Solicitacao, executar_fluxo
from intencoes import Interpretacao, interpretar
from roteamento import ParametrosConsulta


def consultar(texto):
    return executar_fluxo(Solicitacao(modo="demonstracao", cliente_id="CLI-0001", pergunta=texto), auditar=False)


@pytest.mark.parametrize("expressao,inicio,fim", [
    ("ontem", "2024-02-29", "2024-02-29"),
    ("nos últimos 7 dias", "2024-02-24", "2024-03-01"),
    ("no mês passado", "2024-02-01", "2024-02-29"),
    ("nesta semana", "2024-02-26", "2024-03-01"),
    ("na semana passada", "2024-02-19", "2024-02-25"),
    ("este ano", "2024-01-01", "2024-03-01"),
    ("ano passado", "2023-01-01", "2023-12-31"),
])
def teste_recorte_relativo(expressao, inicio, fim):
    p = interpretar(f"Receitas {expressao}", hoje=date(2024, 3, 1)).parametros
    assert (p.inicio.isoformat(), p.fim.isoformat()) == (inicio, fim)


@pytest.mark.parametrize("texto", [
    "Saldo hoje e ontem", "Últimas 21 transações", "Despesas nos últimos 0 dias",
    "Metas ontem", "Compare saldo hoje com março", "Saldo e despesas em janeiro",
    "Compare receitas em 2025 com despesas em 2026", "Simule meta de R$ 1000 em 2 meses",
    "Simule 1.25 com 0 guardados em 2 meses", "Gastos com saúde e lazer",
    "Receitas de 2025-01-01 a 2025-02-01 hoje", "Mesmo indicador em 2025",
])
def teste_nao_alargar_escopo(texto):
    r = consultar(texto)
    assert r.interpretacao.validacao == "pendente" and r.interpretacao.esclarecimento
    assert not r.dados and not r.ferramentas and not r.chamadas_llm


def teste_contratos_e_completude(monkeypatch):
    plano = interpretar("Receitas e despesas")
    for alteracao in ({"origem": "llm"}, {"subconsultas": ["receitas"]}, {"estrategia": "agente"},
                      {"permissao": True}, {"validacao": "pendente"}):
        with pytest.raises(ValidationError):
            Interpretacao.model_validate({**plano.model_dump(), **alteracao})
    with pytest.raises(ValidationError):
        ParametrosConsulta(operacao="transacoes", quantidade=True)
    r = consultar("Compare os gastos em janeiro de 2026 com fevereiro de 2026")
    assert r.dados["primeiro_periodo"]["saidas"] == 3514.43
    adulterado = r.model_dump()
    adulterado["dados"]["segundo_periodo"]["inicio"] = "2026-01-01"
    with pytest.raises(ValidationError):
        Resposta.model_validate(adulterado)
    monkeypatch.setattr(fluxo, "consultar_transacoes", lambda *_: {"entradas": 123, "saidas": None})
    parcial = consultar("Receitas e despesas")
    assert parcial.status == "erro" and parcial.completude == "incompleta" and not parcial.dados


def teste_contexto_nao_atravessa_esclarecimento_ou_comparacao():
    turnos = {}
    def adicionar(texto):
        chave = uuid4()
        turnos[chave] = Turno(id=chave, pergunta=texto, resposta=consultar(texto))

    adicionar("Gastos com saúde em janeiro de 2026")
    assert completar_periodo(turnos, "E na mesma categoria em fevereiro de 2026?") == (
        '/categoria "saude" de 2026-02-01 a 2026-02-28')
    pedido = "E receitas no mesmo período?"
    adicionar("Saldo em maio?")
    assert completar_periodo(turnos, pedido) == pedido
    adicionar("Compare saldo em 2025 com em 2026")
    assert completar_periodo(turnos, pedido) == pedido


def teste_pessoal_sem_modelo_ou_conteudo_observavel():
    fabrica = Mock(side_effect=AssertionError("Chamada inesperada"))
    contexto = Contexto(transacoes=carregar_transacoes_dataframe("CLI-0001"), modelo="teste",
                        suporta_ferramentas=True, fabrica_modelo=fabrica)
    for texto in ("Explique meu saldo", "/agente saldo", "/educacao teste", "Receitas e despesas hoje",
                  "Liste as últimas 3 transações", "Gastos com saúde"):
        eventos = []
        r = executar_fluxo(Solicitacao(modo="pessoal", pergunta=texto), contexto,
                           auditar=False, observar=eventos.append)
        assert r.chamadas_llm == 0 and r.rota in {"direta", "esclarecimento"}
        assert all(set(e) <= {"no", "desde_inicio_ms", "rota", "status", "completude", "chamadas_llm"} for e in eventos)
    fabrica.assert_not_called()


def teste_familias_e_regressao_sintetica():
    partes = corpus()
    assert [len(casos) for casos in partes.values()] == [58, 34, 44]
    for caso in partes["validacao"] + partes["teste"]:
        r = consultar(caso["texto"])
        assert not r.chamadas_llm and r.status != "erro"
        if caso["rota"] in {"esclarecimento", "bloqueada"}:
            assert r.rota == caso["rota"]
        if r.rota == "direta":
            assert r.interpretacao.parametros == ParametrosConsulta.model_validate(caso["parametros"])
            for caminho, esperado in caso.get("numeros", {}).items():
                valor = r.dados
                for chave in caminho.split("."):
                    valor = valor[chave]
                assert valor == esperado
