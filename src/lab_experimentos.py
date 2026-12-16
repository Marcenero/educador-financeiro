"""Experimentos sintéticos e coordenação de tarefas, sem dependência do Streamlit."""
from collections import Counter, deque
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from threading import Event, Lock, Thread
from uuid import uuid4

from langsmith import tracing_context

from data_loader import carregar_transacoes_dataframe, listar_clientes_para_interface
from fluxo import Contexto, Solicitacao, executar_fluxo
from modelos_locais import ErroOllama, OllamaLocal, qualificar_modelo
from reserva_ollama import OllamaOcupado, reservar_inferencia
from roteamento import identificar_consulta
from scripts.benchmark_motor import Captura, Configuracao, executar_benchmark, modelo_instrumentado, suites

RAIZ_BENCHMARKS = Path(__file__).resolve().parents[1] / "artifacts" / "benchmark-ollama"
ESTRATEGIAS = ("Determinística", "Explicação direta", "Agente", "Fluxo híbrido")


def _pergunta_explicativa(texto):
    try:
        consulta = identificar_consulta(texto)
    except ValueError:
        consulta = None
    if consulta and consulta.operacao in {"saldo", "resumo", "receitas", "despesas"}:
        recorte = f" de {consulta.inicio} a {consulta.fim}" if consulta.inicio and consulta.fim else ""
        return f"/explicar {consulta.operacao}{recorte}"
    return "/explicar " + texto.removeprefix("/explicar ").lstrip("/")


def consultar_cliente(cliente_id):
    transacoes = carregar_transacoes_dataframe(cliente_id)
    with tracing_context(enabled=False):
        indicadores = {
            nome: executar_fluxo(Solicitacao(modo="demonstracao", cliente_id=cliente_id, pergunta=comando),
                                  auditar=False).model_dump(mode="json")
            for nome, comando in (("Resumo", "/resumo"), ("Categorias", "/categorias"),
                                  ("Metas", "/metas"), ("Dívidas", "/dividas"), ("Essenciais", "/essenciais"))
        }
    return transacoes, indicadores


def comparar_estrategias(cliente_id, pergunta, tag, config, estrategias, *, permitir_agente=False):
    if cliente_id not in {item["cliente_id"] for item in listar_clientes_para_interface()}:
        raise ValueError("Selecione um perfil sintético da demonstração.")
    resultados = []
    usar_ollama = bool(tag and any(nome != "Determinística" for nome in estrategias))
    with (reservar_inferencia() if usar_ollama else nullcontext()), tracing_context(enabled=False):
        ollama = instalado = None
        erro_modelo = None
        if usar_ollama:
            try:
                ollama = OllamaLocal()
                instalado = qualificar_modelo(ollama, tag, ollama.instalados())
            except ErroOllama as erro:
                erro_modelo = str(erro)
        for nome in estrategias:
            if nome not in ESTRATEGIAS:
                raise ValueError("Estratégia desconhecida.")
            modelo = instalado if nome != "Determinística" else None
            ferramentas = bool(modelo and permitir_agente and "tools" in modelo.capacidades)
            captura = Captura()
            etapas = []
            texto = pergunta.strip()
            if nome == "Determinística":
                texto = texto.removeprefix("/explicar ")
            elif nome == "Explicação direta":
                texto = _pergunta_explicativa(texto)
            elif nome == "Agente":
                texto = "/agente " + texto.removeprefix("/agente ")
            contexto = Contexto(
                modelo=modelo.tag if modelo else None, suporta_ferramentas=ferramentas,
                fabrica_modelo=lambda tag_local: modelo_instrumentado(tag_local, ollama, config, captura, keep_alive=0),
            )
            info = {"estrategia": nome, "modelo": contexto.modelo, "digest": modelo.digest if modelo else None,
                    "cliente_sintetico": cliente_id, "pergunta": texto, "etapas": etapas,
                    "configuracao": config.model_dump(), "avisos": []}
            if nome != "Determinística" and erro_modelo:
                info["avisos"].append(erro_modelo)
            if nome == "Agente" and not ferramentas:
                info["avisos"].append("O planejamento requer consentimento e um modelo que anuncie ferramentas.")
            try:
                resposta = executar_fluxo(Solicitacao(modo="demonstracao", cliente_id=cliente_id, pergunta=texto),
                                          contexto, auditar=False, observar=etapas.append)
                info["resposta"] = resposta.model_dump(mode="json")
            except (RuntimeError, OSError, ValueError) as erro:
                info["erro"] = str(erro)
            metadados = [item.get("response_metadata", {}) for item in captura.chamadas]
            tokens = sum(item.get("eval_count") or 0 for item in metadados)
            duracao = sum(item.get("eval_duration") or 0 for item in metadados)
            info.update(chamadas_observadas=captura.total, timeout=captura.timeout,
                        erros_llm=captura.erros, tokens_gerados=tokens,
                        tokens_s=tokens * 1e9 / duracao if duracao else None)
            resultados.append(info)
    return resultados


@dataclass
class Tarefa:
    saida: Path
    planejadas: int
    cancelar: Event = field(default_factory=Event)
    trava: Lock = field(default_factory=Lock)
    contagens: Counter = field(default_factory=Counter)
    recentes: deque = field(default_factory=lambda: deque(maxlen=25))
    estado: str = "em execução"
    erro: str = ""

    def registrar(self, linha):
        with self.trava:
            self.contagens[linha["resultado"]] += 1
            self.contagens["timeouts"] += int(linha.get("timeout", False))
            self.recentes.append(linha)

    def retrato(self):
        with self.trava:
            return self.estado, self.erro, dict(self.contagens), list(self.recentes)


class GerenciadorBenchmarks:
    def __init__(self):
        self._trava = Lock()
        self.atual = None

    def iniciar(self, config: Configuracao, tags, raiz=RAIZ_BENCHMARKS, *, somente_referencia=False):
        tags = tuple(tags)
        if not tags and not somente_referencia:
            raise ValueError("Selecione um modelo ou somente a referência determinística.")
        with self._trava:
            if self.atual and self.atual.retrato()[0] == "em execução":
                raise OllamaOcupado("Já existe um benchmark do Lab em execução.")
            momento = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            basicos, conjuntos = suites(config.suite)
            total = config.repeticoes * (len(basicos) + len(tags) * sum(map(len, conjuntos.values())))
            tarefa = Tarefa(raiz / f"lab-{momento}-{uuid4().hex[:8]}", total)
            self.atual = tarefa
            Thread(target=self._executar, args=(tarefa, config, tags, somente_referencia), daemon=True).start()
            return tarefa

    @staticmethod
    def _executar(tarefa, config, tags, somente_referencia):
        try:
            executar_benchmark(tarefa.saida, config, tags, progresso=tarefa.registrar,
                               cancelar=tarefa.cancelar.is_set, somente_referencia=somente_referencia)
        except Exception as erro:
            with tarefa.trava:
                tarefa.estado = "erro"
                tarefa.erro = str(erro)
        else:
            with tarefa.trava:
                tarefa.estado = "cancelado" if tarefa.cancelar.is_set() else "concluído"


BENCHMARKS = GerenciadorBenchmarks()
