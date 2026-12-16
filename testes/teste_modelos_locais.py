from io import BytesIO
from unittest.mock import Mock

import pytest

from model_config import criar_modelo_ollama
from modelos_locais import CATALOGO, GB, ErroOllama, GPU, OllamaLocal, Recursos, recomendar


def teste_catalogo_contabiliza_variantes():
    assert len(CATALOGO) == len({modelo.tag for modelo in CATALOGO}) == 15
    assert {"qwen3:4b-instruct", "gemma4:12b", "gpt-oss:20b"} <= {modelo.tag for modelo in CATALOGO}


def teste_recomendacao_considera_disco_ram_e_uma_gpu():
    recursos = Recursos("CPU", 4, 4 * GB, 4 * GB, (GPU("GPU 1", 4 * GB, 4 * GB), GPU("GPU 2", 4 * GB, 4 * GB)))
    modelos = recomendar(recursos, {"granite4:3b", "llama3.1:8b"})
    assert [modelo.tag for modelo in modelos] == ["granite4:3b", "llama3.2:1b", "llama3.2:3b"]
    sem_disco = Recursos("CPU", 4, 30 * GB, None)
    assert [modelo.tag for modelo in recomendar(sem_disco, {"gpt-oss:20b"})] == ["gpt-oss:20b"]


def teste_api_lista_modelo_customizado_e_verifica_capacidades():
    local = OllamaLocal("http://localhost:11434")
    respostas = [
        BytesIO(b'{"models":[{"name":"time/custom:v1","size":200},{"name":"gpt-oss:20b-cloud"},{"name":"alias","remote_host":"host"}]}'),
        BytesIO(b'{"capabilities":["completion","tools"]}'),
        BytesIO(b'{"remote_model":"modelo-externo"}'),
    ]
    local._opener = Mock()
    local._opener.open.side_effect = respostas
    assert [item.tag for item in local.instalados()] == ["time/custom:v1"]
    assert local.capacidades("time/custom:v1") == {"completion", "tools"}
    with pytest.raises(ErroOllama, match="execução local"):
        local.capacidades("alias")
    assert local._opener.open.call_args.args[0].full_url.endswith("/api/show")


def teste_download_exige_confirmacao_e_le_progresso():
    local = OllamaLocal("http://127.0.0.1:11434")
    local._opener = Mock()
    with pytest.raises(ErroOllama, match="confirmação"):
        list(local.baixar("modelo"))
    local._opener.open.assert_not_called()
    local._opener.open.return_value = BytesIO(
        b'{"status":"pulling blob","total":100,"completed":50}\n{"status":"success"}\n'
    )
    progresso = list(local.baixar("modelo", confirmado=True))
    assert [(evento.status, evento.concluido) for evento in progresso] == [("pulling blob", 50), ("success", 0)]
    assert b'"model": "modelo:latest"' in local._opener.open.call_args.args[0].data


@pytest.mark.parametrize("corpo, erro", [
    (b'{"status":"verifying"}\n', "sem confirmação"),
    (b'{"error":"disk full"}\n', "disk full"),
])
def teste_download_interrompido(corpo, erro):
    local = OllamaLocal("http://localhost:11434")
    local._opener = Mock()
    local._opener.open.return_value = BytesIO(corpo)
    with pytest.raises(ErroOllama, match=erro):
        list(local.baixar("modelo", confirmado=True))


def teste_servidor_fora_do_loopback_e_indisponibilidade():
    with pytest.raises(ErroOllama, match="loopback"):
        OllamaLocal("https://ollama.com")
    local = OllamaLocal("http://[::1]:11434")
    local._opener = Mock()
    local._opener.open.side_effect = TimeoutError()
    with pytest.raises(ErroOllama, match="comunicar"):
        local.instalados()


def teste_inferencia_local_nao_usa_proxy_ou_redirecionamento(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://ollama.com")
    with pytest.raises(ValueError, match="loopback"):
        criar_modelo_ollama("teste")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    modelo = criar_modelo_ollama("teste")
    assert modelo.client_kwargs["trust_env"] is False
    assert modelo.client_kwargs["follow_redirects"] is False
