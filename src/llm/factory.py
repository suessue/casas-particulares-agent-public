"""Selección del proveedor por variables de entorno.

LLM_PROVIDER=openai|anthropic|gemini|demo   (demo: sin clave ni red, normativa ficticia; ver demo_provider.py)
OPENAI_API_KEY, OPENAI_MODEL
ANTHROPIC_API_KEY, ANTHROPIC_MODEL, ANTHROPIC_WEB_SEARCH_TOOL (opcional)
GEMINI_API_KEY (o GOOGLE_API_KEY), GEMINI_MODEL
"""
from __future__ import annotations

import os

from .base import LLMError, LLMProvider


def get_provider() -> LLMProvider:
    provider = (os.getenv("LLM_PROVIDER") or "anthropic").strip().lower()
    if provider == "openai":
        key = os.getenv("OPENAI_API_KEY")
        if not key:
            raise LLMError("Falta OPENAI_API_KEY en .env.")
        from .openai_provider import OpenAIProvider

        return OpenAIProvider(api_key=key, model=os.getenv("OPENAI_MODEL", "").strip())
    if provider == "anthropic":
        key = os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise LLMError("Falta ANTHROPIC_API_KEY en .env.")
        from .anthropic_provider import AnthropicProvider

        return AnthropicProvider(
            api_key=key,
            model=os.getenv("ANTHROPIC_MODEL", "").strip(),
            web_search_tool=os.getenv("ANTHROPIC_WEB_SEARCH_TOOL", "web_search_20250305").strip(),
        )
    if provider == "gemini":
        key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not key:
            raise LLMError("Falta GEMINI_API_KEY en .env.")
        from .gemini_provider import GeminiProvider

        return GeminiProvider(api_key=key, model=os.getenv("GEMINI_MODEL", "").strip())
    if provider == "demo":
        from .demo_provider import DemoProvider

        return DemoProvider()
    raise LLMError(f"LLM_PROVIDER desconocido: {provider!r} (usá 'openai', 'anthropic', 'gemini' o 'demo').")
