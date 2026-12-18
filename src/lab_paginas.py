"""Páginas Streamlit do laboratório local."""
import json
import platform

import pandas as pd
import streamlit as st

from data_loader import listar_clientes_para_interface
from formatacao import moeda
from lab_experimentos import BENCHMARKS, ESTRATEGIAS, comparar_estrategias, consultar_cliente
from lab_historico import EXPORTAVEIS, ler_json, ler_resumo, ler_tentativas, listar_execucoes, nome_execucao
from modelos_locais import ErroOllama, ModeloInstalado, detectar_recursos, evidencia_modelo
from scripts.benchmark_motor import Configuracao, api, descobrir
from scripts.benchmark_relatorios import comparar


def intencoes():
    from avaliacao_intencoes import VERSAO, avaliar

    st.header("Intenções e roteamento")
    st.caption(f"{VERSAO} · perguntas sintéticas · execução sem modelo de linguagem")
    if st.button("Avaliar intenções"):
        with st.spinner("Verificando intenções, parâmetros e cálculos…"):
            st.session_state.relatorio_intencoes = avaliar()
    relatorio = st.session_state.get("relatorio_intencoes")
    if not relatorio:
        st.info("Compare as estratégias e inspecione os pedidos de esclarecimento do grafo.")
        return
    conjunto = st.radio("Conjunto de perguntas", ["validacao", "teste"], horizontal=True)
    resultados = relatorio[conjunto]
    metricas = resultados["classificacao"]
    st.dataframe(pd.DataFrame(metricas).T.drop(columns="erros").astype(float))
    st.caption("Cobertura mede a proporção de rótulos que indicam uma consulta ou conceito. "
               "O grafo executa apenas as regras da etapa 15.")
    metodo = st.selectbox("Erros de classificação", list(metricas))
    if erros := metricas[metodo]["erros"]:
        st.dataframe(erros)
    else:
        st.success("Nenhum erro de classificação neste conjunto.")
    st.subheader("Execução determinística")
    execucao = resultados["execucao"]
    st.json({k: v for k, v in execucao.items() if k != "inspecao"})
    casos = {item["pergunta"]: item for item in execucao["inspecao"]}
    pergunta = st.selectbox("Inspecionar pergunta", list(casos))
    st.json(casos[pergunta])
    st.download_button("Exportar roteamento JSON", json.dumps(relatorio, ensure_ascii=False, indent=2),
                       file_name=f"{VERSAO}.json", mime="application/json")


def classificadores():
    from avaliacao_categorias import VERSAO, avaliar

    st.header("Classificadores de movimentações")
    st.caption(f"{VERSAO} · somente cenários sintéticos · sem Ollama")
    if st.button("Avaliar classificadores"):
        with st.spinner("Comparando regras, similaridade e modelos locais…"):
            st.session_state.avaliacao_categorias = avaliar()
    relatorio = st.session_state.get("avaliacao_categorias")
    if not relatorio:
        st.info("Execute a avaliação para comparar cobertura, qualidade e custo de inferência.")
        return
    st.write("Amostras por conjunto", relatorio["tamanhos"])
    parte = st.radio("Conjunto", ["validacao", "teste"], horizontal=True)
    medidas = relatorio["resultados"][parte]
    st.dataframe(pd.DataFrame(medidas).T.drop(columns="matriz").astype(float))
    st.caption("Indevidos contam sugestões em casos sem categoria. CPU por lote e pico de memória Python "
               "excluem o treinamento. O F1 macro considera as 12 categorias financeiras.")
    nome = st.selectbox("Matriz de confusão", list(medidas))
    rotulos = relatorio["classes"]
    st.caption("Linhas indicam o resultado esperado. Colunas indicam a previsão.")
    st.dataframe(pd.DataFrame(medidas[nome]["matriz"], index=rotulos, columns=rotulos))
    st.download_button("Exportar avaliação JSON", json.dumps(relatorio, ensure_ascii=False, indent=2),
                       file_name=f"{VERSAO}.json", mime="application/json")


def _inventario():
    atualizar = st.button("Atualizar Ollama", key="lab_atualizar")
    if atualizar or "lab_inventario" not in st.session_state:
        ollama, estado, fichas = descobrir()
        residentes = None
        if estado["status"] == "disponivel":
            try:
                residentes = [item["name"] for item in api(ollama, "/api/ps")["models"]]
            except ErroOllama:
                pass
        st.session_state.lab_inventario = estado, fichas, residentes
    return st.session_state.lab_inventario


def _modelos_elegiveis():
    estado, fichas, _ = _inventario()
    if estado["status"] != "disponivel":
        st.info("Ollama indisponível. As rotas determinísticas e o histórico continuam disponíveis.")
    return [ficha["tag"] for ficha in fichas if ficha["estado"] == "elegivel"]


def _cliente(chave):
    perfis = {item["cliente_id"]: item["nome"] for item in listar_clientes_para_interface()}
    return st.selectbox("Cliente sintético", list(perfis), format_func=lambda ident: f"{ident} · {perfis[ident]}", key=chave)


def _parametros():
    cols = st.columns(4)
    return dict(
        temperatura=cols[0].number_input("Temperatura", 0.0, 2.0, 0.0, step=0.1),
        contexto=cols[1].number_input("Contexto (tokens)", 512, 131072, 4096, step=512),
        tokens=cols[2].number_input("Limite de geração", 1, 8192, 500),
        timeout=cols[3].number_input("Timeout por chamada (s)", 1, 600, 90),
    )


def _tabela(linhas):
    if linhas:
        st.dataframe(linhas, hide_index=True, width="stretch")


def _downloads(pasta, chave):
    with st.expander("Exportar arquivos"):
        relatorios = {p.name: "application/xml" if p.suffix == ".xml" else "text/plain"
                      for p in pasta.glob("pytest-*") if p.suffix in {".xml", ".txt"}}
        for nome, mime in (EXPORTAVEIS | relatorios).items():
            caminho = pasta / nome
            if caminho.is_file() and not caminho.is_symlink():
                st.download_button(nome, caminho.read_bytes(), file_name=nome, mime=mime,
                                   key=f"{chave}-{nome}", on_click="ignore")


def _mostrar_resumo(pasta):
    resumo = ler_resumo(pasta)
    if not resumo:
        st.info("Nenhuma tentativa registrada.")
        return
    cols = st.columns(4)
    for coluna, campo, legenda in zip(cols, ("n", "aprovados", "falhas", "timeouts"),
                                      ("Tentativas", "Aprovações", "Reprovações", "Timeouts")):
        valores = [linha[campo] for linha in resumo if campo in linha]
        coluna.metric(legenda, sum(valores) if valores else "—")
    _tabela(resumo)
    recortes = ler_json(pasta, "por_rota_complexidade.json", [])
    if recortes:
        with st.expander("Métricas por rota e complexidade"):
            _tabela(recortes)
    integracoes = ler_json(pasta, "integracoes.json", [])
    if integracoes:
        with st.expander("Testes de integração"):
            _tabela(integracoes)
    falhas_operacionais = ler_json(pasta, "falhas_operacionais.json", [])
    if falhas_operacionais:
        with st.expander("Falhas operacionais"):
            _tabela(falhas_operacionais)


def visao_geral():
    st.header("Visão geral")
    estado, fichas, residentes = _inventario()
    cols = st.columns(3)
    cols[0].metric("Ollama", estado.get("version", "Indisponível"))
    cols[1].metric("Modelos locais", len(fichas))
    execucoes = listar_execucoes()
    cols[2].metric("Benchmarks gravados", len(execucoes))
    st.caption(f"{platform.system()} · Python {platform.python_version()}")
    if residentes is not None:
        st.caption("Residentes · " + (", ".join(residentes) or "nenhum"))
    if estado["status"] != "disponivel":
        st.info("Ollama indisponível. Consultas sintéticas e resultados gravados permanecem acessíveis.")
    st.subheader("Hardware")
    atualizar_hardware = st.button("Atualizar hardware")
    if atualizar_hardware or "lab_hardware" not in st.session_state:
        st.session_state.lab_hardware = detectar_recursos()
    recursos = st.session_state.lab_hardware
    cols = st.columns(3)
    cols[0].metric("CPUs lógicas", recursos.cpus_logicas)
    cols[1].metric("RAM disponível", f"{recursos.ram_disponivel / 2**30:.2f} GiB")
    cols[2].metric("Disco disponível", f"{recursos.disco_livre / 2**30:.2f} GiB" if recursos.disco_livre is not None else "—")
    st.caption(recursos.cpu or "CPU não identificada")
    _tabela([{"GPU": gpu.nome, "VRAM livre (GiB)": round(gpu.vram_livre / 2**30, 2) if gpu.vram_livre is not None else None,
              "VRAM total (GiB)": round(gpu.vram_total / 2**30, 2) if gpu.vram_total is not None else None}
             for gpu in recursos.gpus])
    if fichas:
        st.subheader("Modelos instalados")
        linhas = []
        for ficha in fichas:
            modelo = ModeloInstalado(ficha["tag"], ficha.get("bytes", 0), ficha.get("digest", ""))
            evidencia = evidencia_modelo(modelo)
            tool_calling = (f"{evidencia.argumentos_corretos}/{evidencia.argumentos_previstos} argumentos corretos"
                            if evidencia else "Sem evidência homologada para este digest")
            linhas.append({"Tag": ficha["tag"], "Quantização": ficha.get("quantizacao", ""),
                           "Anunciado": ", ".join(ficha.get("capacidades", [])), "Estado": ficha["estado"],
                           "Tool Calling medido": tool_calling,
                           "Agente aprovado": f"{evidencia.agente_aprovados}/{evidencia.agente_tentativas}" if evidencia else "—"})
        _tabela(linhas)
    if execucoes:
        pasta = st.selectbox("Benchmark para consulta", execucoes, format_func=nome_execucao, key="lab_visao_execucao")
        _mostrar_resumo(pasta)


@st.fragment(run_every=1)
def _progresso_benchmark():
    tarefa = BENCHMARKS.atual
    if tarefa is None:
        return
    estado, erro, contagens, recentes = tarefa.retrato()
    registrados = sum(n for chave, n in contagens.items() if chave != "timeouts")
    st.progress(min(registrados / max(tarefa.planejadas, 1), 1.0),
                text=f"{registrados}/{tarefa.planejadas} tentativas · {estado}")
    cols = st.columns(5)
    for coluna, chave, rotulo in zip(cols, ("aprovado", "falha", "ignorado", "nao_suportado", "timeouts"),
                                    ("Aprovações", "Reprovações", "Ignoradas", "Sem suporte", "Timeouts")):
        coluna.metric(rotulo, contagens.get(chave, 0))
    if estado == "em execução":
        if st.button("Cancelar avaliação", disabled=tarefa.cancelar.is_set()):
            tarefa.cancelar.set()
        if tarefa.cancelar.is_set():
            st.info("Cancelamento solicitado. A etapa em andamento será concluída e salva.")
        elif registrados == tarefa.planejadas:
            st.info("Finalizando o relatório e os testes de integração, se selecionados.")
    if erro:
        st.error(erro)
    _tabela([{campo: item.get(campo) for campo in ("modelo", "caso", "estrategia", "resultado", "duracao_ms", "timeout", "falhas", "motivo")}
             for item in recentes])
    if estado != "em execução" and tarefa.saida.is_dir():
        _mostrar_resumo(tarefa.saida)
        _downloads(tarefa.saida, "lab-tarefa")


def benchmarks():
    st.header("Benchmarks")
    tags = _modelos_elegiveis()
    with st.form("lab_benchmark"):
        modelos = st.multiselect("Modelos instalados", tags)
        referencia = st.checkbox("Somente referência determinística")
        cols = st.columns(3)
        suite = cols[0].selectbox("Suíte", ("rapida", "completa"), format_func={"rapida": "Rápida", "completa": "Completa"}.get)
        repeticoes = cols[1].number_input("Repetições", 1, 100, 1)
        ordem = cols[2].selectbox("Ordem", ("fixa", "alternada"))
        parametros = _parametros()
        integracoes = st.checkbox("Incluir testes de integração")
        iniciou = st.form_submit_button("Iniciar avaliação", type="primary")
    if iniciou:
        if not modelos and not referencia:
            st.warning("Selecione modelos ou escolha somente a referência determinística.")
        else:
            try:
                config = Configuracao(suite=suite, repeticoes=repeticoes, ordem=ordem,
                                      integracoes=integracoes, **parametros)
                BENCHMARKS.iniciar(config, () if referencia else modelos, somente_referencia=referencia)
            except (ValueError, RuntimeError) as erro:
                st.error(str(erro))
    _progresso_benchmark()


def _mostrar_experimento(info, *, inspecao=False):
    st.subheader(info["estrategia"])
    for aviso in info.get("avisos", []):
        st.warning(aviso)
    if info.get("erro"):
        st.error(info["erro"])
    resposta = info.get("resposta")
    if resposta:
        cols = st.columns(4)
        cols[0].metric("Rota", resposta["rota"])
        cols[1].metric("Chamadas LLM", resposta["chamadas_llm"])
        cols[2].metric("Latência", f"{resposta['duracao_ms']:.1f} ms")
        taxa = info.get("tokens_s")
        cols[3].metric("Tokens/s", f"{taxa:.1f}" if taxa is not None else "—")
        st.caption(f"{resposta['status']} · {info.get('modelo') or 'Sem modelo'}")
        st.text(resposta["texto"])
        if resposta["dados"]:
            with st.expander("Dados estruturados"):
                st.json(resposta["dados"])
        if resposta["fontes"]:
            st.text("Fontes · " + ", ".join(resposta["fontes"]))
        if resposta["ferramentas"]:
            with st.expander("Ferramentas, argumentos e resultados"):
                st.json(resposta["ferramentas"])
    if info.get("timeout"):
        st.warning("Timeout observado no cliente.")
    if info.get("erros_llm"):
        with st.expander("Erros do cliente Ollama"):
            st.json(info["erros_llm"])
    if inspecao:
        for etapa in info.get("etapas", []):
            with st.expander(f"{etapa['no']} · {etapa['desde_inicio_ms']:.1f} ms"):
                st.json(etapa)


def playground():
    st.header("Playground")
    tags = _modelos_elegiveis()
    with st.form("lab_playground"):
        cliente = _cliente("lab_play_cliente")
        modelo = st.selectbox("Modelo para o experimento", [None, *tags], format_func=lambda tag: tag or "Sem modelo")
        estrategias = st.multiselect("Estratégias", ESTRATEGIAS, default=(ESTRATEGIAS[0], ESTRATEGIAS[-1]))
        pergunta = st.text_area("Prompt sintético", "Qual foi meu saldo no período?", max_chars=1980)
        agente = st.checkbox("Permitir ferramentas nas estratégias com agente")
        parametros = _parametros()
        iniciou = st.form_submit_button("Executar comparação", type="primary")
    if iniciou:
        if not estrategias or not pergunta.strip():
            st.warning("Informe um prompt e selecione ao menos uma estratégia.")
        else:
            try:
                with st.spinner("Executando o experimento local"):
                    st.session_state.lab_play_resultados = comparar_estrategias(
                        cliente, pergunta, modelo, Configuracao(**parametros), estrategias, permitir_agente=agente,
                    )
            except (ValueError, RuntimeError) as erro:
                st.error(str(erro))
    resultados = st.session_state.get("lab_play_resultados", [])
    for info in resultados:
        _mostrar_experimento(info)
    if resultados:
        st.download_button("Exportar Playground", json.dumps(resultados, ensure_ascii=False, indent=2),
                           "playground.json", "application/json", on_click="ignore")


def clientes():
    st.header("Clientes sintéticos")
    cliente = _cliente("lab_dados_cliente")
    transacoes, indicadores = consultar_cliente(cliente)
    resumo = indicadores["Resumo"]["dados"]
    cols = st.columns(3)
    for coluna, campo, titulo in zip(cols, ("entradas", "saidas", "saldo"), ("Receitas", "Despesas", "Saldo")):
        if campo in resumo:
            coluna.metric(titulo, moeda(resumo[campo]))
    abas = st.tabs(("Transações", *indicadores))
    with abas[0]:
        st.dataframe(transacoes, hide_index=True, width="stretch")
    for aba, indicador in zip(abas[1:], indicadores.values()):
        with aba:
            st.text(indicador["texto"])
            if indicador["dados"]:
                st.json(indicador["dados"])


def inspecao():
    st.header("Inspeção de execuções")
    resultados = st.session_state.get("lab_play_resultados", [])
    fontes = ["Benchmarks gravados"]
    if resultados:
        fontes.insert(0, "Último Playground")
    fonte = st.radio("Origem", fontes, horizontal=True)
    if fonte == "Último Playground":
        for info in resultados:
            _mostrar_experimento(info, inspecao=True)
        return
    execucoes = listar_execucoes()
    if not execucoes:
        st.info("Nenhum benchmark gravado.")
        return
    pasta = st.selectbox("Execução", execucoes, format_func=nome_execucao, key="lab_inspecao_execucao")
    linhas = ler_tentativas(pasta)
    if not linhas:
        st.info("Nenhuma tentativa registrada nesta execução.")
        return
    indice = st.selectbox("Tentativa", range(len(linhas)),
                          format_func=lambda i: f"{i + 1} · {linhas[i].get('modelo') or 'Referência'} · {linhas[i]['caso']}")
    item = {k: v for k, v in linhas[indice].items() if k != "respostas_llm"}
    st.json(item)
    st.caption("Os artefatos de benchmark mostram as medições e as ferramentas gravadas por tentativa.")


def historico():
    st.header("Histórico de experimentos")
    execucoes = listar_execucoes()
    if not execucoes:
        st.info("Nenhum benchmark gravado.")
        return
    pasta = st.selectbox("Execução", execucoes, format_func=nome_execucao, key="lab_historico_execucao")
    estado = ler_json(pasta, "execucao.json")
    if estado:
        st.caption(f"{estado['estado']} · {estado['tentativas_registradas']}/{estado['tentativas_planejadas']} tentativas registradas")
    elif not (pasta / "resumo.json").is_file():
        st.info("Execução em andamento ou interrompida sem resumo final.")
    _mostrar_resumo(pasta)
    with st.expander("Modelos, digests, configurações e versões"):
        ambiente = ler_json(pasta, "ambiente.json", {})
        inventario = ambiente.get("instalados", ambiente.get("modelos", []))
        st.json({**{chave: ambiente.get(chave) for chave in ("head", "ollama", "versoes", "python", "avaliacao", "config")},
                 "modelos": [{chave: item.get(chave) for chave in ("tag", "name", "digest", "details", "quantizacao", "capacidades")}
                             for item in inventario] if isinstance(inventario, list) else list(inventario)})
    _downloads(pasta, "lab-historico")
    anteriores = [item for item in execucoes if item != pasta and (item / "tentativas.jsonl").is_file()]
    if anteriores:
        anterior = st.selectbox("Comparar com", [None, *anteriores],
                               format_func=lambda item: nome_execucao(item) if item else "Selecione uma execução")
        if anterior and (pasta / "tentativas.jsonl").is_file():
            comparacao = comparar(anterior, pasta)
            if comparacao["variacoes_ambiente"]:
                st.warning("Os ambientes diferem em " + ", ".join(comparacao["variacoes_ambiente"]) + ".")
            pares = comparacao["comparaveis"]
            if pares:
                metrica = st.selectbox("Métrica do gráfico", ("mediana_ms", "p95_ms", "taxa_falhas", "tokens_s"))
                pontos = [{"Grupo": f"{item['modelo'] or 'Referência'} · {item['estrategia']} · {item['carga']}",
                           "Execução": lado.capitalize(), metrica: item[lado][metrica]}
                          for item in pares for lado in ("anterior", "atual") if item[lado][metrica] is not None]
                if pontos:
                    st.bar_chart(pd.DataFrame(pontos), x="Grupo", y=metrica, color="Execução", stack=False)
                _tabela([{k: v for k, v in item.items() if k not in {"anterior", "atual"}} for item in pares])
            else:
                st.info("Nenhum grupo comparável entre as duas execuções.")
            if comparacao["incompatibilidades"]:
                with st.expander("Grupos incompatíveis"):
                    _tabela(comparacao["incompatibilidades"])
            st.download_button("Exportar comparação", json.dumps(comparacao, ensure_ascii=False, indent=2),
                               "comparacao.json", "application/json", on_click="ignore")
