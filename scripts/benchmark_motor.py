"""Benchmark local do FinGuia com cenários sintéticos e resultados incrementais."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
from collections import Counter
from dataclasses import asdict, replace
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from threading import Event, Thread
from time import perf_counter, sleep
from typing import Literal
from uuid import uuid4

import psutil
import httpx
from langchain_core.callbacks import BaseCallbackHandler
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field

from scripts.benchmark_relatorios import exportar
from scripts.medir_metricas import (
    CASOS, CASOS_AMPLIADOS, _EXPLICACOES, _PLANOS, _argumentos_equivalentes,
    avaliar,
)
import agent
import fluxo
from fluxo import Contexto, Resposta, Solicitacao, executar_fluxo
from memoria import limpar_memoria
from model_config import criar_modelo_ollama
from modelos_locais import ErroOllama, OllamaLocal, normalizar_tag
from reserva_ollama import reservar_inferencia

RAIZ = Path(__file__).resolve().parents[1]
ISOLAMENTO = replace(_PLANOS[0], nome="troca de perfil na mesma sessão",
                     pergunta="/agente Qual foi meu saldo no período completo?", cliente="CLI-0003",
                     ferramentas=(replace(_PLANOS[0].ferramentas[0], argumentos={},
                                          valores={"saldo": -5403.57}),))


class Configuracao(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    repeticoes: int = Field(default=1, ge=1, le=100)
    suite: Literal["rapida", "completa"] = "completa"
    ordem: Literal["fixa", "alternada"] = "fixa"
    temperatura: float = Field(default=0, ge=0, le=2)
    contexto: int = Field(default=4096, ge=512, le=131072)
    tokens: int = Field(default=500, ge=1, le=8192)
    timeout: float = Field(default=90, ge=1, le=600)
    integracoes: bool = False


def eh_timeout(erro):
    visitados = set()
    while erro and id(erro) not in visitados:
        visitados.add(id(erro))
        if isinstance(erro, (TimeoutError, httpx.TimeoutException, subprocess.TimeoutExpired)):
            return True
        erro = erro.__cause__ or erro.__context__
    return False


class Captura(BaseCallbackHandler):
    def __init__(self):
        self.chamadas = []
        self.erros = []
        self.total = 0
        self.timeout = False

    def on_chat_model_start(self, serialized, messages, **kwargs):
        self.total += 1

    def on_llm_end(self, response, **kwargs):
        for grupo in response.generations:
            for item in grupo:
                self.chamadas.append(item.message.model_dump())

    def on_llm_error(self, error, **kwargs):
        self.timeout |= eh_timeout(error)
        self.erros.append(f"{type(error).__name__}: {error}")


def api(ollama, caminho, corpo=None):
    return next(ollama._eventos(caminho, corpo, timeout=30))


def _gpu():
    try:
        gpu = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.used",
             "--format=csv,noheader,nounits"], text=True, timeout=5,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        gpu = None
    return gpu


class Amostragem:
    def __init__(self):
        self.fim = Event()
        self.thread = Thread(target=self.coletar, daemon=True)
        self.pico_ram_bytes = None
        self.pico_vram_mib = {}
        self.amostras_ram = self.amostras_vram = 0

    def coletar(self):
        while not self.fim.is_set():
            ram = psutil.virtual_memory()
            self.pico_ram_bytes = max(self.pico_ram_bytes or 0, ram.total - ram.available)
            self.amostras_ram += 1
            gpu = _gpu()
            if gpu:
                leituras = [(idx, linha.rsplit(",", 1)[-1].strip()) for idx, linha in enumerate(gpu.splitlines())]
                for idx, usado in leituras:
                    if usado.isdigit():
                        self.pico_vram_mib[idx] = max(self.pico_vram_mib.get(idx, 0), int(usado))
                self.amostras_vram += any(usado.isdigit() for _, usado in leituras)
            self.fim.wait(0.25)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.fim.set()
        self.thread.join()


def recursos(ollama):
    ram = psutil.virtual_memory()
    try:
        residentes = api(ollama, "/api/ps")["models"] if ollama else None
    except ErroOllama:
        residentes = None
    return {"ram_total_bytes": ram.total, "ram_disponivel_bytes": ram.available,
            "gpu_nome_driver_total_usado_mib": _gpu(), "residentes": residentes}


def descarregar(ollama, modelo):
    residentes = api(ollama, "/api/ps")["models"]
    if any(item["name"] != modelo for item in residentes):
        raise RuntimeError("Outro modelo está residente no Ollama.")
    if residentes:
        api(ollama, "/api/generate", {"model": modelo, "keep_alive": 0})
    for _ in range(30):
        if not api(ollama, "/api/ps")["models"]:
            return
        sleep(0.2)
    raise RuntimeError("O runner continuou residente.")


def modelo_instrumentado(tag, ollama, config, captura, **opcoes):
    return criar_modelo_ollama(
        tag, base_url=ollama.base_url, callbacks=[captura], reasoning=False,
        temperature=config.temperatura, num_ctx=config.contexto, num_predict=config.tokens,
        client_kwargs={"timeout": config.timeout, "trust_env": False, "follow_redirects": False},
        **opcoes,
    )


def medir(caso, estrategia, modelo, rodada, carga, thread, suporta, ollama, config, sonda_erro):
    captura = Captura()
    etapas = []
    def instrumentar(tag):
        return modelo_instrumentado(tag, ollama, config, captura)

    inicio = perf_counter()
    erro_tecnico = None
    try:
        with tracing_context(enabled=False):
            if estrategia == "sonda":
                tag = sonda_erro if carga == "erro" else modelo
                try:
                    mensagem = instrumentar(tag).invoke(caso.pergunta)
                except Exception as erro:
                    if carga != "erro" or getattr(erro, "status_code", None) != 404:
                        raise
                    resposta = Resposta(texto=str(erro), rota="educacao_llm", status="erro", chamadas_llm=captura.total)
                else:
                    resposta = Resposta(texto=mensagem.text or "(vazia)", rota="educacao_llm",
                                        status="sucesso" if mensagem.text.strip() == "Olá, mundo!" else "erro",
                                        chamadas_llm=captura.total)
            elif estrategia == "agente":
                telemetria = {}
                try:
                    texto = agent.executar_pergunta(caso.cliente, caso.pergunta.removeprefix("/agente "),
                                                   thread, modelo=modelo, telemetria=telemetria,
                                                   fabrica_modelo=instrumentar)
                    status = "sucesso"
                except (agent.ErroAgenteFinanceiro, agent.ErroSeguranca) as erro:
                    texto, status = str(erro), "erro"
                resposta = Resposta(texto=texto, rota="agente", status=status, chamadas_llm=captura.total,
                                    ferramentas=telemetria.get("ferramentas", ()),
                                    fontes=tuple(fluxo.extrair_fontes_ferramentas(telemetria.get("resultado") or {})))
            else:
                resposta = executar_fluxo(
                    Solicitacao(pergunta=caso.pergunta, cliente_id=caso.cliente,
                                modo="demonstracao" if caso.cliente else "visitante"),
                    Contexto(modelo=modelo, suporta_ferramentas=suporta, thread_id=thread,
                             fabrica_modelo=instrumentar), auditar=False, observar=etapas.append,
                )
    except Exception as erro:
        captura.timeout |= eh_timeout(erro)
        erro_tecnico = f"{type(erro).__name__}: {erro}"
        resposta = Resposta(texto=erro_tecnico, rota=caso.rota, status="erro", chamadas_llm=captura.total)
    resposta.duracao_ms = (perf_counter() - inicio) * 1000
    linha = asdict(avaliar(caso, resposta, rodada=rodada))
    falhas = list(linha["falhas"])
    if erro_tecnico:
        falhas.append(erro_tecnico)
    if any(not item.sucesso for item in resposta.ferramentas):
        falhas.append("ferramenta rejeitada ou sem resultado")
    if any(msg.get("invalid_tool_calls") for msg in captura.chamadas):
        falhas.append("chamada de ferramenta malformada")
    if caso.rota == "explicacao":
        linha["acertos_numericos"] = avaliar(
            caso, resposta.model_copy(update={"status": caso.status}), rodada=rodada,
        ).acertos_numericos
        falhas = [falha for falha in falhas if not falha.startswith("valor de ")]
        if linha["acertos_numericos"] != linha["total_numericos"]:
            falhas.append("indicadores estruturados incorretos")
    brutas = [chamada for msg in captura.chamadas for chamada in msg.get("tool_calls", [])]
    faltantes = list(brutas)
    argumentos = 0
    for esperada in caso.ferramentas:
        for observada in faltantes:
            if observada["name"] == esperada.nome and _argumentos_equivalentes(observada["args"], esperada.argumentos):
                faltantes.remove(observada)
                argumentos += 1
                break
    previstos = Counter(item.nome for item in caso.ferramentas)
    nomes = Counter(item["name"] for item in brutas)
    return dict(linha, falhas=falhas, modelo=modelo, estrategia=estrategia, carga=carga,
                esperado=asdict(caso), erros_llm=captura.erros, respostas_llm=captura.chamadas,
                timeout=captura.timeout,
                chamadas_llm=captura.total, etapas_fluxo=etapas,
                ferramentas_previstas=len(caso.ferramentas), nomes_corretos=sum((previstos & nomes).values()),
                argumentos_corretos=argumentos)


def descobrir(tags=(), ollama=None):
    """Devolve o inventário consultado, inclusive entradas inelegíveis."""
    try:
        ollama = ollama or OllamaLocal()
        instalados = {item.tag: item for item in ollama.instalados()}
        servidor = api(ollama, "/api/version")
    except ErroOllama as erro:
        return ollama, {"status": "indisponivel", "motivo": str(erro)}, [
            {"tag": tag, "estado": "ignorado", "motivo": "Ollama indisponível"} for tag in tags
        ]
    inventario = []
    for tag in tags or sorted(instalados):
        instalado = instalados.get(tag)
        ficha = dict(tag=tag, estado="ignorado", motivo="Tag local ausente")
        if instalado:
            ficha.update(asdict(instalado), capacidades=sorted(instalado.capacidades))
            try:
                meta = api(ollama, "/api/show", {"model": tag})
                if meta.get("remote_host") or meta.get("remote_model"):
                    ficha.update(estado="nao_suportado", motivo="Runner remoto")
                else:
                    caps = meta.get("capabilities")
                    capacidades = sorted({item for item in caps if isinstance(item, str)}) if isinstance(caps, list) else ficha["capacidades"]
                    detalhes = meta.get("details")
                    detalhes = detalhes if isinstance(detalhes, dict) else {}
                    quantizacao = detalhes.get("quantization_level") or ficha["quantizacao"]
                    ficha.update(
                        capacidades=capacidades, quantizacao=quantizacao,
                        metadados={chave: detalhes[chave] for chave in ("format", "family", "parameter_size") if chave in detalhes},
                        hashes_configuracao={
                            nome: hashlib.sha256(meta[nome].encode()).hexdigest()
                            for nome in ("template", "parameters", "system") if isinstance(meta.get(nome), str)
                        },
                    )
                    if "completion" in capacidades:
                        ficha.update(estado="elegivel", motivo=None)
                    else:
                        ficha.update(estado="nao_suportado", motivo="Geração de texto não anunciada")
            except ErroOllama as erro:
                ficha.update(motivo=f"Falha na inspeção: {erro}")
        inventario.append(ficha)
    if tags:
        for tag in sorted(set(instalados) - set(tags)):
            instalado = instalados[tag]
            inventario.append(dict(asdict(instalado), capacidades=sorted(instalado.capacidades),
                                   estado="nao_selecionado", motivo="Tag fora da seleção desta execução"))
    return ollama, dict(servidor, status="disponivel", instalados=list(instalados)), inventario


def suites(nome):
    sonda = replace(_EXPLICACOES[0], nome="geração em português",
                    pergunta="Responda exatamente com a saudação em português: Olá, mundo!",
                    rota="educacao_llm", esperado={}, fonte=None, cliente=None)
    planos = tuple(caso for caso in _PLANOS if caso.rota == "agente")
    hibrida = (CASOS[0], CASOS[9], CASOS[10], *_EXPLICACOES, *_PLANOS, ISOLAMENTO)
    deterministica = (*CASOS, *CASOS_AMPLIADOS)
    explicacao = _EXPLICACOES
    if nome == "rapida":
        deterministica = (CASOS[0], CASOS[9], CASOS[10])
        explicacao = _EXPLICACOES[:1]
        planos = planos[:1]
        hibrida = (CASOS[0], *_PLANOS[:2], ISOLAMENTO)
    else:
        planos = (*planos, ISOLAMENTO)
    return deterministica, {
        "sonda": (("fria", sonda), ("quente", sonda), ("erro", replace(sonda, nome="modelo inexistente", status="erro"))),
        "explicacao": tuple(("quente", caso) for caso in explicacao),
        "agente": tuple(("quente", caso) for caso in planos),
        "hibrida": tuple(("quente", caso) for caso in hibrida),
    }


def _ambiente(config, ollama, estado, inventario):
    opcoes = {"OLLAMA_TEMPERATURE": f"{config.temperatura:g}", "OLLAMA_NUM_CTX": str(config.contexto),
              "OLLAMA_NUM_PREDICT": str(config.tokens), "OLLAMA_BASE_URL": getattr(ollama, "base_url", None)}
    arquivos = {
        str(p.relative_to(RAIZ)): hashlib.sha256(p.read_bytes()).hexdigest()
        for pasta in ("src", "scripts", "dados") for p in (RAIZ / pasta).rglob("*")
        if p.is_file() and p.suffix in {".py", ".json", ".csv"} and p.name != "historico_atendimento.csv"
    }
    git = {}
    for chave, args in (("git", ["status", "--short", "--branch"]), ("head", ["rev-parse", "HEAD"])):
        try:
            git[chave] = subprocess.check_output(["git", *args], cwd=RAIZ, text=True).strip()
        except (OSError, subprocess.SubprocessError):
            git[chave] = None
    return dict(schema=2, inicio_utc=datetime.now(timezone.utc).isoformat(), config=opcoes,
                avaliacao=config.model_dump(), reasoning=False, timeout_s=config.timeout, arquivos=arquivos,
                plataforma=platform.platform(), cpu=platform.processor(), cpus=psutil.cpu_count(),
                python=sys.version, versoes={pkg: version(pkg) for pkg in ("langchain-ollama", "ollama", "langgraph", "psutil")},
                ollama=estado, modelos=inventario, recursos=recursos(ollama if estado["status"] == "disponivel" else None), **git)


def _sem_medicao(caso, estado, motivo):
    return dict(caso=caso.nome, rota_esperada=caso.rota, rota=None, duracao_ms=None,
                resultado=estado, motivo=motivo, falhas=[], categorias_falha=[], timeout=False,
                ferramentas_previstas=len(caso.ferramentas),
                total_numericos=len(caso.esperado) + sum(len(item.valores) for item in caso.ferramentas))


def _categorias(linha):
    if not linha["falhas"]:
        return []
    categorias = set()
    if linha["timeout"]:
        categorias.add("timeout")
    elif linha["erros_llm"] and linha["falhas"]:
        categorias.add("erro_llm")
    for falha in linha["falhas"]:
        if falha.startswith(("valor de ", "indicadores")):
            categorias.add("numerica")
        elif any(termo in falha for termo in ("ferramenta", "argumentos", "plano")):
            categorias.add("ferramenta")
        elif falha == "rota ou status":
            categorias.add("rota_status")
        elif falha in {"fonte", "chamadas ao LLM", "uso inesperado de LLM"}:
            categorias.add(falha)
        else:
            categorias.add("execucao")
    return sorted(categorias)


def _integrar(ollama, ficha, config, saida):
    tag = ficha["tag"]
    if ficha["estado"] != "elegivel":
        return {"modelo": tag, "resultado": ficha["estado"], "motivo": ficha["motivo"]}
    nome = hashlib.sha256(tag.encode()).hexdigest()[:12]
    xml = saida / f"pytest-{nome}.xml"
    log = saida / f"pytest-{nome}.txt"
    programa = (
        "import sys; sys.path.insert(0, 'src'); import agent, pytest; "
        "from unittest.mock import Mock; agent.registrar_interacao = Mock(); "
        "raise SystemExit(pytest.main(sys.argv[1:]))"
    )
    args = [sys.executable, "-B", "-c", programa, "-m", "integration", "--junitxml", str(xml.resolve()), "-q"]
    sem_tools = "tools" not in ficha["capacidades"]
    if sem_tools:
        args.extend(("-k", "teste_memoria_visitante or teste_agente_responde"))
    ambiente = dict(os.environ, OLLAMA_BASE_URL=ollama.base_url, OLLAMA_MODEL=tag,
                    OLLAMA_TEMPERATURE=f"{config.temperatura:g}", OLLAMA_NUM_CTX=str(config.contexto),
                    OLLAMA_NUM_PREDICT=str(config.tokens), LANGSMITH_TRACING="false",
                    LANGCHAIN_TRACING_V2="false", PYTHONIOENCODING="utf-8")
    info = dict(modelo=tag, log=log.name, junit=xml.name,
                testes_com_ferramentas="nao_suportado" if sem_tools else "incluidos")
    try:
        if api(ollama, "/api/ps")["models"]:
            return dict(info, resultado="ignorado", motivo="Há outro trabalho no Ollama")
        try:
            with log.open("wb") as arquivo:
                proc = subprocess.run(args, env=ambiente, cwd=RAIZ, stdout=arquivo, stderr=subprocess.STDOUT, timeout=300)
            return dict(info, resultado="falha" if proc.returncode else "aprovado", codigo=proc.returncode)
        finally:
            descarregar(ollama, tag)
    except (OSError, subprocess.SubprocessError, RuntimeError) as erro:
        return dict(info, resultado="falha", timeout=eh_timeout(erro), motivo=str(erro))


def executar_benchmark(
    saida: Path, config: Configuracao, tags=(), *, progresso=None, cancelar=None, ollama=None,
    somente_referencia=False,
) -> Path:
    with reservar_inferencia():
        return _executar(saida, config, tuple(dict.fromkeys(map(normalizar_tag, tags))),
                         progresso, cancelar or (lambda: False), ollama, somente_referencia)


def _executar(saida, config, tags, progresso, cancelado, ollama, somente_referencia):
    if somente_referencia:
        ollama, estado, inventario = None, {"status": "somente_referencia"}, []
    else:
        ollama, estado, inventario = descobrir(tags, ollama)
    try:
        saida.mkdir(parents=True)
    except FileExistsError:
        saida = saida / f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}"
        saida.mkdir()
    ambiente = _ambiente(config, ollama, estado, inventario)
    (saida / "ambiente.json").write_text(json.dumps(ambiente, ensure_ascii=False, indent=2), encoding="utf-8")
    deterministica, estrategias = suites(config.suite)
    selecionados = [ficha for ficha in inventario if ficha["estado"] != "nao_selecionado"]
    planejadas = config.repeticoes * (len(deterministica) + len(selecionados) * sum(map(len, estrategias.values())))
    linhas = []
    falhas_operacionais = []
    sonda_erro = "finguia-benchmark-inexistente:sem-download"
    if sonda_erro in estado.get("instalados", []):
        sonda_erro = f"finguia-benchmark-inexistente:{uuid4().hex}"

    with (saida / "tentativas.jsonl").open("x", encoding="utf-8") as arquivo:
        def registrar(caso, estrategia, ficha, rodada, carga, thread=None, impedimento=None):
            tag = ficha["tag"] if ficha else None
            suporta = ficha and "tools" in ficha.get("capacidades", [])
            if impedimento:
                linha = _sem_medicao(caso, *impedimento)
            elif ficha and ficha["estado"] != "elegivel":
                linha = _sem_medicao(caso, ficha["estado"], ficha["motivo"])
            elif caso.rota == "agente" and not suporta:
                linha = _sem_medicao(caso, "nao_suportado", "Tool Calling não anunciado")
            elif tag and caso.chamadas_minimas:
                with Amostragem() as amostragem:
                    linha = medir(caso, estrategia, tag, rodada, carga, thread, bool(suporta), ollama, config, sonda_erro)
                linha["picos"] = dict(pico_ram_bytes=amostragem.pico_ram_bytes, pico_vram_mib=amostragem.pico_vram_mib,
                                     amostras_ram=amostragem.amostras_ram, amostras_vram=amostragem.amostras_vram)
            else:
                linha = medir(caso, estrategia, tag, rodada, carga, thread, bool(suporta), None, config, sonda_erro)
            if "resultado" not in linha:
                linha.update(resultado="falha" if linha["falhas"] else "aprovado", categorias_falha=_categorias(linha),
                             recursos=recursos(ollama if tag and caso.chamadas_minimas else None))
            linha.update(modelo=tag, digest=ficha.get("digest") if ficha else None,
                         estrategia=estrategia, carga=carga, rodada=rodada, esperado=asdict(caso))
            linha["complexidade"] = ("encadeada" if caso.conversa else
                                    "composta" if len(caso.ferramentas) > 1 else "simples")
            linhas.append(linha)
            arquivo.write(json.dumps(linha, ensure_ascii=False, default=str) + "\n")
            arquivo.flush()
            if progresso:
                progresso(linha)

        rodadas = range(1, config.repeticoes + 1)
        for rodada in rodadas:
            if cancelado():
                break
            for caso in deterministica:
                if cancelado():
                    break
                registrar(caso, "deterministica", None, rodada, "sem_llm")

        agenda = [(ficha, rodada) for ficha in selecionados for rodada in rodadas]
        if config.ordem == "alternada":
            agenda = [(ficha, rodada) for rodada in rodadas
                      for ficha in (selecionados if rodada % 2 else reversed(selecionados))]
        for ficha, rodada in agenda:
            if cancelado():
                break
            impedimento = None
            tag = ficha["tag"]
            iniciado = False
            if ficha["estado"] == "elegivel":
                try:
                    if api(ollama, "/api/ps")["models"]:
                        raise RuntimeError("Ollama ocupado antes da rodada")
                    iniciado = True
                except RuntimeError as erro:
                    impedimento = ("ignorado", str(erro))
                    falhas_operacionais.append({"modelo": tag, "rodada": rodada, "motivo": str(erro)})
            try:
                for estrategia, casos in estrategias.items():
                    if cancelado():
                        break
                    thread = uuid4().hex
                    try:
                        for carga, caso in casos:
                            if cancelado():
                                break
                            registrar(caso, estrategia, ficha, rodada, carga,
                                      thread if caso.conversa else None, impedimento)
                    finally:
                        limpar_memoria(thread)
            finally:
                if iniciado:
                    try:
                        descarregar(ollama, tag)
                    except RuntimeError as erro:
                        falhas_operacionais.append({"modelo": tag, "rodada": rodada, "motivo": str(erro)})
    exportar(saida, linhas, inventario, falhas_operacionais)
    resultados = []
    if config.integracoes:
        for ficha in selecionados:
            if cancelado():
                break
            resultados.append(_integrar(ollama, ficha, config, saida))
        (saida / "integracoes.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8")
    status = {"estado": "cancelado" if cancelado() else "concluido",
              "tentativas_registradas": len(linhas), "tentativas_planejadas": planejadas,
              "integracoes_registradas": len(resultados)}
    (saida / "execucao.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    return saida


