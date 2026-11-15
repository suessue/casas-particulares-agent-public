"""Adaptador Anthropic — Messages API con herramienta de servidor web_search."""
from __future__ import annotations

from typing import Any

from .base import ChatTurn, LLMError, ToolCall, ToolSpec, WebSearchOutcome, _get, parse_json_loose

# Los modelos actuales razonan por defecto y max_tokens limita razonamiento + respuesta juntos.
MAX_TOKENS = 16000

# Los modelos actuales rechazan tool_choice forzado ("any"/"tool") con un 400. La búsqueda se pide
# por instrucción y research.py comprueba después que haya ocurrido de verdad (search_performed).
SEARCH_INSTRUCTION = (
    "\n\nUsá obligatoriamente la herramienta web_search antes de responder; no contestes de memoria. "
    "Si la búsqueda no devuelve el dato, decilo."
)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, model: str, web_search_tool: str = "web_search_20250305", client: Any | None = None):
        if not model:
            raise LLMError("Falta ANTHROPIC_MODEL.")
        self.model = model
        self.web_search_tool = web_search_tool
        if client is None:
            import anthropic

            client = anthropic.Anthropic(api_key=api_key, timeout=180)
        self.client = client

    # ------------------------------------------------------------ búsqueda
    def web_search(self, system: str, prompt: str, allowed_domains: list[str]) -> WebSearchOutcome:
        tool = {
            "type": self.web_search_tool, "name": "web_search", "allowed_domains": allowed_domains,
            "max_uses": 8, "user_location": {"type": "approximate", "country": "AR"},
        }
        messages: list[dict] = [{"role": "user", "content": prompt + SEARCH_INSTRUCTION}]
        blocks: list[Any] = []
        try:
            # Única herramienta disponible: web_search. Se continúa mientras el servidor pause el turno.
            for _ in range(4):
                resp = self.client.messages.create(model=self.model, max_tokens=MAX_TOKENS, system=system,
                                                   tools=[tool], messages=messages)
                blocks.extend(_get(resp, "content", []) or [])
                if _get(resp, "stop_reason") != "pause_turn":
                    break
                messages = messages + [{"role": "assistant", "content": _get(resp, "content")}]
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"Anthropic web_search falló: {e}") from e
        return self.parse_search_blocks(blocks)

    @staticmethod
    def parse_search_blocks(blocks: list[Any]) -> WebSearchOutcome:
        performed = False
        urls: list[str] = []
        titles: dict[str, str] = {}
        types: list[str] = []
        texts: list[str] = []
        for b in blocks:
            btype = _get(b, "type")
            types.append(btype)
            if btype == "server_tool_use" and _get(b, "name") == "web_search":
                performed = True
            elif btype == "web_search_tool_result":
                content = _get(b, "content")
                if isinstance(content, list):
                    for r in content:
                        if _get(r, "url"):
                            urls.append(_get(r, "url"))
                            titles[_get(r, "url")] = _get(r, "title") or ""
            elif btype == "text":
                texts.append(_get(b, "text", ""))
                for c in _get(b, "citations", []) or []:
                    if _get(c, "url"):
                        urls.append(_get(c, "url"))
        return WebSearchOutcome(
            search_performed=performed, text="".join(texts),
            source_urls=list(dict.fromkeys(urls)), source_titles=titles, raw_event_types=types,
        )

    # ------------------------------------------------------------ JSON
    def complete_json(self, system: str, prompt: str) -> Any:
        try:
            resp = self.client.messages.create(
                model=self.model, max_tokens=MAX_TOKENS, system=system,
                messages=[{"role": "user", "content": prompt}],
            )
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"Anthropic falló: {e}") from e
        text = "".join(_get(b, "text", "") for b in _get(resp, "content", []) if _get(b, "type") == "text")
        return parse_json_loose(text)

    # ------------------------------------------------------------ chat
    @staticmethod
    def _to_messages(messages: list[dict]) -> list[dict]:
        out: list[dict] = []
        # Turno en curso = lo que sigue al último mensaje de la persona. Solo ahí se reenvía el contenido
        # nativo (con sus bloques de razonamiento, sin tocar); los turnos anteriores van sin esos bloques.
        last_user = max((i for i, m in enumerate(messages) if m["role"] == "user"), default=-1)
        for i, m in enumerate(messages):
            if m["role"] == "user":
                out.append({"role": "user", "content": m["content"]})
            elif m["role"] == "assistant" and i > last_user and isinstance(m.get("raw"), list) and m["raw"]:
                out.append({"role": "assistant", "content": m["raw"]})
            elif m["role"] == "assistant":
                content: list[dict] = []
                if m.get("content"):
                    content.append({"type": "text", "text": m["content"]})
                for tc in m.get("tool_calls", []):
                    content.append({"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.arguments})
                if content:  # la API rechaza mensajes de asistente vacíos
                    out.append({"role": "assistant", "content": content})
            elif m["role"] == "tool":
                block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}
                # Los tool_result consecutivos van en un mismo mensaje de usuario.
                if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list) \
                        and out[-1]["content"] and out[-1]["content"][0].get("type") == "tool_result":
                    out[-1]["content"].append(block)
                else:
                    out.append({"role": "user", "content": [block]})
        return out

    def chat(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ChatTurn:
        try:
            resp = self.client.messages.create(
                model=self.model, max_tokens=MAX_TOKENS, system=system,
                messages=self._to_messages(messages),
                tools=[{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools],
            )
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"Anthropic falló: {e}") from e
        if _get(resp, "stop_reason") == "refusal":
            raise LLMError("El modelo rechazó la solicitud por sus políticas de uso.")
        text, calls = [], []
        blocks = list(_get(resp, "content", []) or [])
        for b in blocks:
            if _get(b, "type") == "text":
                text.append(_get(b, "text", ""))
            elif _get(b, "type") == "tool_use":
                calls.append(ToolCall(id=_get(b, "id"), name=_get(b, "name"), arguments=_get(b, "input") or {}))
        u = _get(resp, "usage")
        usage = {"input_tokens": _get(u, "input_tokens", 0) or 0, "output_tokens": _get(u, "output_tokens", 0) or 0} if u else None
        # raw solo cuando hay llamadas a herramientas: es lo que debe volver intacto en el mismo turno.
        return ChatTurn(text="".join(text), tool_calls=calls, usage=usage, raw=blocks if calls else None)
