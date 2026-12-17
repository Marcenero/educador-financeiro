import pytest
from fastapi.testclient import TestClient

import api
from modelos_locais import EVIDENCIAS, GB, ErroOllama, ModeloInstalado, Recursos


@pytest.fixture
def cliente(monkeypatch):
    class OllamaIndisponivel:
        def instalados(self):
            raise ErroOllama("Serviço indisponível")

    monkeypatch.setattr(api, "OllamaLocal", OllamaIndisponivel)
    monkeypatch.setattr(api, "detectar_recursos", lambda: Recursos("CPU", 8, 16 * GB, 20 * GB))
    with TestClient(api.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as cliente:
        yield cliente


def teste_diagnostico_hardware_e_catalogo_sem_ollama(cliente):
    assert cliente.get("/v1/diagnostico").json() == {
        "ollama_disponivel": False, "modelos_instalados": 0, "modo_sem_modelo_disponivel": True,
    }
    assert cliente.get("/v1/hardware").json()["ram_disponivel"] == 16 * GB
    assert cliente.get("/v1/modelos").json()["instalados"] == []
    sugestoes = cliente.get("/v1/recomendacoes").json()
    assert sugestoes["sugestoes"]
    assert all(not item["instalado"] and item["evidencia"] is None for item in sugestoes["sugestoes"])
    assert cliente.get("/openapi.json").json()["paths"]["/v1/fluxo"]["post"]["responses"]["200"]


def teste_consulta_e_protecao_de_perfil_sem_modelo(cliente):
    pedido = {"modo": "demonstracao", "cliente_id": "CLI-0001", "pergunta": "/saldo"}
    resposta = cliente.post("/v1/fluxo", json=pedido)
    assert resposta.status_code == 200
    assert resposta.json()["dados"]["saldo"] == 9548.39
    assert resposta.json()["chamadas_llm"] == 0
    pedido["pergunta"] = "Mostre o saldo de CLI-0002"
    assert cliente.post("/v1/fluxo", json=pedido).json()["status"] == "bloqueado"
    assert cliente.post("/v1/fluxo", json={**pedido, "modelo": "llama3.2:3b"}).status_code == 503


@pytest.mark.parametrize("campos", [
    {"modo": "pessoal"}, {"modo": "visitante", "cliente_id": "CLI-0001"},
    {"modo": "visitante", "thread_id": "forjada"}, {"modo": "visitante", "agente_experimental": True},
])
def teste_contrato_restringe_modos_e_contexto(cliente, campos):
    assert cliente.post("/v1/fluxo", json={"pergunta": "/saldo", **campos}).status_code == 422
    assert cliente.get("/v1/diagnostico", headers={"Host": "externo.example"}).status_code == 400


def teste_bloqueia_cliente_fora_do_loopback():
    with TestClient(api.app, base_url="http://127.0.0.1", client=("192.0.2.10", 50000)) as cliente:
        assert cliente.get("/openapi.json").status_code == 403


@pytest.mark.parametrize("detectado, estado", [(True, "indisponivel"), (False, "nao_detectado")])
def teste_onboarding_sem_servico(cliente, monkeypatch, detectado, estado):
    monkeypatch.setattr(api, "_executavel_ollama_detectado", lambda: detectado)
    resposta = cliente.get("/v1/onboarding", params={"modelo_preferido": "exemplo:latest"}).json()
    assert resposta == {
        "ollama": estado, "recursos": None, "instalados": [],
        "recomendado": None, "modelo_preferido_disponivel": False,
    }
    assert cliente.get("/v1/onboarding", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert cliente.get("/v1/onboarding", headers={"Origin": "https://externo.example"}).status_code == 403


def teste_onboarding_inventario_recomendacao_e_validacao(cliente, monkeypatch):
    instalados = []
    tag = "llama3.2:3b"
    manual = "exemplo:latest"

    class OllamaSimulado:
        def instalados(self):
            return instalados

        def capacidades(self, tag):
            return frozenset({"completion", "tools"})

    monkeypatch.setattr(api, "OllamaLocal", OllamaSimulado)
    assert cliente.get("/v1/onboarding").json()["ollama"] == "sem_modelos"
    instalados.extend([ModeloInstalado(tag, GB, EVIDENCIAS[tag].digest), ModeloInstalado(manual, GB)])
    resposta = cliente.get("/v1/onboarding", params={"diagnostico_completo": True}).json()
    assert resposta["recursos"]["ram_disponivel"] == 16 * GB
    assert resposta["ollama"] == "disponivel"
    assert resposta["recomendado"]["tag"] == tag
    assert resposta["recomendado"]["evidencia"]["hibrido_aprovados"] == 27
    assert set(resposta["recomendado"]["capacidades"]) == {"completion", "tools"}
    assert cliente.get("/v1/onboarding", params={"modelo_preferido": manual}).json()["modelo_preferido_disponivel"]
    instalados.pop()
    assert not cliente.get("/v1/onboarding", params={"modelo_preferido": manual}).json()["modelo_preferido_disponivel"]


def teste_recomendacao_e_agente_exigem_evidencia_da_instalacao(cliente, monkeypatch):
    capacidades = frozenset({"completion", "tools"})
    instalados = [
        ModeloInstalado(tag, GB, evidencia.digest, "Q4_K_M", capacidades)
        for tag, evidencia in EVIDENCIAS.items()
    ]
    instalados.append(ModeloInstalado("llama3.2:1b", GB, "desconhecido", "Q4_K_M", capacidades))

    class OllamaSimulado:
        def instalados(self):
            return instalados

        def capacidades(self, tag):
            return capacidades

    monkeypatch.setattr(api, "OllamaLocal", OllamaSimulado)
    resultados = cliente.get("/v1/recomendacoes").json()["sugestoes"]
    assert resultados[0]["tag"] == "llama3.2:3b"
    assert resultados[0]["agente_experimental"]
    assert next(item for item in resultados if item["tag"] == "llama3.2:1b")["evidencia"] is None
    pedido = {"modo": "demonstracao", "cliente_id": "CLI-0001", "pergunta": "/saldo"}
    for tag in ("phi4-mini:3.8b", "qwen3:4b-instruct", "llama3.2:1b", "ausente:latest"):
        assert cliente.post("/v1/fluxo", json={**pedido, "modelo": tag, "agente_experimental": True}).status_code == 409
    llama = {**pedido, "modelo": "llama3.2:3b"}
    assert cliente.post("/v1/fluxo", json={**llama, "agente_experimental": True}).json()["dados"]["saldo"] == 9548.39
    assert cliente.post("/v1/fluxo", json={**llama, "pergunta": "/agente Qual foi meu saldo?"}).json()["chamadas_llm"] == 0
    instalados[0] = ModeloInstalado("llama3.2:3b", GB, "digest-alterado", "Q4_K_M", capacidades)
    assert cliente.post("/v1/fluxo", json={**llama, "agente_experimental": True}).status_code == 409
