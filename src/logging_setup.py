"""Registro de la aplicación (logs) en stderr, con los mismos límites de privacidad que las trazas.

Los logs sirven para diagnosticar fallas: qué falló, dónde y por qué. En Docker salen por
`docker compose logs`. Nunca llevan datos de la persona: los mensajes de error pasan por
`scrub` (sin datos personales ni números que parezcan importes) y los tracebacks se
imprimen sin valores de variables.

Nivel con la variable LOG_LEVEL (DEBUG, INFO, WARNING, ERROR; por defecto INFO).
"""
from __future__ import annotations

import logging
import os
import re
import traceback

from .privacy import ECONOMIC, redact

ROOT = "casas"
_MONEY = re.compile(r"\$\s?\d[\d.,]*")
_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"{ROOT}.{name}")


def configure_logging(level: str | None = None) -> None:
    """Idempotente: Streamlit vuelve a ejecutar app.py en cada interacción."""
    root = logging.getLogger(ROOT)
    wanted = getattr(logging, (level or os.getenv("LOG_LEVEL") or "INFO").strip().upper(), logging.INFO)
    root.setLevel(wanted if isinstance(wanted, int) else logging.INFO)
    if any(getattr(h, "_casas", False) for h in root.handlers):
        return
    handler = logging.StreamHandler()  # stderr
    handler.setFormatter(logging.Formatter(_FORMAT))
    handler._casas = True  # type: ignore[attr-defined]
    root.addHandler(handler)
    root.propagate = False  # Streamlit ya trae su propio handler: sin esto cada línea saldría dos veces


def scrub(value: object, limit: int = 300) -> str:
    """Texto de un error apto para un log: sin datos personales, sin importes, en una línea y acotado."""
    text, _ = redact(str(value))
    text = _MONEY.sub("<importe>", text)  # el importe entero ("$ 5.000,50"), no solo su comienzo
    text = ECONOMIC.sub("<número>", text)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "…"


def describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {scrub(exc)}"


def log_exception(logger: logging.Logger, message: str, exc: BaseException, level: int = logging.ERROR) -> None:
    """Registra el error con su recorrido (archivo, línea y código), pero no el contenido de las variables."""
    frames = "".join(traceback.format_tb(exc.__traceback__)).rstrip()
    logger.log(level, "%s — %s\n%s", message, describe(exc), frames)
