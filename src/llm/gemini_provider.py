"""Adaptador Gemini — google-genai con grounding en Google Search.

Diferencias con los otros adaptadores:
 * La API de Gemini NO permite filtrar dominios en la búsqueda ni forzar la herramienta.
   Por eso: (a) se pide en el prompt priorizar dominios oficiales y (b) el filtro duro lo
   hace el software después (evidence.validate_facts descarta toda fuente no oficial).
 * Se considera que hubo búsqueda solo si grounding_metadata trae web_search_queries
   (o chunks web): es el equivalente al evento web_search_call de OpenAI.
 * Las URLs de las fuentes vienen como redirecciones de Google (vertexaisearch...). Se
   resuelven a la URL final antes de validar el dominio.
"""
from __future__ import annotations

import json
from typing import Any, Callable

from .base import ChatTurn, LLMError, ToolCall, ToolSpec, WebSearchOutcome, _get, parse_json_loose

REDIRECT_HOST = "vertexaisearch.cloud.google.com"


def resolve_redirect(url: str, timeout: float = 10.0) -> str:
    """Sigue las redirecciones de grounding hasta la URL final. Si falla, devuelve la original
    (que luego será rechazada por no ser un dominio oficial)."""
    from urllib.parse import urlparse

    if urlparse(url).hostname != REDIRECT_HOST:
        return url
    try:
        import httpx

        with httpx.Client(follow_redirects=True, timeout=timeout) as c:
            r = c.get(url, headers={"Range": "bytes=0-0"})
            return str(r.url)
    except Exception:  # noqa: BLE001
        return url


def _clean_schema(schema: Any) -> Any:
    """Gemini acepta un subconjunto de JSON Schema: se eliminan uniones de tipos ('type': [..])."""
    if isinstance(schema, dict):
        out = {}
        for k, v in schema.items():
            if k == "type" and isinstance(v, list):
                non_null = [t for t in v if t != "null"]
                out[k] = "string" if "string" in non_null else (non_null[0] if non_null else "string")
                if "null" in v:
                    out["nullable"] = True
            else:
                out[k] = _clean_schema(v)
        return out
    if isinstance(schema, list):
        return [_clean_schema(x) for x in schema]
    return schema


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, client: Any | None = None,
                 resolver: Callable[[str], str] = resolve_redirect):
        if not model:
            raise LLMError("Falta GEMINI_MODEL.")
        self.model = model
        self.resolver = resolver
        if client is None:
            from google import genai

            client = genai.Client(api_key=api_key)
        self.client = client

    # ------------------------------------------------------------ búsqueda
    def web_search(self, system: str, prompt: str, allowed_domains: list[str]) -> WebSearchOutcome:
        from google.genai import types

        domains = ", ".join(allowed_domains)
        steer = (
            f"\n\nRestricción de fuentes: buscá y citá únicamente páginas de estos dominios oficiales "
            f"(incluidos subdominios): {domains}. Si no encontrás un dato ahí, decilo; no uses otras fuentes. "
            "En el informe escribí la URL completa y exacta de cada fuente."
        )
        try:
            resp = self.client.models.generate_content(
                model=self.model,
                contents=prompt + steer,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                ),
            )
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"Gemini web_search falló: {e}") from e
        return self.parse_search_response(resp, self.resolver)

    @staticmethod
    def parse_search_response(resp: Any, resolver: Callable[[str], str] = lambda u: u) -> WebSearchOutcome:
        text = ""
        try:
            text = _get(resp, "text", "") or ""
        except Exception:  # noqa: BLE001 — sin partes de texto
            text = ""
        urls: list[str] = []
        titles: dict[str, str] = {}
        performed = False
        for cand in _get(resp, "candidates", []) or []:
            gm = _get(cand, "grounding_metadata")
            if not gm:
                continue
            if _get(gm, "web_search_queries"):
                performed = True
            for chunk in _get(gm, "grounding_chunks", []) or []:
                web = _get(chunk, "web")
                uri = _get(web, "uri") if web else None
                if not uri:
                    continue
                performed = True
                final = resolver(uri)
                urls.append(final)
                titles[final] = _get(web, "title") or ""
        return WebSearchOutcome(
            search_performed=performed, text=text,
            source_urls=list(dict.fromkeys(urls)), source_titles=titles,
            raw_event_types=["grounding_metadata"] if performed else [],
        )

    # ------------------------------------------------------------ JSON
    def complete_json(self, system: str, prompt: str) -> Any:
        from google.genai import types

        try:
            resp = self.client.models.generate_content(
                model=self.model, contents=prompt,
                config=types.GenerateContentConfig(system_instruction=system, response_mime_type="application/json"),
            )
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"Gemini falló: {e}") from e
        return parse_json_loose(_get(resp, "text", "") or "")

    # ------------------------------------------------------------ chat
    @staticmethod
    def _to_contents(messages: list[dict]) -> list[Any]:
        from google.genai import types

        out: list[Any] = []
        for m in messages:
            if m["role"] == "user":
                out.append(types.Content(role="user", parts=[types.Part(text=m["content"])]))
            elif m["role"] == "assistant":
                raw = m.get("raw")
                if raw is not None:  # conserva firmas de razonamiento requeridas por Gemini
                    out.append(raw)
                    continue
                parts = []
                if m.get("content"):
                    parts.append(types.Part(text=m["content"]))
                for tc in m.get("tool_calls", []):
                    parts.append(types.Part(function_call=types.FunctionCall(name=tc.name, args=tc.arguments)))
                if parts:
                    out.append(types.Content(role="model", parts=parts))
            elif m["role"] == "tool":
                try:
                    payload = json.loads(m["content"])
                except json.JSONDecodeError:
                    payload = {"result": m["content"]}
                if not isinstance(payload, dict):
                    payload = {"result": payload}
                part = types.Part.from_function_response(name=m["name"], response=payload)
                if out and out[-1].role == "user" and out[-1].parts and out[-1].parts[0].function_response is not None:
                    out[-1].parts.append(part)
                else:
                    out.append(types.Content(role="user", parts=[part]))
        return out

    def chat(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ChatTurn:
        from google.genai import types

        decls = [types.FunctionDeclaration(name=t.name, description=t.description,
                                           parameters_json_schema=_clean_schema(t.parameters)) for t in tools]
        try:
            resp = self.client.models.generate_content(
                model=self.model, contents=self._to_contents(messages),
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    tools=[types.Tool(function_declarations=decls)] if decls else None,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                ),
            )
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"Gemini falló: {e}") from e
        text, calls, raw = [], [], None
        cands = _get(resp, "candidates", []) or []
        if cands:
            raw = _get(cands[0], "content")
            for i, part in enumerate(_get(raw, "parts", []) or []):
                if _get(part, "text") and not _get(part, "thought"):
                    text.append(_get(part, "text"))
                fc = _get(part, "function_call")
                if fc:
                    calls.append(ToolCall(id=_get(fc, "id") or f"{_get(fc, 'name')}-{i}",
                                          name=_get(fc, "name"), arguments=dict(_get(fc, "args") or {})))
        u = _get(resp, "usage_metadata")
        usage = {"input_tokens": _get(u, "prompt_token_count", 0) or 0,
                 "output_tokens": _get(u, "candidates_token_count", 0) or 0} if u else None
        return ChatTurn(text="".join(text), tool_calls=calls, usage=usage, raw=raw)
