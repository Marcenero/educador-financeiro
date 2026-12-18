from __future__ import annotations

import csv
import json
import os
import platform
import re
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import psutil

from model_config import endereco_ollama_local

GB = 10**9


@dataclass(frozen=True)
class ModeloCatalogo:
    tag: str
    tamanho_gb: float
    ram_gb: float
    vram_gb: float
    contexto_k: int
    capacidades: tuple[str, ...]
    nota_ferramentas: str

    @property
    def fonte(self) -> str:
        return f"https://ollama.com/library/{self.tag}"


_TEXTO = ("completion", "tools")
_VISAO = (*_TEXTO, "vision")
_MULTIMODAL = (*_VISAO, "thinking")
CATALOGO = (
    ModeloCatalogo("llama3.2:1b", 1.3, 3, 3, 128, _TEXTO, "Teste primeiro chamadas simples."),
    ModeloCatalogo("llama3.2:3b", 2.0, 4, 4, 128, _TEXTO, "Teste primeiro chamadas simples."),
    ModeloCatalogo("llama3.1:8b", 4.9, 8, 7, 128, _TEXTO, "Valide argumentos e conversas com múltiplas chamadas."),
    ModeloCatalogo("granite4:3b", 2.1, 4, 4, 128, _TEXTO, "A variante densa anuncia suporte a ferramentas."),
    ModeloCatalogo("phi4-mini:3.8b", 2.5, 5, 4, 128, _TEXTO, "Ollama 0.5.13 ou mais recente."),
    ModeloCatalogo("qwen3:4b-instruct", 2.5, 5, 4, 256, _TEXTO, "Variante Instruct com template de ferramentas. Confira as capacidades do runner."),
    ModeloCatalogo("qwen3.5:4b", 4.0, 7, 6, 256, _MULTIMODAL, "Tamanho máximo aproximado entre runners padrão."),
    ModeloCatalogo("qwen3.5:9b", 7.6, 11, 10, 256, _MULTIMODAL, "Valide múltiplas chamadas e a configuração de thinking."),
    ModeloCatalogo("ministral-3:3b", 3.0, 6, 5, 256, _VISAO, "Ollama 0.13.1 ou mais recente."),
    ModeloCatalogo("ministral-3:8b", 6.0, 9, 8, 256, _VISAO, "Ollama 0.13.1 ou mais recente."),
    ModeloCatalogo("ministral-3:14b", 9.1, 13, 12, 256, _VISAO, "Ollama 0.13.1 ou mais recente."),
    ModeloCatalogo("mistral:7b", 4.4, 8, 7, 32, _TEXTO, "A documentação da versão 0.3 descreve chamadas no modo raw. Verifique /api/show."),
    ModeloCatalogo("gemma4:e4b", 9.5, 13, 12, 128, (*_MULTIMODAL, "audio"), "Peso varia entre runners. Verifique as capacidades efetivas."),
    ModeloCatalogo("gemma4:12b", 8.0, 12, 11, 256, _MULTIMODAL, "Verifique as capacidades do runner instalado."),
    ModeloCatalogo("gpt-oss:20b", 14.0, 20, 18, 128, (*_TEXTO, "thinking"), "Modelo Harmony. Confirme a configuração de esforço de raciocínio."),
)


@dataclass(frozen=True)
class GPU:
    nome: str
    vram_total: int | None = None
    vram_livre: int | None = None


@dataclass(frozen=True)
class Recursos:
    cpu: str
    cpus_logicas: int
    ram_disponivel: int
    disco_livre: int | None
    gpus: tuple[GPU, ...] = ()


def _executar_sonda(argumentos: list[str]) -> str:
    processo = subprocess.run(
        argumentos, capture_output=True, text=True, errors="replace", check=True,
        timeout=4, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return processo.stdout


def _detectar_gpus() -> tuple[GPU, ...]:
    dispositivos: dict[str, GPU] = {}
    nvidia = shutil.which("nvidia-smi")
    if nvidia:
        try:
            consulta = _executar_sonda([nvidia, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"])
            for linha in csv.reader(consulta.splitlines(), skipinitialspace=True):
                if len(linha) == 3:
                    nome, total, livre = (item.strip() for item in linha)
                    dispositivos[nome] = GPU(nome, int(total) * 2**20 if total.isdigit() else None,
                                             int(livre) * 2**20 if livre.isdigit() else None)
        except (OSError, subprocess.SubprocessError):
            pass
    if platform.system() == "Windows":
        powershell = shutil.which("powershell")
        if powershell:
            try:
                script = "Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name"
                nomes = _executar_sonda([powershell, "-NoProfile", "-NonInteractive", "-Command", script]).splitlines()
                for nome in nomes:
                    nome = nome.strip()
                    if nome:
                        dispositivos.setdefault(nome, GPU(nome))
            except (OSError, subprocess.SubprocessError):
                pass
    elif (lspci := shutil.which("lspci")):
        try:
            for linha in _executar_sonda([lspci]).splitlines():
                if re.search(r"VGA compatible|3D controller|Display controller", linha):
                    nome = linha.partition(": ")[2]
                    if nome:
                        dispositivos.setdefault(nome, GPU(nome))
        except (OSError, subprocess.SubprocessError):
            pass
    return tuple(dispositivos.values())


def detectar_recursos() -> Recursos:
    diretorio = Path(os.getenv("OLLAMA_MODELS") or (Path.home() / ".ollama" / "models")).expanduser()
    while not diretorio.exists() and diretorio != diretorio.parent:
        diretorio = diretorio.parent
    try:
        espaco = shutil.disk_usage(diretorio).free
    except OSError:
        espaco = None
    return Recursos(
        cpu=platform.processor() or platform.machine(),
        cpus_logicas=os.cpu_count() or 1,
        ram_disponivel=psutil.virtual_memory().available,
        disco_livre=espaco,
        gpus=_detectar_gpus(),
    )


def recomendar(recursos: Recursos, instalados: set[str] | None = None) -> list[ModeloCatalogo]:
    instalados = instalados or set()
    ram = recursos.ram_disponivel / GB
    vram = max((gpu.vram_livre or 0 for gpu in recursos.gpus), default=0) / GB
    recomendados = []
    for modelo in CATALOGO:
        instalado = modelo.tag in instalados
        if not instalado and (recursos.disco_livre is None or recursos.disco_livre / GB < modelo.tamanho_gb + 2):
            continue
        if ram >= modelo.ram_gb or (ram >= 3 and vram >= modelo.vram_gb):
            recomendados.append(modelo)
    # Favorece instalações existentes e, entre elas, menor custo de carregamento.
    return sorted(recomendados, key=lambda modelo: (modelo.tag not in instalados, modelo.tamanho_gb, modelo.tag))


@dataclass(frozen=True)
class ModeloInstalado:
    tag: str
    bytes: int
    digest: str = ""
    quantizacao: str = ""
    capacidades: frozenset[str] = frozenset()


@dataclass(frozen=True)
class EvidenciaModelo:
    digest: str
    hibrido_aprovados: int
    agente_aprovados: int
    argumentos_corretos: int
    hibrido_tentativas: int = 36
    agente_tentativas: int = 15
    argumentos_previstos: int = 21


# Recorte do comparativo de 2026-12-16, documentado em docs/07-benchmark-ollama.md.
EVIDENCIAS = {
    "llama3.2:3b": EvidenciaModelo("a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72", 27, 9, 15),
    "qwen3:4b-instruct": EvidenciaModelo("0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0", 24, 9, 12),
    "phi4-mini:3.8b": EvidenciaModelo("78fad5d182a7c33065e153a5f8ba210754207ba9d91973f57dffa7f487363753", 15, 0, 0),
}


def evidencia_modelo(modelo: ModeloInstalado) -> EvidenciaModelo | None:
    evidencia = EVIDENCIAS.get(modelo.tag)
    return evidencia if evidencia and evidencia.digest == modelo.digest else None


def permite_agente_experimental(modelo: ModeloInstalado) -> bool:
    evidencia = evidencia_modelo(modelo)
    return bool(
        evidencia and {"completion", "tools"} <= modelo.capacidades
        and 3 * evidencia.argumentos_corretos >= 2 * evidencia.argumentos_previstos
    )


@dataclass(frozen=True)
class SugestaoModelo:
    tag: str
    instalado: bool
    capacidades: frozenset[str]
    evidencia: EvidenciaModelo | None
    agente_experimental: bool


def recomendar_modelos(recursos: Recursos, instalados: list[ModeloInstalado]) -> list[SugestaoModelo]:
    por_tag = {modelo.tag: modelo for modelo in instalados}
    sugestoes = []
    for ficha in recomendar(recursos, set(por_tag)):
        modelo = por_tag.get(ficha.tag)
        if modelo and modelo.capacidades and "completion" not in modelo.capacidades:
            continue
        sugestoes.append(SugestaoModelo(
            ficha.tag, modelo is not None, modelo.capacidades if modelo else frozenset(ficha.capacidades),
            evidencia_modelo(modelo) if modelo else None,
            permite_agente_experimental(modelo) if modelo else False,
        ))
    return sorted(sugestoes, key=lambda item: (
        not item.instalado, item.evidencia is None,
        -item.evidencia.hibrido_aprovados if item.evidencia else 0,
    ))


@dataclass(frozen=True)
class Progresso:
    status: str
    total: int = 0
    concluido: int = 0


class ErroOllama(RuntimeError):
    """Falha de comunicação ou operação no Ollama."""


class _SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def normalizar_tag(tag: str) -> str:
    tag = tag.strip()
    if not re.fullmatch(r"(?:[\w.-]+/)*[\w.-]+(?::[\w.-]+)?", tag, re.ASCII) or len(tag) > 180:
        raise ErroOllama("Informe uma tag Ollama válida.")
    if ":" not in tag.rsplit("/", 1)[-1]:
        tag += ":latest"
    if re.search(r"(?::cloud|-cloud)(?:$|:)", tag, re.IGNORECASE):
        raise ErroOllama("Selecione uma variante de execução local.")
    return tag


def _remoto(dados: dict) -> bool:
    return bool(dados.get("remote_host") or dados.get("remote_model"))


def _capacidades(dados: dict) -> frozenset[str]:
    valores = dados.get("capabilities")
    return frozenset(valor for valor in valores if isinstance(valor, str)) if isinstance(valores, list) else frozenset()


def qualificar_modelo(ollama: OllamaLocal, tag: str, instalados: list[ModeloInstalado]) -> ModeloInstalado:
    tag = normalizar_tag(tag)
    modelo = next((item for item in instalados if item.tag == tag), None)
    if modelo is None:
        raise ErroOllama("Selecione um modelo local instalado.")
    capacidades = ollama.capacidades(tag)
    if capacidades and "completion" not in capacidades:
        raise ErroOllama("O modelo instalado não oferece geração de texto.")
    return replace(modelo, capacidades=capacidades)


class OllamaLocal:
    def __init__(self, base_url: str | None = None) -> None:
        try:
            self.base_url = endereco_ollama_local(base_url)
        except ValueError as erro:
            raise ErroOllama(str(erro)) from erro
        self._opener = build_opener(ProxyHandler({}), _SemRedirecionamento())

    def _eventos(self, caminho: str, corpo: dict | None = None, timeout: int = 3) -> Iterator[dict]:
        requisicao = Request(
            f"{self.base_url}{caminho}",
            data=json.dumps(corpo).encode() if corpo is not None else None,
            headers={"Content-Type": "application/json"},
        )
        try:
            with self._opener.open(requisicao, timeout=timeout) as resposta:
                if caminho == "/api/pull":
                    eventos = (json.loads(linha) for linha in resposta if linha.strip())
                else:
                    eventos = iter((json.load(resposta),))
                for evento in eventos:
                    if not isinstance(evento, dict):
                        raise ErroOllama("O Ollama devolveu uma resposta inesperada.")
                    if evento.get("error"):
                        raise ErroOllama(str(evento["error"]))
                    yield evento
        except HTTPError as erro:
            with erro:
                try:
                    detalhe = json.load(erro).get("error")
                except (ValueError, AttributeError):
                    detalhe = None
            raise ErroOllama(f"Ollama HTTP {erro.code}" + (f" — {detalhe}" if detalhe else "")) from erro
        except (OSError, URLError, ValueError) as erro:
            raise ErroOllama("Não foi possível comunicar com o Ollama local.") from erro

    def instalados(self, *, incluir_embeddings=False) -> list[ModeloInstalado]:
        resposta = next(self._eventos("/api/tags"))
        modelos = []
        for item in resposta.get("models", []):
            if not isinstance(item, dict) or _remoto(item):
                continue
            try:
                tag = normalizar_tag(item.get("name") or item.get("model") or "")
            except ErroOllama:
                continue
            if not incluir_embeddings and tag.startswith("embeddinggemma:"):
                continue
            tamanho = item.get("size")
            detalhes = item.get("details")
            quantizacao = detalhes.get("quantization_level") if isinstance(detalhes, dict) else None
            digest = item.get("digest")
            modelos.append(ModeloInstalado(
                tag, tamanho if isinstance(tamanho, int) else 0,
                digest.removeprefix("sha256:") if isinstance(digest, str) else "",
                quantizacao if isinstance(quantizacao, str) else "",
                _capacidades(item),
            ))
        return sorted(modelos, key=lambda item: item.tag)

    def capacidades(self, tag: str) -> frozenset[str]:
        resposta = next(self._eventos("/api/show", {"model": normalizar_tag(tag)}))
        if _remoto(resposta):
            raise ErroOllama("Selecione uma variante de execução local.")
        return _capacidades(resposta)

    def embeddings(self, tag: str, textos: list[str]) -> list[list[float]]:
        if not 1 <= len(textos) <= 32 or any(len(t) > 2500 for t in textos):
            raise ErroOllama("Lote de embeddings fora dos limites.")
        resposta = next(self._eventos("/api/embed", {
            "model": normalizar_tag(tag), "input": textos, "truncate": False,
        }, timeout=30))
        vetores = resposta.get("embeddings")
        if not isinstance(vetores, list) or len(vetores) != len(textos):
            raise ErroOllama("Quantidade de vetores inválida.")
        return vetores

    def baixar(self, tag: str, *, confirmado: bool = False) -> Iterator[Progresso]:
        if not confirmado:
            raise ErroOllama("O download requer confirmação.")
        tag = normalizar_tag(tag)
        for evento in self._eventos("/api/pull", {"model": tag, "stream": True}, timeout=120):
            status = str(evento.get("status") or "")
            total, concluido = evento.get("total"), evento.get("completed")
            yield Progresso(status, total if isinstance(total, int) else 0, concluido if isinstance(concluido, int) else 0)
            if status == "success":
                return
        raise ErroOllama("O download terminou sem confirmação de sucesso.")
