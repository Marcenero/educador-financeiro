from __future__ import annotations

from dataclasses import replace
from typing import TypedDict

import streamlit as st

from data_loader import listar_clientes_para_interface
from fluxo import COMANDOS, Contexto, Solicitacao, executar_fluxo
from formatacao import moeda
from interface_modelos import SelecaoModelo, exibir_gerenciador, verificar_agente_local
from interface_pessoal import (
    apagar_dados_pessoais,
    descartar_importacao_pendente,
    exibir_dashboard,
    exibir_importacao,
    tem_dados_pessoais,
)
from memoria import construir_thread_id, criar_id_sessao, limpar_memoria
from roteamento import Modo
from servicos.servico_metas import calcular_aporte_mensal_necessario

_MODOS: dict[str, Modo] = {
    "Demonstração": "demonstracao",
    "Meus dados": "pessoal",
    "Visitante": "visitante",
}
_MAX_MENSAGENS = 12


class MensagemChat(TypedDict):
    role: str
    content: str


def _thread(perfil: str) -> str:
    return construir_thread_id(st.session_state["sessao_id"], perfil)


def _limpar_conversa(perfil: str) -> None:
    st.session_state["historicos"].pop(perfil, None)
    limpar_memoria(_thread(perfil))


def _resetar_ao_trocar_modelo(escolha: SelecaoModelo) -> None:
    anterior = st.session_state.get("modelo_anterior", "")
    if escolha.tag != anterior:
        for perfil in list(st.session_state["historicos"]):
            _limpar_conversa(perfil)
        st.session_state["modelo_anterior"] = escolha.tag


def _barra_lateral() -> tuple[Modo, str | None, SelecaoModelo]:
    with st.sidebar:
        st.title("FinGuia")
        modo = _MODOS[st.radio("Modo de utilização", list(_MODOS))]
        cliente = None
        if modo == "demonstracao":
            clientes = {item["cliente_id"]: item["nome"] for item in listar_clientes_para_interface()}
            cliente = st.selectbox(
                "Cliente sintético", clientes.keys(), key="perfil_selecionado",
                format_func=lambda item: f"{clientes[item]} · {item}",
            )
        if modo == "pessoal":
            if tem_dados_pessoais():
                st.button("Remover dados e conversa", on_click=apagar_dados_pessoais)
            return modo, None, SelecaoModelo()

        descartar_importacao_pendente()
        modelo = exibir_gerenciador()
        _resetar_ao_trocar_modelo(modelo)
        st.button("Limpar conversa", on_click=_limpar_conversa, args=(cliente or "VISITANTE",))
        return modo, cliente, modelo


def _exibir_simulador() -> None:
    with st.expander("Simulador de aportes mensais"):
        with st.form("simulador_aportes"):
            alvo = st.number_input("Valor da meta (R$)", min_value=0.01, max_value=1e9, value=5000.0)
            atual = st.number_input("Valor já guardado (R$)", min_value=0.0, max_value=1e9, value=500.0)
            meses = st.number_input("Prazo em meses", min_value=1, max_value=600, value=12)
            if st.form_submit_button("Calcular aporte"):
                resultado = calcular_aporte_mensal_necessario(alvo, atual, meses)
                st.metric("Aporte mensal necessário", moeda(resultado["aporte_mensal_necessario"]))
                st.caption("Simulação com aportes constantes e rentabilidade zero.")


def _exibir_chat(modo: Modo, cliente: str | None, contexto: Contexto) -> None:
    if modo == "pessoal":
        historico = st.session_state.setdefault("historico_pessoal", [])
    else:
        historico = st.session_state["historicos"].setdefault(cliente or "VISITANTE", [])
    for mensagem in historico:
        with st.chat_message(mensagem["role"]):
            _exibir_mensagem(mensagem)
    pergunta = st.chat_input("Digite sua pergunta", max_chars=2000, key=f"chat_{modo}")
    if not pergunta:
        return

    entrada: MensagemChat = {"role": "user", "content": pergunta}
    historico.append(entrada)
    with st.chat_message("user"):
        _exibir_mensagem(entrada)
    with st.chat_message("assistant"):
        try:
            pedido = Solicitacao(pergunta=pergunta, modo=modo, cliente_id=cliente)
            with st.spinner("Consultando o FinGuia"):
                contexto_turno = contexto
                if contexto.modelo and contexto.suporta_ferramentas and pergunta.strip().startswith("/agente "):
                    contexto_turno = replace(contexto, suporta_ferramentas=verificar_agente_local(contexto.modelo))
                resposta = executar_fluxo(pedido, contexto_turno)
            texto = resposta.texto
            if resposta.rota == "direta" and resposta.fontes:
                texto += f"\n\nFonte: {', '.join(resposta.fontes)}"
        except (RuntimeError, ValueError, OSError):
            texto = "A consulta falhou. Confira os dados disponíveis e tente novamente."
        saida: MensagemChat = {"role": "assistant", "content": texto}
        _exibir_mensagem(saida)
    historico.append(saida)
    del historico[:-_MAX_MENSAGENS]


def _exibir_mensagem(mensagem: MensagemChat) -> None:
    if mensagem["role"] == "user":
        st.text(mensagem["content"])
    else:
        st.markdown(mensagem["content"].replace("$", r"\$"))


def main() -> None:
    st.set_page_config(page_title="FinGuia", layout="centered")
    if "sessao_id" not in st.session_state:
        st.session_state["sessao_id"] = criar_id_sessao()
        st.session_state["historicos"] = {}
    modo, cliente, selecao = _barra_lateral()
    nome_modo = next(nome for nome, valor in _MODOS.items() if valor == modo)
    st.title(nome_modo)
    if modo == "pessoal":
        st.caption("A análise usa os dados confirmados nesta sessão.")
        with st.expander("Importar movimentações", expanded="dados_pessoais" not in st.session_state):
            exibir_importacao()
        dados = exibir_dashboard()
        if dados is not None:
            st.caption(COMANDOS)
            _exibir_chat(modo, cliente, Contexto(transacoes=dados))
        return

    if modo == "visitante":
        st.caption("Conceitos financeiros com fontes e simulação de aportes.")
        st.write("Experimente “O que é uma reserva de emergência?” ou “O que é liquidez?”")
        if selecao.tag:
            st.caption("Use /educacao seguido de uma pergunta para consultar o modelo local.")
        _exibir_simulador()
    else:
        st.caption(f"Consultando os dados sintéticos de {cliente}.")
        with st.expander("Consultas disponíveis"):
            st.write(COMANDOS)
            st.write("Consulte também /metas e /dividas.")
            if selecao.tag:
                st.write("Use /explicar saldo para acrescentar uma explicação ao cálculo.")
            if "tools" in selecao.capacidades:
                st.write("Use /agente seguido de uma consulta que combine fontes ou ferramentas.")
    _exibir_chat(
        modo, cliente,
        Contexto(modelo=selecao.tag or None, suporta_ferramentas=selecao.agente_experimental,
                 thread_id=_thread(cliente or "VISITANTE")),
    )


if __name__ == "__main__":
    main()
