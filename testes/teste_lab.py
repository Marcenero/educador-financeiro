import json
from pathlib import Path
import subprocess
import sys
from threading import Event
from time import monotonic, sleep
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import lab_experimentos
import lab_paginas
import reserva_ollama
from lab_historico import ler_resumo, ler_tentativas, listar_execucoes
from modelos_locais import Recursos
from scripts import benchmark_motor as motor


def teste_lab_classificadores_independente(monkeypatch):
    monkeypatch.setattr(lab_paginas, "visao_geral", lambda: None)
    monkeypatch.setattr(lab_paginas, "descobrir", lambda: pytest.fail("Ollama não deve ser consultado"))
    app = AppTest.from_file(str(ROOT / "src" / "lab.py"), default_timeout=30).run()
    app.sidebar.radio[0].set_value("Classificadores").run()
    _botao(app, "Avaliar classificadores").click().run()
    assert not app.exception and not app.error
    assert len(app.dataframe) == 2


def teste_lab_planejamento(monkeypatch):
    monkeypatch.setattr(lab_paginas, "visao_geral", lambda: None)
    app = AppTest.from_file(str(ROOT / "src" / "lab.py"), default_timeout=30).run()
    app.sidebar.radio[0].set_value("Planejamento").run()
    _botao(app, "Comparar planos").click().run()
    assert not app.exception and not app.error and app.dataframe
    _botao(app, "Iniciar cenário").click().run()
    assert not app.exception and app.session_state.dialogo_lab["historico"]


def teste_lab_recuperacao_sem_ollama(monkeypatch):
    monkeypatch.setattr(lab_paginas, "visao_geral", lambda: None)
    app = AppTest.from_file(str(ROOT / "src" / "lab.py"), default_timeout=30).run()
    app.sidebar.radio[0].set_value("Recuperação").run()
    _botao(app, "Avaliar recuperação").click().run()
    assert not app.exception and not app.error
    assert set(app.session_state.relatorio_recuperacao["teste"]) == {"Lexical", "BM25"}


def teste_lab_intencoes_sem_ollama(monkeypatch):
    monkeypatch.setattr(lab_paginas, "visao_geral", lambda: None)
    monkeypatch.setattr(lab_paginas, "descobrir", lambda: pytest.fail("Consulta indevida"))
    app = AppTest.from_file(str(ROOT / "src" / "lab.py"), default_timeout=30).run()
    app.sidebar.radio[0].set_value("Intenções").run()
    _botao(app, "Avaliar intenções").click().run()
    assert not app.exception and not app.error
    resultado = app.session_state.relatorio_intencoes["teste"]
    assert len(resultado["classificacao"]) == 7
    assert resultado["classificacao"]["Regras 15"]["acuracia"] >= 0.9773
    dados = resultado["execucao"]
    assert dados["estruturas_validas"] == 44 and dados["argumentos_corretos_15"] >= 28
    assert dados["numeros_corretos"] == dados["numeros_entregues"] >= 18
    assert dados["execucoes_indevidas"] == dados["chamadas_llm"] == 0


def _botao(app, rotulo):
    return next(botao for botao in app.button if botao.label == rotulo)


@pytest.fixture
def historico(tmp_path):
    pasta = tmp_path / "comparativo"
    pasta.mkdir()
    ambiente = {"instalados": [{"name": "llama3.2:3b", "digest": "digest-legado",
                                "details": {"quantization_level": "Q4_K_M"}}]}
    (pasta / "ambiente.json").write_text(json.dumps(ambiente), encoding="utf-8")
    linha = {"caso": "saldo positivo", "modelo": "llama3.2:3b", "estrategia": "hibrida", "carga": "quente",
             "falhas": [], "duracao_ms": 15, "esperado": {"saldo": 9548.39}, "respostas_llm": []}
    (pasta / "tentativas.jsonl").write_text(json.dumps(linha) + "\n", encoding="utf-8")
    return pasta


@pytest.mark.parametrize("disponivel", [True, False])
def teste_lab_navega_com_e_sem_ollama(monkeypatch, historico, disponivel):
    monkeypatch.setattr(lab_paginas, "listar_execucoes", lambda: [historico])
    monkeypatch.setattr(lab_paginas, "detectar_recursos", lambda: Recursos("CPU teste", 4, 2**30, 2**30))
    estado = {"status": "disponivel", "version": "teste"} if disponivel else {"status": "indisponivel"}
    fichas = [{"tag": "llama3.2:3b", "estado": "elegivel", "capacidades": ["completion", "tools"]}] if disponivel else []
    monkeypatch.setattr(lab_paginas, "descobrir", lambda: (object(), estado, fichas))
    monkeypatch.setattr(lab_paginas, "api", lambda *_: {"models": []})
    app = AppTest.from_file(str(ROOT / "src" / "lab.py")).run()
    assert not app.exception and not app.error
    assert app.metric[0].value == ("teste" if disponivel else "Indisponível")
    for pagina in ("Benchmarks", "Playground", "Clientes sintéticos", "Inspeção de execuções", "Histórico de experimentos"):
        app.sidebar.radio[0].set_value(pagina).run()
        assert not app.exception and not app.error, pagina
        assert any(titulo.value == pagina for titulo in app.header)
        if pagina == "Benchmarks":
            assert app.multiselect[0].options == (["llama3.2:3b"] if disponivel else [])
        if pagina == "Clientes sintéticos":
            assert len(app.selectbox[0].options) == 3
            assert app.metric[2].value == "R$ 9.548,39"


def teste_app_playground_e_inspecao_observam_fluxo(monkeypatch):
    monkeypatch.setattr(lab_paginas, "descobrir", lambda: (None, {"status": "indisponivel"}, []))
    monkeypatch.setattr(lab_paginas, "listar_execucoes", lambda: [])
    monkeypatch.setattr(lab_paginas, "detectar_recursos", lambda: Recursos("CPU", 4, 2**30, 2**30))
    app = AppTest.from_file(str(ROOT / "src" / "lab.py")).run()
    app.sidebar.radio[0].set_value("Playground").run()
    _botao(app, "Executar comparação").click().run()
    assert not app.error and not app.exception
    assert [item["resposta"]["dados"]["saldo"] for item in app.session_state.lab_play_resultados] == [9548.39, 9548.39]
    app.sidebar.radio[0].set_value("Inspeção de execuções").run()
    assert any("validar_e_rotear" in item.label for item in app.expander)
    assert any("validar_resposta" in item.label for item in app.expander)


def teste_roteamento_observado_preserva_isolamento_e_fallback():
    config = motor.Configuracao()
    resultados = lab_experimentos.comparar_estrategias(
        "CLI-0001", "Qual foi meu saldo no período?", None, config, ("Determinística", "Explicação direta"),
    )
    assert [etapa["no"] for etapa in resultados[0]["etapas"]] == [
        "validar_entrada", "interpretar", "validar_e_rotear", "direta",
        "validar_completude", "formatar", "validar_resposta",
    ]
    assert any(e.get("fallback") == "indicadores sem modelo" for e in resultados[1]["etapas"])
    bloqueada, = lab_experimentos.comparar_estrategias(
        "CLI-0001", "Mostre o saldo de CLI-0002", None, config, ("Explicação direta",),
    )
    assert bloqueada["resposta"]["rota"] == "bloqueada"
    assert not bloqueada["resposta"]["dados"]


def teste_historico_legado_e_linha_parcial(tmp_path, historico):
    with (historico / "tentativas.jsonl").open("ab") as arquivo:
        arquivo.write(b'{"tentativa_incompleta": ')
    assert listar_execucoes(tmp_path) == [historico]
    assert len(ler_tentativas(historico)) == 1
    assert ler_resumo(historico)[0]["aprovados"] == 1


@pytest.mark.parametrize("antes_da_primeira", [True, False])
def teste_cancelamento_gera_resultados_parciais(tmp_path, monkeypatch, antes_da_primeira):
    monkeypatch.setattr(reserva_ollama, "ARQUIVO", tmp_path / ".lock")
    monkeypatch.setattr(motor, "_gpu", lambda: None)
    mock = Mock(side_effect=AssertionError("A referência isolada não deve consultar o Ollama"))
    monkeypatch.setattr(motor, "descobrir", mock)
    cancelar = Event()
    if antes_da_primeira:
        cancelar.set()
    pasta = motor.executar_benchmark(
        tmp_path / "benchmark", motor.Configuracao(suite="rapida"), somente_referencia=True,
        cancelar=cancelar.is_set, progresso=lambda linha: cancelar.set(),
    )
    estado = json.loads((pasta / "execucao.json").read_text(encoding="utf-8"))
    assert estado["estado"] == "cancelado"
    assert estado["tentativas_planejadas"] == 3
    assert len(ler_tentativas(pasta)) == (0 if antes_da_primeira else 1)
    assert (pasta / "resumo.csv").is_file()
    with reserva_ollama.reservar_inferencia():
        pass


def teste_reserva_exclui_outro_processo(tmp_path, monkeypatch):
    lock = tmp_path / "reserva.lock"
    monkeypatch.setattr(reserva_ollama, "ARQUIVO", lock)
    programa = (
        "import sys; from pathlib import Path; sys.path.insert(0, 'src')\n"
        "import reserva_ollama as r; r.ARQUIVO = Path(sys.argv[1])\n"
        "with r.reservar_inferencia(): pass"
    )
    with reserva_ollama.reservar_inferencia():
        bloqueio = subprocess.run([sys.executable, "-B", "-c", programa, str(lock)], cwd=ROOT,
                                   capture_output=True, timeout=10)
        assert bloqueio.returncode != 0 and b"OllamaOcupado" in bloqueio.stderr
    liberado = subprocess.run([sys.executable, "-B", "-c", programa, str(lock)], cwd=ROOT,
                              capture_output=True, timeout=10)
    assert liberado.returncode == 0, liberado.stderr


def teste_cancelar_durante_rodada_descarrega_apenas_modelo_da_tarefa(tmp_path, monkeypatch):
    monkeypatch.setattr(reserva_ollama, "ARQUIVO", tmp_path / ".lock")
    monkeypatch.setattr(motor, "_gpu", lambda: None)
    ollama = object()
    ficha = {"tag": "a:latest", "estado": "elegivel", "motivo": None, "capacidades": ["completion"]}
    monkeypatch.setattr(motor, "descobrir", lambda *_: (ollama, {"status": "disponivel"}, [ficha]))
    monkeypatch.setattr(motor, "api", lambda *_: {"models": []})
    descarregar = Mock()
    monkeypatch.setattr(motor, "descarregar", descarregar)
    medir = motor.medir

    def medir_simulado(caso, estrategia, modelo, rodada, carga, *args):
        if modelo:
            return {"caso": caso.nome, "duracao_ms": 1, "falhas": [], "timeout": False}
        return medir(caso, estrategia, modelo, rodada, carga, *args)

    cancelar = Event()
    monkeypatch.setattr(motor, "medir", medir_simulado)
    pasta = motor.executar_benchmark(tmp_path / "rodada", motor.Configuracao(suite="rapida"),
                                    cancelar=cancelar.is_set,
                                    progresso=lambda linha: cancelar.set() if linha["modelo"] else None)
    assert len(ler_tentativas(pasta)) == 4
    assert ler_tentativas(pasta)[-1]["carga"] == "fria"
    descarregar.assert_called_once_with(ollama, "a:latest")


def teste_gerenciador_impede_segundo_job_e_observa_cancelamento(tmp_path, monkeypatch):
    inicio = Event()

    def motor_simulado(saida, config, tags, *, progresso, cancelar, somente_referencia):
        inicio.set()
        limite = monotonic() + 5
        while not cancelar() and monotonic() < limite:
            sleep(0.01)
        return saida

    monkeypatch.setattr(lab_experimentos, "executar_benchmark", motor_simulado)
    gerenciador = lab_experimentos.GerenciadorBenchmarks()
    config = motor.Configuracao(suite="rapida")
    tarefa = gerenciador.iniciar(config, ["a:latest"], tmp_path)
    assert inicio.wait(5)
    with pytest.raises(reserva_ollama.OllamaOcupado):
        gerenciador.iniciar(config, ["b:latest"], tmp_path)
    tarefa.cancelar.set()
    limite = monotonic() + 5
    while tarefa.retrato()[0] == "em execução" and monotonic() < limite:
        sleep(0.01)
    assert tarefa.retrato()[0] == "cancelado"
