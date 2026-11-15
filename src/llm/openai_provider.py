"""Adaptador OpenAI — Responses API con herramienta integrada web_search."""
from __future__ import annotations

import json
from typing import Any

from .base import ChatTurn, LLMError, ToolCall, ToolSpec, WebSearchOutcome, _get, parse_json_loose



class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str, model: str, client: Any | None = None):
        if not model:
            raise LLMError("Falta OPENAI_MODEL.")
        self.model = model
        if client is None:
            from openai import OpenAI

            client = OpenAI(api_key=api_key, timeout=180)
        self.client = client

    # ------------------------------------------------------------ búsqueda
    def web_search(self, system: str, prompt: str, allowed_domains: list[str]) -> WebSearchOutcome:
        try:
            resp = self.client.responses.create(
                model=self.model,
                instructions=system,
                input=prompt,
                tools=[{
                    "type": "web_search",
                    "filters": {"allowed_domains": allowed_domains},
                    "user_location": {"type": "approximate", "country": "AR"},
                }],
                tool_choice="required",
                include=["web_search_call.action.sources"],
            )
        except Exception as e:  # noqa: BLE001 — cualquier error de API se informa explícitamente
            raise LLMError(f"OpenAI web_search falló: {e}") from e
        return self.parse_search_response(resp)

    @staticmethod
    def parse_search_response(resp: Any) -> WebSearchOutcome:
        performed = False
        urls: list[str] = []
        titles: dict[str, str] = {}
        types: list[str] = []
        texts: list[str] = []
        for item in _get(resp, "output", []) or []:
            itype = _get(item, "type")
            types.append(itype)
            if itype == "web_search_call":
                performed = True
                action = _get(item, "action")
                for src in (_get(action, "sources") or []) if action else []:
                    u = _get(src, "url")
                    if u:
                        urls.append(u)
                if action and _get(action, "url"):
                    urls.append(_get(action, "url"))
            elif itype == "message":
                for part in _get(item, "content", []) or []:
                    if _get(part, "type") == "output_text":
                        texts.append(_get(part, "text", ""))
                        for ann in _get(part, "annotations", []) or []:
                            if _get(ann, "type") == "url_citation" and _get(ann, "url"):
                                urls.append(_get(ann, "url"))
                                if _get(ann, "title"):
                                    titles[_get(ann, "url")] = _get(ann, "title")
        return WebSearchOutcome(
            search_performed=performed,
            text="\n".join(texts),
            source_urls=list(dict.fromkeys(urls)),
            source_titles=titles,
            raw_event_types=types,
        )

    # ------------------------------------------------------------ JSON
    def complete_json(self, system: str, prompt: str) -> Any:
        try:
            resp = self.client.responses.create(model=self.model, instructions=system, input=prompt)
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"OpenAI falló: {e}") from e
        return parse_json_loose(_get(resp, "output_text", "") or "")

    # ------------------------------------------------------------ chat
    @staticmethod
    def _to_input(messages: list[dict]) -> list[dict]:
        items: list[dict] = []
        for m in messages:
            if m["role"] == "user":
                items.append({"role": "user", "content": m["content"]})
            elif m["role"] == "assistant":
                if m.get("content"):
                    items.append({"role": "assistant", "content": m["content"]})
                for tc in m.get("tool_calls", []):
                    items.append({
                        "type": "function_call", "call_id": tc.id, "name": tc.name,
                        "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                    })
            elif m["role"] == "tool":
                items.append({"type": "function_call_output", "call_id": m["tool_call_id"], "output": m["content"]})
        return items

    def chat(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ChatTurn:
        try:
            resp = self.client.responses.create(
                model=self.model,
                instructions=system,
                input=self._to_input(messages),
                tools=[{"type": "function", "name": t.name, "description": t.description,
                        "parameters": t.parameters, "strict": False} for t in tools],
            )
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"OpenAI falló: {e}") from e
        calls: list[ToolCall] = []
        for item in _get(resp, "output", []) or []:
            if _get(item, "type") == "function_call":
                try:
                    args = json.loads(_get(item, "arguments") or "{}")
                except json.JSONDecodeError:
                    args = {"_invalid_json": _get(item, "arguments")}
                calls.append(ToolCall(id=_get(item, "call_id"), name=_get(item, "name"), arguments=args))
        u = _get(resp, "usage")
        usage = {"input_tokens": _get(u, "input_tokens", 0) or 0, "output_tokens": _get(u, "output_tokens", 0) or 0} if u else None
        return ChatTurn(text=_get(resp, "output_text", "") or "", tool_calls=calls, usage=usage)
