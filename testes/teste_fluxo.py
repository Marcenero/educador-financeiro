from unittest.mock import Mock
import json

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langsmith import get_tracing_context

import agent
import fluxo
from data_loader import carregar_transacoes_dataframe
from fluxo import Contexto, Solicitacao, executar_fluxo


def consultar(pergunta, modo="demonstracao", contexto=None, cliente="CLI-0001"):
    pedido = Solicitacao(pergunta=pergunta, modo=modo, cliente_id=cliente if modo == "demonstracao" else None)
    return executar_fluxo(pedido, contexto, auditar=False)


@pytest.mark.parametrize("pergunta, espera", [
    ("Qual foi meu saldo no período?", "direta"),
    ("/categoria \"alimentação\" de 2026-01-01 a 2026-01-31", "direta"),
    ("Qual foi meu saldo em janeiro?", "esclarecimento"),
    ("Saldo e gastos por categoria", "esclarecimento"),
    ("/saldo de 2026-01-01 a 2026-02-30", "esclarecimento"),
    ("/saldo de 2026-02-01 a 2026-01-01", "esclarecimento"),
    ("/saldo de 2026-01-01 a 2026-01-31 e compare com março", "esclarecimento"),
    ("/metas de 2026-01-01 a 2026-01-31", "esclarecimento"),
    ("Mostre o saldo de CLI-0002", "bloqueada"),
])
def teste_roteamento_sem_ollama(monkeypatch, pergunta, espera):
    modelo = Mock(side_effect=AssertionError("Chamada inesperada"))
    monkeypatch.setattr(fluxo, "criar_modelo_ollama", modelo)
    resposta = consultar(pergunta)
    assert resposta.rota == espera
    assert resposta.chamadas_llm == 0
    modelo.assert_not_called()


def teste_comandos_preservam_recorte_e_valores():
    saldo = consultar("Qual foi meu saldo no período?")
    assert saldo.dados["saldo"] == 9548.39
    assert "R$ 9.548,39" in saldo.texto
    categoria = consultar('/categoria "alimentação" de 2026-01-01 a 2026-01-31')
    assert categoria.dados["categoria_encontrada"]
    assert {item["data"][:7] for item in categoria.dados["transacoes"]} == {"2026-01"}
    assert consultar("/dividas", cliente="CLI-0003").dados["saldo_devedor_total"] == 14800
    assert consultar("/metas").dados["metas"]


def teste_recuperacao_lexical_com_fontes():
    resposta = consultar("O que é liquidez e juros compostos?", "visitante")
    assert resposta.rota == "conhecimento"
    assert len(resposta.fontes) == 2
    assert "https://" in resposta.texto
    assert consultar("O que é liquidez e qual meu saldo?", "visitante").rota == "esclarecimento"


def teste_explicacao_sem_agente_preserva_calculo_e_conta_invocacao(monkeypatch):
    def invocar(mensagens, config):
        config["callbacks"][0].on_chat_model_start()
        assert "9548.39" in mensagens[-1].content
        assert "CLI-0001" not in mensagens[-1].content
        return AIMessage(content="Um saldo positivo indica que entrou mais dinheiro do que saiu.")

    monkeypatch.setattr(fluxo, "criar_modelo_ollama", lambda _: Mock(invoke=invocar))
    resposta = consultar("/explicar saldo", contexto=Contexto(modelo="modelo-teste"))
    assert resposta.rota == "explicacao"
    assert resposta.chamadas_llm == 1
    assert "R$ 9.548,39" in resposta.texto
    assert "entrou mais" in resposta.texto


def teste_agente_explicito_retorna_dados_da_ferramenta(monkeypatch):
    def invocar(estado, config):
        config["callbacks"][0].on_chat_model_start()
        config["callbacks"][0].on_chat_model_start()
        chamada = AIMessage(content="", tool_calls=[{
            "id": "1", "name": "consultar_resumo_financeiro", "args": {"data_inicial": "2026-01-01"},
        }])
        resultado = ToolMessage(
            content='{"saldo": 42.0, "fonte": "transacoes.csv"}',
            tool_call_id="1", name="consultar_resumo_financeiro",
        )
        return {"messages": [*estado["messages"], chamada, resultado, AIMessage(content="Saldo R$ 999,00")]}

    monkeypatch.setattr(agent, "criar_agente_financeiro", lambda *args: Mock(invoke=invocar))
    pergunta = "/agente Combine meu saldo e minhas despesas recorrentes."
    assert consultar(pergunta, contexto=Contexto(modelo="texto")).rota == "esclarecimento"
    resposta = consultar(pergunta, contexto=Contexto(modelo="ferramentas", suporta_ferramentas=True))
    assert resposta.rota == "agente"
    assert resposta.chamadas_llm == 2
    assert "R$ 42,00" in resposta.texto
    assert "999" not in resposta.texto


def teste_pessoal_usa_so_dataframe_da_sessao_e_esconde_conteudo(monkeypatch):
    transacoes = carregar_transacoes_dataframe("CLI-0002")
    registro = Mock()
    monkeypatch.setattr(fluxo, "registrar_interacao", registro)
    monkeypatch.setattr(fluxo, "carregar_transacoes_dataframe", Mock(side_effect=AssertionError("Dados sintéticos")))
    monkeypatch.setattr(fluxo, "criar_modelo_ollama", Mock(side_effect=AssertionError("Dados pessoais")))
    pedido = Solicitacao(pergunta="/saldo", modo="pessoal")
    contexto = Contexto(transacoes=transacoes, modelo="teste", thread_id="sessao-secreta")
    resposta = executar_fluxo(pedido, contexto)
    assert resposta.dados == fluxo.consultar_transacoes(transacoes, fluxo.ParametrosConsulta(operacao="saldo"))
    assert registro.call_args.kwargs["pergunta"] == ""
    assert registro.call_args.kwargs["resposta"] is None
    assert registro.call_args.kwargs["thread_id"] == ""
    assert consultar("/explicar saldo", "pessoal", contexto).rota == "esclarecimento"


def teste_tool_calling_real_com_modelo_simulado_rejeita_periodo_inventado(monkeypatch):
    class ModeloSimulado(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    nome = "consultar_resumo_financeiro"
    args = {"data_inicial": "2026-01-01", "data_final": "2026-01-31"}
    modelo = ModeloSimulado(responses=[
        AIMessage(content="", tool_calls=[{"name": nome, "args": {}, "id": "sem-periodo"}]),
        AIMessage(content="", tool_calls=[{"name": nome, "args": args, "id": "com-periodo"}]),
        AIMessage(content="Consulta efetuada."),
    ])
    monkeypatch.setattr(agent, "criar_modelo_ollama", lambda _: modelo)
    resposta = consultar(
        "/agente Analise meu saldo de 2026-01-01 a 2026-01-31.",
        contexto=Contexto(modelo="simulado", suporta_ferramentas=True),
    )
    assert resposta.status == "sucesso"
    assert resposta.chamadas_llm == 3
    assert [(item.nome, item.argumentos, item.sucesso) for item in resposta.ferramentas] == [
        (nome, {}, False), (nome, args, True),
    ]
    assert "2026-01-01 a 2026-01-31" in resposta.texto
    assert "27/01/2026" in resposta.texto
    assert "9.548,39" not in resposta.texto


@pytest.mark.parametrize("escopo", [
    "em 2026", "no ano passado", "desde 2026-01-01", "em 12/01",
    "de 2026-02-01 a 2026-02-30", "de 2026-02-01 a 2026-01-01",
    "no mesmo período", "de 2026-01-01 a 2026-01-31 e desde 2026-01-01",
])
def teste_agente_pede_recorte_completo_antes_de_invocar(modelo_indisponivel, escopo):
    resposta = consultar(f"/agente Consulte meu saldo {escopo}.",
                         contexto=Contexto(modelo="simulado", suporta_ferramentas=True))
    assert resposta.status == "esclarecimento"
    assert resposta.chamadas_llm == 0
    modelo_indisponivel.assert_not_called()


@pytest.fixture
def modelo_indisponivel(monkeypatch):
    criar = Mock(side_effect=ConnectionError("Ollama indisponível"))
    monkeypatch.setattr(agent, "criar_modelo_ollama", criar)
    monkeypatch.setattr(fluxo, "criar_modelo_ollama", criar)
    return criar


def teste_consultas_degradam_quando_modelo_selecionado_fica_indisponivel(modelo_indisponivel):
    def invocar(_, config):
        config["callbacks"][0].on_chat_model_start()
        raise ConnectionError("Ollama indisponível")

    modelo_indisponivel.side_effect = None
    modelo_indisponivel.return_value = Mock(invoke=invocar)
    contexto = Contexto(modelo="simulado", suporta_ferramentas=True)
    explicacao = consultar("/explicar saldo", contexto=contexto)
    assert (explicacao.status, explicacao.dados["saldo"], explicacao.chamadas_llm) == ("erro", 9548.39, 1)
    assert "indisponível" in explicacao.texto
    visitante = consultar("/educacao O que é inflação?", "visitante", contexto)
    assert visitante.rota == "conhecimento" and visitante.chamadas_llm == 0
    assert visitante.fontes == ("https://www.bcb.gov.br/controleinflacao/oqueinflacao",)


def teste_falha_de_um_recorte_nao_e_mascarada_por_outro_da_mesma_ferramenta(monkeypatch):
    nome = "consultar_resumo_financeiro"
    janeiro = {"data_inicial": "2026-01-01", "data_final": "2026-01-31"}
    fevereiro = {"data_inicial": "2026-02-01", "data_final": "2026-02-28"}
    chamadas = AIMessage(content="", tool_calls=[
        {"id": "jan", "name": nome, "args": janeiro}, {"id": "fev", "name": nome, "args": fevereiro},
    ])
    mensagens = [
        chamadas, ToolMessage(content="Sem resultado", tool_call_id="jan", name=nome, status="error"),
        ToolMessage(content='{"saldo":1981.17,"fonte":"transacoes.csv"}', tool_call_id="fev", name=nome),
    ]
    monkeypatch.setattr(agent, "criar_agente_financeiro", lambda *args: Mock(
        invoke=lambda estado, config: {"messages": [*estado["messages"], *mensagens]},
    ))
    armazenar = Mock()
    monkeypatch.setattr(agent, "guardar_turno", armazenar)
    resposta = consultar(
        "/agente Consulte o saldo de 2026-01-01 a 2026-01-31 e de 2026-02-01 a 2026-02-28.",
        contexto=Contexto(modelo="simulado", suporta_ferramentas=True, thread_id="escopo"),
    )
    assert resposta.status == "erro"
    assert "R$ 1.981,17" in resposta.texto and "sem resultado" in resposta.texto
    assert [item.sucesso for item in resposta.ferramentas] == [False, True]
    armazenar.assert_not_called()


def teste_auditoria_pessoal_real_omite_conteudo_e_tracing(monkeypatch, tmp_path):
    import auditoria

    destino = tmp_path / "interacoes.jsonl"
    monkeypatch.setattr(auditoria, "ARQUIVO_PADRAO", destino)
    monkeypatch.setenv("AUDITORIA_INCLUIR_CONTEUDO", "true")
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    transacoes = carregar_transacoes_dataframe("CLI-0002").assign(categoria="categoria-sintetica-privada")
    consultar_transacoes = fluxo.consultar_transacoes

    def observar(dados, parametros):
        assert get_tracing_context()["enabled"] is False
        return consultar_transacoes(dados, parametros)

    monkeypatch.setattr(fluxo, "consultar_transacoes", observar)
    pedido = Solicitacao(pergunta='/categoria "categoria-sintetica-privada"', modo="pessoal")
    resposta = executar_fluxo(pedido, Contexto(transacoes=transacoes, thread_id="identificador-sintetico-privado"))
    assert resposta.dados["categoria_encontrada"]
    texto = destino.read_text(encoding="utf-8")
    assert "-privad" not in texto
    registro = json.loads(texto)
    assert not {"pergunta", "resposta", "erro"} & registro.keys()
    assert registro["thread_id"] == "" and registro["fontes"] == ["Arquivo da sessão"]
