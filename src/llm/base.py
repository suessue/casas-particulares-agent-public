"""Interfaz neutral de proveedor LLM.

Historial neutral de chat: lista de dicts con
  {"role": "user", "content": str}
  {"role": "assistant", "content": str, "tool_calls": [ToolCall...]}
  {"role": "tool", "tool_call_id": str, "name": str, "content": str}
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol


class LLMError(RuntimeError):
    """Falla de la API del proveedor (red, credenciales, modelo, cuota)."""


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict  # JSON Schema


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class ChatTurn:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: dict | None = None  # {'input_tokens': int, 'output_tokens': int} si el proveedor lo informa
    raw: Any = None  # contenido nativo del proveedor (p. ej. firmas de razonamiento de Gemini)


@dataclass
class WebSearchOutcome:
    """Resultado de una llamada con búsqueda web forzada."""

    search_performed: bool  # True solo si la respuesta contiene un evento real de búsqueda
    text: str
    source_urls: list[str] = field(default_factory=list)  # URLs devueltas por la búsqueda / citas
    source_titles: dict[str, str] = field(default_factory=dict)
    raw_event_types: list[str] = field(default_factory=list)


class LLMProvider(Protocol):
    name: str
    model: str

    def web_search(self, system: str, prompt: str, allowed_domains: list[str]) -> WebSearchOutcome: ...

    def complete_json(self, system: str, prompt: str) -> Any: ...

    def chat(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ChatTurn: ...


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def parse_json_loose(text: str) -> Any:
    """Extrae JSON de una respuesta (con o sin bloque ```json)."""
    m = _FENCE.search(text)
    candidate = m.group(1) if m else text
    candidate = candidate.strip()
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        for opener, closer in (("{", "}"), ("[", "]")):
            i, j = candidate.find(opener), candidate.rfind(closer)
            if i != -1 and j > i:
                try:
                    return json.loads(candidate[i : j + 1])
                except json.JSONDecodeError:
                    continue
    raise LLMError("La respuesta del modelo no contiene JSON válido.")
