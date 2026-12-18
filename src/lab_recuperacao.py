import pandas as pd
import streamlit as st

from avaliacao_recuperacao import VERSAO, avaliar


def recuperacao():
    st.header("Recuperação e RAG local")
    st.caption(f"{VERSAO} · Perguntas sintéticas · Até dois documentos por resposta · Sem geração")
    incluir = st.checkbox("Incluir EmbeddingGemma 300M já instalado no Ollama local")
    if st.button("Avaliar recuperação"):
        with st.spinner("Comparando os resultados da base educativa…"):
            st.session_state.relatorio_recuperacao = avaliar(incluir)
    relatorio = st.session_state.get("relatorio_recuperacao")
    if not relatorio:
        st.info("A comparação lexical funciona sem Ollama. Nenhum modelo será baixado.")
        return
    grupo = st.radio("Conjunto", ["teste", "ajuste"], horizontal=True)
    resultados = relatorio[grupo]
    validos = {nome: r for nome, r in resultados.items() if "metricas" in r}
    for nome, r in resultados.items():
        if "erro" in r:
            st.warning(f"{nome} · {r['erro']}")
    st.dataframe(pd.DataFrame({nome: r["metricas"] for nome, r in validos.items()}).T)
    st.caption("O ranking considera perguntas com resposta. A CPU exclui o servidor Ollama. "
               "BM25, cosseno e fusão têm escalas diferentes.")
    casos = validos["BM25"]["casos"]
    indice = st.selectbox("Pergunta", range(len(casos)), format_func=lambda i: casos[i]["pergunta"])
    st.write("Documentos esperados", ", ".join(casos[indice]["alvos"]) or "Nenhum")
    for nome, r in validos.items():
        caso = r["casos"][indice]
        st.subheader(f"{nome} · {caso['ms']:.2f} ms")
        if caso["documentos"]:
            st.dataframe(caso["documentos"], hide_index=True, column_config={
                "fonte": st.column_config.LinkColumn("Fonte")
            })
        else:
            st.caption("Sem evidência suficiente.")
