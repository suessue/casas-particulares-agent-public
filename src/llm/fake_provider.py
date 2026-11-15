"""Proveedor determinístico para tests (sin red)."""
from __future__ import annotations

from typing import Any, Callable

from .base import ChatTurn, LLMError, ToolSpec, WebSearchOutcome


class FakeProvider:
    name = "fake"
    model = "fake-model"

    def __init__(
        self,
        search: WebSearchOutcome | Callable[[str], WebSearchOutcome] | Exception | None = None,
        extraction: Any | Callable[[str], Any] | None = None,
        chat_script: list[ChatTurn] | Callable[[list[dict]], ChatTurn] | None = None,
    ):
        self._search = search
        self._extraction = extraction
        self._chat = chat_script
        self.search_prompts: list[str] = []
        self.chat_calls: list[list[dict]] = []

    def web_search(self, system: str, prompt: str, allowed_domains: list[str]) -> WebSearchOutcome:
        self.search_prompts.append(prompt)
        s = self._search
        if isinstance(s, Exception):
            raise s
        if callable(s):
            return s(prompt)
        if s is None:
            raise LLMError("sin búsqueda configurada")
        return s

    def complete_json(self, system: str, prompt: str) -> Any:
        e = self._extraction
        return e(prompt) if callable(e) else e

    def chat(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ChatTurn:
        self.chat_calls.append(list(messages))
        if callable(self._chat):
            return self._chat(messages)
        if not self._chat:
            return ChatTurn(text="(sin guion)")
        return self._chat.pop(0)
