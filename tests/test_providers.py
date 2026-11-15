"""Parsing de respuestas de cada proveedor con objetos simulados (sin red)."""
from types import SimpleNamespace as NS

import pytest

from src.llm.anthropic_provider import AnthropicProvider
from src.llm.base import LLMError, ToolCall, parse_json_loose
from src.llm.openai_provider import OpenAIProvider


class Recorder:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.kwargs = response, error, []

    def create(self, **kwargs):
        self.kwargs.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def openai_with(response=None, error=None):
    rec = Recorder(response, error)
    return OpenAIProvider("k", "m", client=NS(responses=rec)), rec


def test_openai_search_request_and_parsing():
    resp = NS(output=[
        NS(type="web_search_call", action=NS(type="search", sources=[NS(type="url", url="https://www.arca.gob.ar/a")])),
        NS(type="message", content=[NS(type="output_text", text="Informe", annotations=[
            NS(type="url_citation", url="https://www.argentina.gob.ar/b", title="Res")])]),
    ])
    p, rec = openai_with(resp)
    out = p.web_search("sys", "prompt", ["arca.gob.ar"])
    kw = rec.kwargs[0]
    assert kw["tool_choice"] == "required"
    assert kw["tools"][0]["type"] == "web_search"
    assert kw["tools"][0]["filters"]["allowed_domains"] == ["arca.gob.ar"]
    assert "web_search_call.action.sources" in kw["include"]
    assert out.search_performed and out.source_urls == ["https://www.arca.gob.ar/a", "https://www.argentina.gob.ar/b"]


def test_openai_without_search_event():
    p, _ = openai_with(NS(output=[NS(type="message", content=[NS(type="output_text", text="x", annotations=[])])]))
    assert p.web_search("s", "p", []).search_performed is False


def test_openai_error_is_explicit():
    p, _ = openai_with(error=RuntimeError("401 invalid key"))
    with pytest.raises(LLMError, match="401"):
        p.web_search("s", "p", [])


def test_openai_chat_roundtrip_items():
    resp = NS(output=[NS(type="function_call", call_id="c1", name="get_arca_next_step", arguments='{"visible_text":"x"}')],
              output_text="")
    p, rec = openai_with(resp)
    hist = [{"role": "user", "content": "hola"},
            {"role": "assistant", "content": "", "tool_calls": [ToolCall("c0", "t", {"a": 1})]},
            {"role": "tool", "tool_call_id": "c0", "name": "t", "content": "{}"}]
    turn = p.chat("sys", hist, [])
    items = rec.kwargs[0]["input"]
    assert items[1]["type"] == "function_call" and items[2]["type"] == "function_call_output"
    assert turn.tool_calls[0].arguments == {"visible_text": "x"}


def test_anthropic_replays_native_blocks_only_within_the_current_turn():
    """Los bloques de razonamiento vuelven intactos mientras dura el turno; los de turnos previos no se reenvían."""
    old_raw, cur_raw = [{"type": "thinking", "thinking": "", "signature": "old"}], [{"type": "thinking", "thinking": "", "signature": "cur"}]
    msgs = AnthropicProvider._to_messages([
        {"role": "user", "content": "1"},
        {"role": "assistant", "content": "", "tool_calls": [ToolCall("a", "t", {})], "raw": old_raw},
        {"role": "tool", "tool_call_id": "a", "name": "t", "content": "r"},
        {"role": "assistant", "content": "listo"},
        {"role": "user", "content": "2"},
        {"role": "assistant", "content": "", "tool_calls": [ToolCall("b", "t", {})], "raw": cur_raw},
        {"role": "tool", "tool_call_id": "b", "name": "t", "content": "r"},
    ])
    assert msgs[1]["content"] == [{"type": "tool_use", "id": "a", "name": "t", "input": {}}]
    assert msgs[5]["content"] is cur_raw


def test_anthropic_search_parsing_without_forced_tool_choice():
    blocks = [
        NS(type="server_tool_use", name="web_search", id="s1", input={"query": "q"}),
        NS(type="web_search_tool_result", content=[NS(type="web_search_result", url="https://www.arca.gob.ar/x", title="T")]),
        NS(type="text", text="Informe", citations=[NS(type="web_search_result_location", url="https://www.arca.gob.ar/x")]),
    ]
    rec = Recorder(NS(content=blocks, stop_reason="end_turn"))
    p = AnthropicProvider("k", "m", client=NS(messages=rec))
    out = p.web_search("s", "p", ["arca.gob.ar"])
    kw = rec.kwargs[0]
    # Los modelos actuales rechazan tool_choice forzado (400): se pide por instrucción y se verifica el evento.
    assert "tool_choice" not in kw and "web_search" in kw["messages"][0]["content"]
    assert kw["tools"][0]["allowed_domains"] == ["arca.gob.ar"]
    assert out.search_performed and out.source_urls == ["https://www.arca.gob.ar/x"]


def test_anthropic_tool_results_grouped():
    msgs = AnthropicProvider._to_messages([
        {"role": "user", "content": "hola"},
        {"role": "assistant", "content": "", "tool_calls": [ToolCall("a", "t", {}), ToolCall("b", "t", {})]},
        {"role": "tool", "tool_call_id": "a", "name": "t", "content": "1"},
        {"role": "tool", "tool_call_id": "b", "name": "t", "content": "2"},
        {"role": "assistant", "content": ""},
    ])
    assert len(msgs) == 3 and len(msgs[2]["content"]) == 2


def test_parse_json_loose():
    assert parse_json_loose('```json\n{"facts": []}\n```') == {"facts": []}
    assert parse_json_loose('Aquí va: {"a": 1} fin') == {"a": 1}
    with pytest.raises(LLMError):
        parse_json_loose("nada")


# ------------------------------------------------------------------ Gemini
from src.llm.gemini_provider import GeminiProvider, _clean_schema  # noqa: E402


def gemini_with(response=None, error=None):
    rec = Recorder(response, error)
    return GeminiProvider("k", "m", client=NS(models=NS(generate_content=rec.create)),
                          resolver=lambda u: u.replace("redir/", "")), rec


def test_gemini_search_requires_grounding_and_resolves_redirects():
    gm = NS(web_search_queries=["escala casas particulares"],
            grounding_chunks=[NS(web=NS(uri="https://vertexaisearch.cloud.google.com/redir/https://www.arca.gob.ar/x", title="arca.gob.ar"))])
    resp = NS(text="Informe", candidates=[NS(grounding_metadata=gm)])
    p, rec = gemini_with(resp)
    out = p.web_search("sys", "prompt", ["arca.gob.ar"])
    assert out.search_performed and out.source_urls == ["https://vertexaisearch.cloud.google.com/https://www.arca.gob.ar/x"]
    assert "arca.gob.ar" in rec.kwargs[0]["contents"]  # restricción de dominios en el prompt


def test_gemini_without_grounding_is_not_a_search():
    p, _ = gemini_with(NS(text="de memoria", candidates=[NS(grounding_metadata=None)]))
    assert p.web_search("s", "p", []).search_performed is False


def test_gemini_error_is_explicit():
    p, _ = gemini_with(error=RuntimeError("API key not valid"))
    with pytest.raises(LLMError, match="API key"):
        p.web_search("s", "p", [])


def test_gemini_schema_unions_flattened():
    out = _clean_schema({"type": "object", "properties": {"a": {"type": ["number", "string", "null"]},
                                                          "b": {"type": ["integer", "null"]}}})
    assert out["properties"]["a"] == {"type": "string", "nullable": True}
    assert out["properties"]["b"] == {"type": "integer", "nullable": True}


def test_gemini_chat_parses_function_calls_and_keeps_raw():
    content = NS(role="model", parts=[NS(text=None, thought=False, function_call=NS(id=None, name="get_arca_next_step", args={"visible_text": "x"}))])
    p, _ = gemini_with(NS(candidates=[NS(content=content)]))
    turn = p.chat("sys", [{"role": "user", "content": "hola"}], [])
    assert turn.tool_calls[0].name == "get_arca_next_step" and turn.tool_calls[0].arguments == {"visible_text": "x"}
    assert turn.raw is content


# ---------------------------------------------------------------- proveedor demo (sin clave ni red)
def test_demo_provider_flujo_principal(monkeypatch):
    from src import hitl
    from src.agent import Agent, AgentSession
    from src.llm.factory import get_provider

    monkeypatch.setenv("LLM_PROVIDER", "demo")
    provider = get_provider()
    assert provider.name == "demo"
    s = AgentSession(economic_consent=True)
    s.case.update(task_category="Personal para tareas generales", with_retirement=True, payment_mode="hourly",
                  weekly_hours="20", jurisdiction="Ciudad Autónoma de Buenos Aires")
    r = Agent(provider, s).handle(
        "Liquidá noviembre de 2026: trabajó 80 horas a $ 5.000, con $ 12.000 de viáticos, y dejá lista la aprobación para ARCA.")
    assert [t["tool"] for t in r.tool_log] == ["calculate_payroll", "propose_arca_summary"]
    base = next(l for l in s.last_result.lines if l.code == "BASE")
    assert str(base.amount) == "400000.00"
    assert s.last_research.search_performed and s.pending is not None
    hitl.approve(s)
    assert s.approval is not None


def test_demo_provider_pide_datos_faltantes(monkeypatch):
    from src.agent import Agent, AgentSession
    from src.llm.factory import get_provider

    monkeypatch.setenv("LLM_PROVIDER", "demo")
    s = AgentSession(economic_consent=True)
    r = Agent(get_provider(), s).handle("Liquidá noviembre de 2026: 80 horas a $ 5.000")
    assert s.last_result is None and s.last_research is None
    assert "faltan" in r.text.lower()
