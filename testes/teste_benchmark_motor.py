import json
import sys
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modelos_locais import ErroOllama, ModeloInstalado
from scripts import benchmark_motor as motor
from scripts.benchmark_relatorios import comparar, resumir


class OllamaSimulado:
    base_url = "http://127.0.0.1:11434"

    def __init__(self, capacidades):
        self.capacidades = capacidades
        self.chamadas = []

    def instalados(self):
        return [ModeloInstalado(tag, 200, tag, "Q4_K_M") for tag in self.capacidades]

    def _eventos(self, caminho, corpo, timeout):
        self.chamadas.append(caminho)
        if caminho == "/api/show":
            yield {"capabilities": self.capacidades[corpo["model"]]}
        elif caminho == "/api/version":
            yield {"version": "teste"}
        elif caminho == "/api/ps":
            yield {"models": []}
        else:
            raise AssertionError(caminho)


def ler(saida, nome):
    return json.loads((saida / nome).read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def recursos_simulados(monkeypatch):
    monkeypatch.setattr(motor, "_gpu", lambda: None)


@pytest.mark.parametrize("indisponivel", [False, True])
def teste_referencia_sem_modelos(tmp_path, indisponivel):
    ollama = OllamaSimulado({})
    if indisponivel:
        ollama.instalados = Mock(side_effect=ErroOllama("sem conexão"))
    config = motor.Configuracao(suite="rapida")
    destino = motor.executar_benchmark(tmp_path / "execucao", config, ollama=ollama)
    assert ler(destino, "ambiente.json")["ollama"]["status"] == ("indisponivel" if indisponivel else "disponivel")
    resumo = ler(destino, "resumo.json")
    assert len(resumo) == 1 and resumo[0]["n"] == resumo[0]["aprovados"] == 3
    assert resumo[0]["chamadas_llm"] == 0
    segundo = motor.executar_benchmark(destino, config, ollama=ollama)
    assert segundo.parent == destino and segundo != destino
    assert (destino / "resumo.csv").is_file() and (destino / "resumo.md").is_file()


def teste_descoberta_e_estados_de_tentativas(tmp_path):
    ollama = OllamaSimulado({"vetor:latest": ["embedding"], "outra:latest": ["completion"]})
    destino = motor.executar_benchmark(tmp_path / "execucao", motor.Configuracao(suite="rapida"),
                                       ["vetor", "ausente"], ollama=ollama)
    linhas = ler(destino, "evidencias.json")
    assert [item["estado"] for item in linhas] == ["nao_suportado", "ignorado", "nao_selecionado"]
    assert not any(item["avaliado"] for item in linhas)
    assert "/api/generate" not in ollama.chamadas
    total = ler(destino, "resumo.json")
    assert sum(item["nao_suportados"] for item in total) == 9
    assert sum(item["ignorados"] for item in total) == 9


def teste_ordem_alternada_e_ferramentas_nao_anunciadas(tmp_path, monkeypatch):
    ollama = OllamaSimulado({"a:latest": ["completion", "tools"], "b:latest": ["completion"]})
    medir_original = motor.medir
    ordem = []

    def medir(caso, estrategia, modelo, rodada, carga, *args):
        if not modelo:
            return medir_original(caso, estrategia, modelo, rodada, carga, *args)
        if carga == "fria":
            ordem.append(modelo)
        return {"caso": caso.nome, "rota_esperada": caso.rota, "duracao_ms": 1,
                "falhas": [], "timeout": False, "erros_llm": [], "respostas_llm": []}

    monkeypatch.setattr(motor, "medir", medir)
    config = motor.Configuracao(suite="rapida", ordem="alternada", repeticoes=2)
    destino = motor.executar_benchmark(tmp_path / "execucao", config, ollama=ollama)
    assert ordem == ["a:latest", "b:latest", "b:latest", "a:latest"]
    total = ler(destino, "resumo.json")
    assert sum(item["nao_suportados"] for item in total if item["modelo"] == "b:latest") == 6


def teste_timeout_causado_e_denominadores():
    erro = RuntimeError("falha")
    erro.__cause__ = httpx.ReadTimeout("leitura")
    assert motor.eh_timeout(erro)
    assert not motor.eh_timeout(RuntimeError("texto com timeout"))
    base = dict(modelo="a", estrategia="agente", carga="quente")
    resumo, = resumir([
        dict(base, resultado="falha", duracao_ms=10, categorias_falha=["timeout"], timeout=True),
        dict(base, resultado="aprovado", duracao_ms=20),
        dict(base, resultado="ignorado"),
        dict(base, resultado="nao_suportado", ferramentas_previstas=1),
    ])
    assert (resumo["n"], resumo["executadas"], resumo["mediana_ms"]) == (4, 2, 15)
    assert resumo["categorias_falha"]["timeout"] == {"n": 1, "taxa": 0.5}
    assert resumo["ferramentas_planejadas"] == 1


def teste_comparacao_coincidencia_e_cenarios_distintos(tmp_path):
    config = motor.Configuracao(suite="rapida")
    a = motor.executar_benchmark(tmp_path / "a", config, ollama=OllamaSimulado({}))
    b = motor.executar_benchmark(tmp_path / "b", config, ollama=OllamaSimulado({}))
    assert len(comparar(a, b)["comparaveis"]) == 1
    c = motor.executar_benchmark(tmp_path / "c", motor.Configuracao(), ollama=OllamaSimulado({}))
    assert not comparar(a, c)["comparaveis"]


@pytest.mark.parametrize("campos", [{"contexto": 0}, {"temperatura": 3}, {"tokens": 9000},
                                    {"timeout": 0}, {"repeticoes": 101}])
def teste_limites_de_configuracao(campos):
    with pytest.raises(ValidationError):
        motor.Configuracao(**campos)
