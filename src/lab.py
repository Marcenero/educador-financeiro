"""Entrada independente do FinGuia Lab."""
from pathlib import Path
import sys

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab_paginas import benchmarks, classificadores, clientes, historico, inspecao, intencoes, playground, visao_geral
from lab_recuperacao import recuperacao
from lab_planejamento import planejamento

st.set_page_config(page_title="FinGuia Lab", layout="wide")
st.title("FinGuia Lab")
st.sidebar.title("FinGuia Lab")
st.sidebar.caption("Ambiente local · clientes sintéticos")
paginas = {
    "Visão geral": visao_geral,
    "Benchmarks": benchmarks,
    "Classificadores": classificadores,
    "Intenções": intencoes,
    "Recuperação": recuperacao,
    "Planejamento": planejamento,
    "Playground": playground,
    "Clientes sintéticos": clientes,
    "Inspeção de execuções": inspecao,
    "Histórico de experimentos": historico,
}
pagina = st.sidebar.radio("Página", tuple(paginas))
try:
    paginas[pagina]()
except (OSError, ValueError, RuntimeError) as erro:
    st.error(f"A página não pôde ser concluída. {erro}")
