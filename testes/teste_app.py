from datetime import date
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
from streamlit.runtime.memory_uploaded_file_manager import MemoryUploadedFileManager
from streamlit.testing.v1 import AppTest

from interface_modelos import SelecaoModelo
from modelos_locais import ErroOllama, ModeloInstalado

APP_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "app.py"
)

def teste_app_carrega_sem_excecao():
    app = AppTest.from_file(str(APP_PATH))
    app.run(timeout=20)

    assert not app.exception
    assert any("FinGuia" in item.value for item in app.title)

def teste_app_possui_seletor_de_cliente():
    app = AppTest.from_file(str(APP_PATH))
    app.run(timeout=20)

    assert len(app.selectbox) == 1
    assert app.selectbox[0].value == "CLI-0001"

def teste_app_possui_entrada_de_chat():
    app = AppTest.from_file(str(APP_PATH))
    app.run(timeout=20)

    assert len(app.chat_input) == 1


def _botao(app, label):
    return next(botao for botao in app.button if botao.label == label)


def teste_modos_e_importacao_isolada():
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("Meus dados").run()
    assert not app.exception
    assert not app.chat_input
    exemplo = APP_PATH.parents[1] / "dados" / "exemplo_importacao.csv"
    app.file_uploader[0].upload(exemplo.name, exemplo.read_bytes(), "text/csv").run()
    assert "dados_pessoais" not in app.session_state
    _botao(app, "Validar e gerar prévia").click().run()
    assert "dados_pessoais" not in app.session_state
    _botao(app, "Confirmar importação").click().run()
    assert not app.exception
    assert app.metric[0].value == "R$ 4.308,50"
    app.chat_input[0].set_value("/saldo").run()
    assert any("4.308,50" in elemento.value for elemento in app.markdown)

    outra_sessao = AppTest.from_file(str(APP_PATH)).run()
    outra_sessao.radio[0].set_value("Meus dados").run()
    assert "dados_pessoais" not in outra_sessao.session_state
    assert not outra_sessao.metric
    app.radio[0].set_value("Demonstração").run()
    app.chat_input[0].set_value("/saldo").run()
    assert any("9.548,39" in elemento.value for elemento in app.markdown)
    app.radio[0].set_value("Meus dados").run()
    _botao(app, "Remover dados e conversa").click().run()
    assert "dados_pessoais" not in app.session_state
    assert "historico_pessoal" not in app.session_state
    assert "tabela_importada" not in app.session_state
    assert "previa_importada" not in app.session_state


def teste_visitante_responde_sem_ollama_e_simula_aporte():
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("Visitante").run()
    assert not app.exception
    assert not app.selectbox
    _botao(app, "Calcular aporte").click().run()
    assert app.metric[0].value == "R$ 375,00"
    app.chat_input[0].set_value("O que é liquidez?").run()
    assert any("Consultar a fonte" in elemento.value for elemento in app.markdown)


def teste_xlsx_valido_invalido_e_troca_de_arquivo_na_interface(monkeypatch):
    removidos = []
    remover = MemoryUploadedFileManager.remove_file

    def observar(gerenciador, sessao, arquivo):
        removidos.extend(item.name for item in gerenciador.get_files(sessao, [arquivo]))
        remover(gerenciador, sessao, arquivo)
        assert not gerenciador.get_files(sessao, [arquivo])

    monkeypatch.setattr(MemoryUploadedFileManager, "remove_file", observar)
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("Meus dados").run()
    app.file_uploader[0].upload("corrompido.xlsx", b"sem planilha", "application/octet-stream").run()
    assert app.error and not app.exception
    _botao(app, "Remover dados e conversa").click().run()
    assert not app.error
    assert "corrompido.xlsx" in removidos

    livro = Workbook()
    livro.active.append(("Data", "Valor", "Categoria"))
    livro.active.append((date(2026, 1, 31), 100, "Receita"))
    livro.active.append((date(2026, 2, 1), -24.5, "Alimentação  da família"))
    destino = BytesIO()
    livro.save(destino)
    livro.close()
    app.file_uploader[0].upload("extrato.xlsx", destino.getvalue(), "application/octet-stream").run()
    _botao(app, "Validar e gerar prévia").click().run()
    _botao(app, "Confirmar importação").click().run()
    assert "extrato.xlsx" in removidos
    assert app.metric[0].value == "R$ 75,50"
    app.date_input[0].set_value((date(2026, 2, 1), date(2026, 2, 1))).run()
    assert app.metric[0].value == "-R$ 24,50"
    app.chat_input[0].set_value('/categoria "Alimentação da família" de 2026-02-01 a 2026-02-01').run()
    assert any("24,50" in elemento.value for elemento in app.markdown)

    app.file_uploader[0].upload("invalido.csv", b"Data;Valor\n31/02/2026;10\n", "text/csv").run()
    _botao(app, "Validar e gerar prévia").click().run()
    assert app.error and not app.exception
    assert not any(botao.label == "Confirmar importação" for botao in app.button)
    assert app.metric[0].value == "-R$ 24,50"
    app.radio[0].set_value("Visitante").run()
    assert "invalido.csv" in removidos
    assert not app.dataframe and not app.metric
    assert not any("24,50" in item.value for item in app.markdown)
    app.radio[0].set_value("Meus dados").run()
    assert "dados_pessoais" in app.session_state
    _botao(app, "Remover dados e conversa").click().run()
    assert not app.metric and not app.chat_input and not app.error


def teste_indisponibilidade_do_ollama_preserva_interface_direta(monkeypatch):
    import interface_modelos

    class OllamaIndisponivel:
        def instalados(self):
            raise ErroOllama("Ollama indisponível.")

    monkeypatch.setattr(interface_modelos, "OllamaLocal", OllamaIndisponivel)
    app = AppTest.from_file(str(APP_PATH)).run()
    _botao(app, "Consultar Ollama").click().run()
    assert app.warning and not app.exception
    app.chat_input[0].set_value("/explicar saldo").run()
    assert any("9.548,39" in item.value and "Selecione um modelo" in item.value for item in app.markdown)


def teste_troca_modelo_limpa_conversas_e_consulta_capacidades(monkeypatch):
    import interface_modelos

    class OllamaSimulado:
        def instalados(self):
            return [ModeloInstalado("modelo-a:latest", 500), ModeloInstalado("modelo-b:latest", 1000)]

        def capacidades(self, tag):
            return frozenset({"completion", "tools"} if tag == "modelo-b:latest" else {"completion"})

    monkeypatch.setattr(interface_modelos, "OllamaLocal", OllamaSimulado)
    app = AppTest.from_file(str(APP_PATH)).run()
    _botao(app, "Consultar Ollama").click().run()
    selecionador = next(item for item in app.selectbox if item.label == "Modelo instalado")
    selecionador.set_value("modelo-a:latest").run()
    _botao(app, "Aplicar modelo").click().run()
    app.chat_input[0].set_value("/saldo").run()
    assert app.session_state["historicos"]["CLI-0001"]
    selecionador = next(item for item in app.selectbox if item.label == "Modelo instalado")
    selecionador.set_value("modelo-b:latest").run()
    _botao(app, "Aplicar modelo").click().run()
    assert not app.exception
    assert app.session_state["ollama_ativo"] == SelecaoModelo("modelo-b:latest", frozenset({"completion", "tools"}))
    assert not app.session_state["historicos"]["CLI-0001"]
