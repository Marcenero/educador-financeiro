from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage, HumanMessage

import agent
from auditoria import conteudo_deve_ser_registrado
from ferramentas.ferramenta_transacoes import criar_ferramentas_transacoes
from memoria import CHECKPOINTER, guardar_turno, ler_historico, limpar_memoria


def teste_ferramenta_recorrentes_respeita_periodo():
    ferramentas = {item.name: item for item in criar_ferramentas_transacoes("CLI-0001")}
    ferramenta = ferramentas["consultar_gastos_recorrentes"]
    assert ferramenta.invoke({})["gastos_recorrentes"]
    assert ferramenta.invoke({"data_inicial": "2000-01-01", "data_final": "2000-01-31"})["gastos_recorrentes"] == []


def teste_ferramenta_categoria_retorna_periodo():
    ferramentas = {item.name: item for item in criar_ferramentas_transacoes("CLI-0001")}
    ferramenta = ferramentas["consultar_gasto_de_categoria"]
    resultado = ferramenta.invoke({"categoria": "alimentação"})
    assert resultado["periodo_formatado"] == f"{resultado['periodo_inicial']} a {resultado['periodo_final']}"
    assert ferramenta.invoke({"categoria": "alimentação", "data_final": "2000-01-01"})["periodo_formatado"] is None


def teste_resposta_anterior_nao_substitui_turno_sem_texto():
    mensagens = [AIMessage(content="Resposta anterior"), HumanMessage(content="Nova pergunta"), AIMessage(content="")]
    with pytest.raises(agent.ErroAgenteFinanceiro):
        agent.extrair_resposta_final({"messages": mensagens})


def teste_contexto_limitado_e_isolado_por_perfil_modelo_e_chamada(monkeypatch):
    chamadas = []

    def invocar(entrada, config):
        mensagens = entrada["messages"]
        chamadas.append((mensagens, config["configurable"]["thread_id"]))
        return {"messages": [*mensagens, AIMessage(content="Resposta atual")]}

    monkeypatch.setattr(agent, "criar_agente_financeiro", lambda *args: Mock(invoke=invocar))
    monkeypatch.setattr(agent, "registrar_interacao", Mock())
    limpar_memoria("regressao")
    try:
        for numero in range(5):
            agent.executar_pergunta("CLI-0001", str(numero), "regressao", modelo="a")
        assert len(chamadas[-1][0]) == 5
        agent.executar_pergunta("CLI-0001", "novo modelo", "regressao", modelo="b")
        agent.executar_pergunta("CLI-0002", "outro perfil", "regressao", modelo="a")
        agent.executar_pergunta("CLI-0001", "outra sessão", "outra-sessao", modelo="a")
        agent.executar_pergunta("CLI-0001", "sem sessão")
        agent.executar_pergunta("CLI-0001", "outra chamada sem sessão")
        assert all(len(mensagens) == 1 for mensagens, _ in chamadas[-5:])
        assert len({chave for _, chave in chamadas}) == len(chamadas)
        assert all(not list(CHECKPOINTER.list({"configurable": {"thread_id": chave}})) for _, chave in chamadas)
    finally:
        limpar_memoria("regressao")
        limpar_memoria("outra-sessao")


def teste_memoria_descarta_turno_longo_inteiro_sem_reaproveitar_contexto_antigo():
    chave = ("turno-longo", "CLI-0001", "a")
    resultado = AIMessage(content="Resposta.", tool_calls=[{"name": "saldo", "args": {}, "id": "1"}])
    try:
        guardar_turno(chave, HumanMessage(content="a" * 800), resultado)
        pergunta, resposta = ler_historico(chave)
        assert len(pergunta.text) == 800 and resposta.text == "Resposta." and not resposta.tool_calls
        guardar_turno(chave, HumanMessage(content="a" * 801 + " de 2026-01-01 a 2026-01-31"), resultado)
        assert not ler_historico(chave)
        guardar_turno(chave, HumanMessage(content="nova consulta"), AIMessage(content="a" * 801))
        assert not ler_historico(chave)
    finally:
        limpar_memoria(chave[0])


def teste_mudar_modelo_padrao_separa_contexto(monkeypatch):
    criar = Mock()
    criar.return_value.invoke.side_effect = lambda estado, config: {
        "messages": [*estado["messages"], AIMessage(content="Resposta deste turno.")],
    }
    monkeypatch.setattr(agent, "criar_agente_financeiro", criar)
    monkeypatch.setattr(agent, "registrar_interacao", Mock())
    try:
        monkeypatch.setenv("OLLAMA_MODEL", "primeiro")
        agent.executar_pergunta("CLI-0001", "pergunta um", "troca-padrao")
        monkeypatch.setenv("OLLAMA_MODEL", "segundo")
        agent.executar_pergunta("CLI-0001", "pergunta dois", "troca-padrao")
        mensagens = criar.return_value.invoke.call_args.args[0]["messages"]
        assert [item.text for item in mensagens] == ["pergunta dois"]
    finally:
        limpar_memoria("troca-padrao")


def teste_auditoria_conteudo_desligado_por_padrao(monkeypatch):
    monkeypatch.delenv("AUDITORIA_INCLUIR_CONTEUDO", raising=False)
    assert not conteudo_deve_ser_registrado()
