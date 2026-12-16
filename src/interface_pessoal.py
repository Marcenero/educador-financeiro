from __future__ import annotations

from hashlib import sha256
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit.runtime.memory_uploaded_file_manager import MemoryUploadedFileManager
from streamlit.runtime.scriptrunner import get_script_run_ctx

from fluxo import consultar_transacoes
from formatacao import moeda
from importacao import CAMPOS, OBRIGATORIOS, ErroImportacao, ler_arquivo, preparar_movimentacoes, sugerir_colunas
from roteamento import ParametrosConsulta

_EXEMPLO = Path(__file__).resolve().parents[1] / "dados" / "exemplo_importacao.csv"
_ESTADO_IMPORTACAO = ("tabela_importada", "previa_importada")


def _chave_upload() -> str:
    return f"upload_pessoal_{st.session_state.get('geracao_upload', 0)}"


def tem_dados_pessoais() -> bool:
    return any(chave in st.session_state for chave in (*_ESTADO_IMPORTACAO, "dados_pessoais")) or (
        st.session_state.get(_chave_upload()) is not None
    )


def _limpar_importacao() -> None:
    arquivo = st.session_state.get(_chave_upload())
    if arquivo is not None:
        contexto = get_script_run_ctx()
        if contexto and isinstance(contexto.uploaded_file_mgr, MemoryUploadedFileManager):
            contexto.uploaded_file_mgr.remove_file(contexto.session_id, arquivo.file_id)
    for chave in _ESTADO_IMPORTACAO:
        st.session_state.pop(chave, None)
    st.session_state["geracao_upload"] = st.session_state.get("geracao_upload", 0) + 1


def apagar_dados_pessoais() -> None:
    _limpar_importacao()
    st.session_state.pop("dados_pessoais", None)
    st.session_state.pop("historico_pessoal", None)


def descartar_importacao_pendente() -> None:
    if st.session_state.get(_chave_upload()) is not None or any(chave in st.session_state for chave in _ESTADO_IMPORTACAO):
        _limpar_importacao()


def exibir_importacao() -> None:
    st.download_button("Baixar CSV de exemplo", _EXEMPLO.read_bytes(), file_name=_EXEMPLO.name, mime="text/csv")
    arquivo = st.file_uploader(
        "Arquivo de movimentações", type=["csv", "xlsx"],
        help="Até 5 MiB e 10 mil movimentações. A importação lê a primeira aba do XLSX.",
        max_upload_size=5, key=_chave_upload(),
    )
    if arquivo is None:
        for chave in _ESTADO_IMPORTACAO:
            st.session_state.pop(chave, None)
        return
    conteudo = arquivo.getvalue()
    assinatura = (arquivo.name, sha256(conteudo).hexdigest())
    cache = st.session_state.get("tabela_importada")
    if cache is None or cache[0] != assinatura:
        st.session_state.pop("previa_importada", None)
        try:
            tabela = ler_arquivo(arquivo.name, conteudo)
        except ErroImportacao as erro:
            st.session_state.pop("tabela_importada", None)
            st.error(str(erro))
            return
        st.session_state["tabela_importada"] = (assinatura, tabela)
    else:
        tabela = cache[1]

    st.dataframe(tabela.head(8).astype(str), hide_index=True)
    st.caption("Mapeie data e valor. Se deixar Tipo vazio, valores positivos entram como receita e negativos como despesa.")
    colunas = [None, *tabela.columns]
    sugestoes = sugerir_colunas(list(tabela.columns))
    mapeamento = {}
    for campo, nomes in CAMPOS.items():
        obrigatorio = " (obrigatório)" if campo in OBRIGATORIOS else ""
        selecao = st.selectbox(
            nomes[0] + obrigatorio, colunas,
            index=colunas.index(sugestoes.get(campo)),
            key=f"mapa_{assinatura[1]}_{campo}",
            format_func=lambda item: item if item is not None else "Sem coluna",
        )
        if selecao is not None:
            mapeamento[campo] = selecao

    previa = st.session_state.get("previa_importada")
    if previa is not None and previa[0] != mapeamento:
        st.session_state.pop("previa_importada")
        previa = None
    if st.button("Validar e gerar prévia"):
        try:
            validado = preparar_movimentacoes(tabela, mapeamento)
        except ErroImportacao as erro:
            st.error(str(erro))
        else:
            previa = (mapeamento, validado)
            st.session_state["previa_importada"] = previa

    if previa is not None:
        _, validado = previa
        st.success(f"{len(validado)} movimentações válidas.")
        st.dataframe(validado.head(15), hide_index=True)
        if st.button("Confirmar importação", type="primary"):
            st.session_state["dados_pessoais"] = validado
            st.session_state.pop("historico_pessoal", None)
            _limpar_importacao()
            st.rerun()


def exibir_dashboard() -> pd.DataFrame | None:
    dados = st.session_state.get("dados_pessoais")
    if dados is None:
        return None
    st.subheader("Indicadores")
    datas = pd.to_datetime(dados["data"])
    periodo = st.date_input(
        "Período do painel", value=(datas.min().date(), datas.max().date()),
        min_value=datas.min().date(), max_value=datas.max().date(), format="DD/MM/YYYY",
    )
    if not isinstance(periodo, tuple) or len(periodo) != 2:
        st.info("Selecione a data inicial e a data final do painel.")
        return dados
    inicio, fim = periodo
    resumo = consultar_transacoes(dados, ParametrosConsulta(operacao="resumo", inicio=inicio, fim=fim))
    paineis = st.columns(3)
    for coluna, campo, rotulo in zip(paineis, ("saldo", "entradas", "saidas"), ("Saldo", "Receitas", "Despesas")):
        coluna.metric(rotulo, moeda(resumo[campo]))
    st.caption(f"{resumo['quantidade_transacoes']} movimentações no recorte selecionado")
    categorias = consultar_transacoes(dados, ParametrosConsulta(operacao="categorias", inicio=inicio, fim=fim))["categorias"]
    if categorias:
        st.subheader("Despesas por categoria")
        st.bar_chart(pd.Series(dict(list(categorias.items())[:15]), name="Despesas em R$"))
        if len(categorias) > 15:
            st.caption("As 15 categorias com maior despesa.")
    meses = consultar_transacoes(dados, ParametrosConsulta(operacao="comparar", inicio=inicio, fim=fim))["comparacao_mensal"]
    if meses:
        st.subheader("Entradas, saídas e saldo por mês")
        st.line_chart(pd.DataFrame(meses).set_index("mes").rename(columns={"entradas": "Receitas", "saidas": "Despesas", "saldo": "Saldo"}))
    recorrentes = consultar_transacoes(dados, ParametrosConsulta(operacao="recorrentes", inicio=inicio, fim=fim))["gastos_recorrentes"]
    with st.expander("Despesas marcadas como recorrentes"):
        if recorrentes:
            st.dataframe(recorrentes, hide_index=True)
        else:
            st.caption("Sem despesas marcadas como recorrentes no recorte.")
    return dados
