from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import api
import fluxo
from data_loader import carregar_cliente, carregar_dividas_cliente, carregar_metas_cliente, carregar_transacoes_dataframe
from modelos_locais import EVIDENCIAS, ErroOllama, ModeloInstalado
from servicos.servico_dividas import calcular_resumo_dividas
from servicos.servico_metas import listar_progresso_metas
from servicos.servico_transacoes import (
    calcular_gastos_por_categoria, calcular_resumo_financeiro, comparar_meses, listar_gastos_recorrentes,
)

BASE = "/v1/clientes/CLI-0001"
CONVERSAS = "/v1/conversas"
DEMO = {"modo": "demonstracao", "cliente_id": "CLI-0001"}


@pytest.fixture
def cliente():
    with TestClient(api.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as teste:
        yield teste


@pytest.fixture
def dono(cliente):
    sessao = {"X-FinGuia-Sessao": uuid4().hex * 2}
    yield sessao
    assert cliente.delete(CONVERSAS, headers=sessao).status_code == 204


def _criar(cliente, dono, escopo):
    resposta = cliente.post(CONVERSAS, headers=dono, json=escopo)
    assert resposta.status_code == 201, resposta.text
    return f"{CONVERSAS}/{resposta.json()['id']}"


def _turno(cliente, dono, rota, pergunta, turno_id=None):
    resposta = cliente.post(f"{rota}/turnos", headers=dono, json={
        "id": str(turno_id or uuid4()), "pergunta": pergunta,
    })
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def teste_indicadores_e_recortes_iguais_aos_servicos(cliente):
    perfis = cliente.get("/v1/clientes").json()
    assert "CLI-0001" in {perfil["cliente_id"] for perfil in perfis}
    assert all(set(perfil) == {"cliente_id", "nome"} for perfil in perfis)
    inicio, fim = "2026-01-01", "2026-12-31"
    periodo = {"inicio": inicio, "fim": fim}
    transacoes = carregar_transacoes_dataframe("CLI-0001")
    resposta = cliente.get(f"{BASE}/painel", params=periodo)
    assert resposta.status_code == 200
    assert resposta.headers["Cache-Control"] == "no-store"
    painel = resposta.json()
    assert painel["resumo"] == calcular_resumo_financeiro(transacoes, inicio, fim)
    assert painel["categorias"] == calcular_gastos_por_categoria(transacoes, inicio, fim)
    assert painel["evolucao"] == comparar_meses(transacoes, inicio, fim)
    assert painel["recorrentes"] == listar_gastos_recorrentes(transacoes, inicio, fim)
    categoria, total = next(iter(painel["categorias"].items()))
    detalhe = cliente.get(f"{BASE}/categoria", params={**periodo, "categoria": categoria.upper()})
    assert detalhe.status_code == 200
    assert detalhe.json()["valor_total"] == total
    assert cliente.get(f"{BASE}/painel", params={"inicio": fim, "fim": inicio}).status_code == 422
    assert cliente.get(f"{BASE}/painel", params={"inicio": "2000-01-01", "fim": "2000-01-01"}).json()["evolucao"] == []
    assert cliente.get("/v1/clientes/CLI-9999/painel").status_code == 404
    compromissos = cliente.get(f"{BASE}/compromissos").json()
    assert compromissos["metas"] == listar_progresso_metas(carregar_metas_cliente("CLI-0001"))
    assert compromissos["dividas"] == calcular_resumo_dividas(
        carregar_dividas_cliente("CLI-0001"), carregar_cliente("CLI-0001").renda.renda_mensal_media,
    )


def teste_escopo_da_recuperacao(cliente):
    rota = "/v1/conhecimento"
    pedido = {"pergunta": "inflação e facilidade de resgate", "top_k": 1}
    artigo, = cliente.post(rota, json=pedido).json()
    assert artigo["id"] in {"inflacao", "liquidez"} and artigo["versao"] == 1
    assert cliente.post(rota, json={**pedido, "metodo": "bm25"}).json() == []
    for invalido in ({"top_k": 0}, {"top_k": 7}, {"metodo": "hibrida"}):
        assert cliente.post(rota, json={**pedido, **invalido}).status_code == 422


def teste_conhecimento_e_protecao_da_origem(cliente):
    artigo, = cliente.post("/v1/conhecimento", json={"pergunta": "O que é liquidez?"}).json()
    assert artigo["titulo"] == "Liquidez"
    assert artigo["fonte"].startswith("https://")
    assert cliente.get(f"{BASE}/painel", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert cliente.get(f"{BASE}/painel", headers={"Origin": "https://externo.example"}).status_code == 403
    assert cliente.post(CONVERSAS, json={"modo": "visitante"}).status_code == 422
    assert cliente.post(CONVERSAS, json={"modo": "pessoal"}).status_code == 422
    caminhos = cliente.get("/openapi.json").json()["paths"]
    assert {"/v1/fluxo", "/v1/onboarding", "/v1/clientes/{cliente_id}/painel", f"{CONVERSAS}/{{conversa_id}}/turnos"} <= caminhos.keys()


def teste_revisao_do_plano_por_perfil_e_sessao(cliente, dono):
    rota = _criar(cliente, dono, DEMO)
    outra = _criar(cliente, dono, {**DEMO, "cliente_id": "CLI-0002"})
    inicio = _turno(cliente, dono, rota, "/plano orçamento e dívidas")
    revisao = inicio["planejamento"]["revisao"]
    pedido = {"id": str(uuid4()), "pergunta": "confirmar", "revisao": revisao}
    estranho = {"X-FinGuia-Sessao": "b" * 64}
    assert cliente.post(f"{rota}/turnos", headers=estranho, json=pedido).status_code == 404
    assert cliente.post(f"{outra}/turnos", headers=dono, json=pedido).status_code == 409
    assert cliente.get(rota, headers=dono).json()["turnos"][-1]["planejamento"]["revisao"] == revisao
    resultado = cliente.post(f"{rota}/turnos", headers=dono, json=pedido)
    assert resultado.json()["planejamento"]["realizadas"] == [1, 2]
    assert cliente.post(f"{rota}/turnos", headers=dono, json=pedido).json() == resultado.json()
    pedido["id"] = str(uuid4())
    assert cliente.post(f"{rota}/turnos", headers=dono, json=pedido).status_code == 409


def teste_continuidade_isolamento_e_limpeza(cliente, dono):
    outra_sessao = {"X-FinGuia-Sessao": "b" * 64}
    conversa = _criar(cliente, dono, DEMO)
    separada = _criar(cliente, outra_sessao, {"modo": "visitante"})
    try:
        primeiro = _turno(cliente, dono, conversa, "/saldo de 2026-01-01 a")
        assert primeiro["resposta"]["status"] == "esclarecimento"
        turno_id = uuid4()
        pergunta = "de 2026-01-01 a 2026-12-31"
        segundo = _turno(cliente, dono, conversa, pergunta, turno_id)
        assert segundo["consulta"] == f"/saldo {pergunta}"
        assert segundo["resposta"]["dados"]["saldo"] == 9548.39
        assert _turno(cliente, dono, conversa, pergunta, turno_id) == segundo
        assert _turno(cliente, dono, conversa, "mesmo período")["resposta"]["status"] == "esclarecimento"
        assert len(cliente.get(conversa, headers=dono).json()["turnos"]) == 3
        assert cliente.get(conversa, headers=outra_sessao).status_code == 404
        assert cliente.post(f"{conversa}/turnos", headers=outra_sessao, json={
            "pergunta": "/saldo", "id": str(uuid4()),
        }).status_code == 404
        assert cliente.get(CONVERSAS, params={**DEMO, "modelo": "outro:latest"}, headers=dono).json() == []
        assert cliente.get(CONVERSAS, params={**DEMO, "cliente_id": "CLI-0002"}, headers=dono).json() == []
        nova = _criar(cliente, dono, DEMO)
        assert cliente.get(nova, headers=dono).json()["turnos"] == []
        assert cliente.delete(CONVERSAS, headers=dono).status_code == 204
        assert cliente.get(conversa, headers=dono).status_code == 404
        assert cliente.get(nova, headers=dono).status_code == 404
        assert cliente.get(separada, headers=outra_sessao).status_code == 200
    finally:
        cliente.delete(CONVERSAS, headers=outra_sessao)


def teste_falha_do_llm_preserva_indicadores_e_agente_exige_opt_in(cliente, dono, monkeypatch):
    tag = "llama3.2:3b"

    class Disponivel:
        def instalados(self):
            return [ModeloInstalado(tag, 100, EVIDENCIAS[tag].digest)]

        def capacidades(self, tag):
            return frozenset({"completion", "tools"})

    def falhar(*args, **kwargs):
        raise RuntimeError("modelo falhou")

    monkeypatch.setattr(api, "OllamaLocal", Disponivel)
    monkeypatch.setattr(fluxo, "criar_modelo_ollama", falhar)
    conversa = _criar(cliente, dono, {**DEMO, "modelo": tag})
    assert _turno(cliente, dono, conversa, "/agente Qual foi meu saldo?")["resposta"]["status"] == "esclarecimento"
    turno = _turno(cliente, dono, conversa, "/explicar saldo")
    assert turno["resposta"]["status"] == "erro"
    assert turno["resposta"]["dados"]["saldo"] == 9548.39

    class Parado:
        def instalados(self):
            raise ErroOllama("indisponível")

    monkeypatch.setattr(api, "OllamaLocal", Parado)
    turno = _turno(cliente, dono, conversa, "Qual foi meu saldo?")
    assert turno["resposta"]["dados"]["saldo"] == 9548.39
    assert turno["resposta"]["chamadas_llm"] == 0
    assert "indisponível" in turno["aviso"]
