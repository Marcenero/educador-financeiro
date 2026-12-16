from __future__ import annotations

import os
from dataclasses import dataclass

import streamlit as st

from modelos_locais import (
    CATALOGO, GB, ErroOllama, OllamaLocal, detectar_recursos, evidencia_modelo,
    normalizar_tag, permite_agente_experimental, qualificar_modelo, recomendar_modelos,
)


@dataclass(frozen=True)
class SelecaoModelo:
    tag: str = ""
    capacidades: frozenset[str] = frozenset()
    agente_experimental: bool = False


def verificar_agente_local(tag: str) -> bool:
    try:
        ollama = OllamaLocal()
        return permite_agente_experimental(qualificar_modelo(ollama, tag, ollama.instalados()))
    except ErroOllama:
        return False


def _atualizar() -> None:
    st.session_state.pop("erro_ollama", None)
    try:
        st.session_state["modelos_instalados"] = OllamaLocal().instalados()
    except ErroOllama as erro:
        st.session_state["modelos_instalados"] = []
        st.session_state["erro_ollama"] = str(erro)
    tags = {item.tag for item in st.session_state["modelos_instalados"]}
    if st.session_state.get("ollama_ativo", SelecaoModelo()).tag not in tags:
        st.session_state.pop("ollama_ativo", None)


def _selecionar(tag: str, agente_experimental: bool = False) -> None:
    try:
        escolha = SelecaoModelo()
        if tag:
            ollama = OllamaLocal()
            modelo = qualificar_modelo(ollama, tag, ollama.instalados())
            agente = agente_experimental and permite_agente_experimental(modelo)
            if agente_experimental and not agente:
                st.warning("A instalação atual não atende ao critério para planejamento experimental.")
            escolha = SelecaoModelo(modelo.tag, modelo.capacidades, agente)
        st.session_state["ollama_ativo"] = escolha
    except ErroOllama as erro:
        st.error(str(erro))


def _baixar(tag: str, confirmado: bool) -> None:
    barra = st.progress(0, text="Solicitando download ao Ollama")
    try:
        for evento in OllamaLocal().baixar(tag, confirmado=confirmado):
            percentual = min(max(evento.concluido / evento.total, 0), 1) if evento.total > 0 else 0
            if evento.status == "success":
                barra.progress(1.0, text="Download concluído")
            elif evento.total:
                barra.progress(float(percentual), text=f"Arquivo atual — {percentual:.0%}")
            else:
                barra.progress(0, text=evento.status or "Preparando download")
        _atualizar()
        st.success(f"{normalizar_tag(tag)} está disponível para seleção.")
    except ErroOllama as erro:
        barra.empty()
        st.error(str(erro))


def exibir_gerenciador() -> SelecaoModelo:
    with st.expander("Modelos locais"):
        st.caption("Use o FinGuia sem modelo ou selecione um modelo instalado no Ollama.")
        if st.button("Consultar Ollama"):
            _atualizar()
        if erro := st.session_state.get("erro_ollama"):
            st.warning(erro)

        instalados = st.session_state.get("modelos_instalados", [])
        tags = [item.tag for item in instalados]
        if st.button("Ver recursos do computador"):
            st.session_state["recursos_ollama"] = detectar_recursos()
        if recursos := st.session_state.get("recursos_ollama"):
            st.caption(f"{recursos.cpu} · {recursos.cpus_logicas} CPUs lógicas · {recursos.ram_disponivel / GB:.1f} GB de RAM disponível")
            if recursos.disco_livre is not None:
                st.caption(f"{recursos.disco_livre / GB:.1f} GB livres no disco dos modelos")
            for gpu in recursos.gpus:
                vram = f"{gpu.vram_livre / GB:.1f} GB livres" if gpu.vram_livre is not None else "VRAM disponível desconhecida"
                st.caption(f"{gpu.nome} · {vram}")
            sugestoes = recomendar_modelos(recursos, instalados)
            st.caption("Estimativa para contexto de cerca de 4 mil tokens.")
            st.write(", ".join(modelo.tag for modelo in sugestoes[:5]) or "Nenhuma sugestão com os recursos detectados.")

        if tags:
            try:
                tag_padrao = normalizar_tag(os.getenv("OLLAMA_MODEL", ""))
            except ErroOllama:
                tag_padrao = ""
            qual = st.selectbox(
                "Modelo instalado", ["", *tags],
                index=tags.index(tag_padrao) + 1 if tag_padrao in tags else 0,
                format_func=lambda tag: tag or "Sem modelo",
            )
            ficha_instalada = next((item for item in instalados if item.tag == qual), None)
            agente = False
            if ficha_instalada:
                evidencia = evidencia_modelo(ficha_instalada)
                if evidencia:
                    st.caption(f"Benchmark híbrido · {evidencia.hibrido_aprovados}/{evidencia.hibrido_tentativas} aprovações")
                else:
                    st.caption("Instalação sem avaliação correspondente no benchmark.")
                if permite_agente_experimental(ficha_instalada):
                    agente = st.checkbox("Habilitar planejamento experimental", key=f"agente:{qual}")
            if st.button("Aplicar modelo"):
                _selecionar(qual, agente)
        escolha = st.session_state.get("ollama_ativo", SelecaoModelo())
        if escolha.tag:
            capacidades = ", ".join(sorted(escolha.capacidades)) or "capacidades não informadas pelo servidor"
            st.caption(f"Em uso · {escolha.tag} · {capacidades}")
            if escolha.agente_experimental:
                st.caption("Planejamento experimental habilitado nesta seleção.")

        if "modelos_instalados" in st.session_state and not st.session_state.get("erro_ollama"):
            catalogo = {item.tag: item for item in CATALOGO}
            tag_catalogo = st.selectbox("Catálogo para download", [*catalogo, "Outro modelo local"])
            if tag_catalogo in catalogo:
                ficha = catalogo[tag_catalogo]
                st.caption(f"Até cerca de {ficha.tamanho_gb:g} GB · {ficha.nota_ferramentas}")
                st.markdown(f"[Ficha do modelo]({ficha.fonte})")
            with st.form("baixar_modelo"):
                tag = st.text_input("Tag no Ollama") if tag_catalogo == "Outro modelo local" else tag_catalogo
                confirmado = st.checkbox("Confirmo o download deste modelo no Ollama")
                if st.form_submit_button("Baixar modelo"):
                    _baixar(tag, confirmado)
    return st.session_state.get("ollama_ativo", SelecaoModelo())
