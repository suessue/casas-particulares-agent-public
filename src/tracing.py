"""Trazabilidad del agente: eventos con latencia, herramienta, estado y tokens.

Por privacidad, el rastro persistente NO guarda valores de argumentos ni resultados
(importes, horas, texto del usuario): solo nombres de herramientas, claves de
argumentos, estados, latencias y tokens. Los runners de evals pueden activar
include_values porque usan datos ficticios.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .logging_setup import get_logger

log = get_logger("tracing")


@dataclass
class Tracer:
    path: Path | None = None  # JSONL; None = solo en memoria
    include_values: bool = False
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    events: list[dict] = field(default_factory=list)
    _write_failed: bool = field(default=False, init=False, repr=False)

    def _emit(self, kind: str, **data: Any) -> dict:
        ev = {"ts": datetime.now().isoformat(timespec="milliseconds"), "session": self.session_id, "event": kind, **data}
        self.events.append(ev)
        if self.path is not None:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(ev, ensure_ascii=False, default=str) + "\n")
            except OSError as e:
                if not self._write_failed:  # una sola vez: si el disco falla, fallaría cada evento
                    self._write_failed = True
                    log.warning("No se pudo escribir el rastro en %s (%s); sigue solo en memoria.", self.path, type(e).__name__)
        return ev

    # -- LLM
    def llm_call(self, provider: str, model: str, latency_ms: float, usage: dict | None, tool_calls: list[str], error: str | None = None) -> None:
        self._emit("llm_call", provider=provider, model=model, latency_ms=round(latency_ms, 1),
                   usage=usage or {}, tool_calls=tool_calls, error=error)

    # -- herramientas
    def tool_call(self, name: str, arguments: dict, result: dict, latency_ms: float) -> None:
        status = result.get("status") if isinstance(result, dict) else None
        if isinstance(result, dict) and "error" in result:
            status = "error"
        data: dict[str, Any] = {"tool": name, "arg_keys": sorted(arguments.keys()) if isinstance(arguments, dict) else [],
                                "status": status or "ok", "latency_ms": round(latency_ms, 1)}
        if self.include_values:
            data["arguments"], data["result"] = arguments, result
        self._emit("tool_call", **data)

    def decision(self, kind: str, **data: Any) -> None:
        """Eventos de decisión: refusal, hitl_proposed, hitl_approved, research, etc."""
        self._emit(kind, **data)

    def error(self, where: str, exc: BaseException) -> None:
        """Falla atrapada: dónde ocurrió y de qué tipo. Sin el mensaje, que puede traer texto de la persona
        (el mensaje depurado va al log de la aplicación)."""
        self._emit("error", where=where, error_type=type(exc).__name__)

    # -- métricas
    def summary(self) -> dict:
        llm = [e for e in self.events if e["event"] == "llm_call"]
        tools = [e for e in self.events if e["event"] == "tool_call"]
        tin = sum(e["usage"].get("input_tokens", 0) for e in llm)
        tout = sum(e["usage"].get("output_tokens", 0) for e in llm)
        return {
            "llm_calls": len(llm),
            "tool_calls": len(tools),
            "tools_used": [e["tool"] for e in tools],
            # Fallas del turno que no pasaron por una herramienta ni por el proveedor (esas ya se cuentan arriba).
            "errors": sum(1 for e in tools if e["status"] in ("error", "invalid_data")) + sum(1 for e in llm if e.get("error"))
            + sum(1 for e in self.events if e["event"] == "error" and e.get("where") == "turn"),
            "latency_ms_total": round(sum(e["latency_ms"] for e in llm + tools), 1),
            "input_tokens": tin,
            "output_tokens": tout,
        }


def describe_event(ev: dict) -> str:
    """Resumen de una línea de un evento, para mostrarlo en la interfaz."""
    kind = ev.get("event")
    if kind == "llm_call":
        u = ev.get("usage") or {}
        tokens = f" · {u.get('input_tokens', 0)}/{u.get('output_tokens', 0)} tokens" if u else ""
        err = f" · ERROR {ev['error']}" if ev.get("error") else ""
        return f"{ev.get('provider')}:{ev.get('model')} · {ev.get('latency_ms')} ms{tokens}{err}"
    if kind == "tool_call":
        return f"{ev.get('tool')} · {ev.get('status')} · {ev.get('latency_ms')} ms"
    if kind == "error":
        return f"{ev.get('where')} · {ev.get('error_type')}"
    rest = {k: v for k, v in ev.items() if k not in ("ts", "session", "event")}
    return " · ".join(f"{k}={v}" for k, v in rest.items())


class Stopwatch:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.ms = (time.perf_counter() - self.t0) * 1000
        return False
