"""Reserva cooperativa entre os processos do CLI e do laboratório."""
from contextlib import contextmanager
import os
from pathlib import Path
from tempfile import gettempdir
from threading import Lock

_TRAVA = Lock()
ARQUIVO = Path(gettempdir()) / "finguia-ollama-experimentos.lock"

if os.name == "nt":
    import msvcrt

    def _bloquear(arquivo):
        msvcrt.locking(arquivo.fileno(), msvcrt.LK_NBLCK, 1)
else:
    import fcntl

    def _bloquear(arquivo):
        fcntl.flock(arquivo.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


class OllamaOcupado(RuntimeError):
    pass


@contextmanager
def reservar_inferencia():
    if not _TRAVA.acquire(blocking=False):
        raise OllamaOcupado("Já existe um experimento local em andamento.")
    try:
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        with ARQUIVO.open("a+b") as arquivo:
            arquivo.seek(0)
            try:
                _bloquear(arquivo)
            except OSError as erro:
                raise OllamaOcupado("Outro processo reservou a execução de experimentos locais.") from erro
            yield
    finally:
        # Fechar o descritor libera a reserva do sistema operacional.
        _TRAVA.release()
