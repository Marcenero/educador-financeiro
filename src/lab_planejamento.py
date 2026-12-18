"""Laboratório restrito a cenários sintéticos do FinGuia."""
from time import monotonic

import pandas as pd
import streamlit as st

from avaliacao_planos import CLIENTE, ESTRATEGIAS, VERSAO, avaliar, corpus
from dialogos import Dialogo
from fluxo import Contexto, Solicitacao
from modelos_locais import ErroOllama, OllamaLocal


def planejamento():
    st.header("Planejamento e diálogos")
    st.caption(f"{VERSAO} · Perfil sintético {CLIENTE} · Use apenas exemplos fictícios.")
    grupo = st.radio("Conjunto de cenários", ["teste", "ajuste"], horizontal=True)
    casos = {c["id"]: c for c in corpus() if c["grupo"] == grupo}
    ids = st.multiselect("Cenários", list(casos), default=list(casos))
    modelo = None
    if st.checkbox("Ativar experimentos com modelos locais"):
        try:
            tags = [m.tag for m in OllamaLocal().instalados()]
        except ErroOllama:
            tags = []
        if tags:
            modelo = st.selectbox("Modelo instalado", tags)
        else:
            st.warning("Sem modelo disponível. Experimentos offline continuam habilitados.")
    opcoes = ESTRATEGIAS if modelo else ESTRATEGIAS[:2]
    metodos = st.multiselect("Estratégias", opcoes, default=opcoes[:2])
    if st.button("Comparar planos", disabled=not ids or not metodos):
        with st.spinner("Executando cenários sintéticos…"):
            st.session_state.rel_planos = avaliar(metodos, modelo, grupo, ids)
    if rel := st.session_state.get("rel_planos"):
        st.subheader("Última comparação")
        st.caption(f"{rel['grupo']} · {rel['modelo'] or 'Sem modelo'} · Mediana por diálogo em ms, CPU em ms, RAM do sistema em bytes.")
        resultados = rel["estrategias"]
        st.dataframe(pd.DataFrame({k: v["metricas"] for k, v in resultados.items()}).T)
        metodo = st.selectbox("Inspecionar estratégia", list(resultados))
        linhas = resultados[metodo]["casos"]
        item = st.selectbox("Execução", range(len(linhas)), format_func=lambda i: linhas[i]["id"])
        st.json(linhas[item])
    st.subheader("Interagir com o grafo")
    caso = st.selectbox("Cenário inicial", list(casos))
    ia = bool(modelo and st.checkbox("Solicitar ordem ao modelo após confirmação"))
    escopo = (caso, modelo, ia)
    sessao = st.session_state.get("dialogo_lab")
    if not sessao or sessao["escopo"] != escopo or monotonic() - sessao["acesso"] >= 1800:
        sessao = st.session_state.dialogo_lab = dict(escopo=escopo, motor=Dialogo(), historico=[], acesso=monotonic())
    motor = sessao["motor"]
    inicial = ("/plano-ia " if ia else "/plano ") + casos[caso]["pedido"]
    st.code(inicial)
    texto = None
    if st.button("Iniciar cenário"):
        motor.limpar()
        sessao["historico"].clear()
        texto = inicial
    elif motor.revisao:
        with st.form("retomar_plano", clear_on_submit=True):
            mensagem = st.text_input("Resposta sintética, correção ou comando", max_chars=2000)
            if st.form_submit_button("Retomar") and mensagem.strip():
                texto = mensagem.strip()
    if texto:
        pedido = Solicitacao(pergunta=texto, modo="demonstracao", cliente_id=CLIENTE)
        ctx = Contexto(modelo=modelo, suporta_ferramentas=ia)
        resultado = motor.processar(pedido, ctx, motor.revisao)
        sessao["historico"].append((texto, resultado))
        sessao["acesso"] = monotonic()
        st.rerun()
    for pergunta, resultado in sessao["historico"]:
        st.text(pergunta)
        st.write(resultado.resposta.texto)
        with st.expander("Estado, plano, argumentos e resultados"):
            st.json(resultado.model_dump(mode="json"))
