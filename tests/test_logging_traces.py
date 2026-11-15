"""Logs, rastro de fallas, trazabilidad de la investigación normativa y mantenimiento de rastros."""
import json
import logging
import os
import time

import pytest

from src.agent import Agent, AgentSession
from src.llm.base import ChatTurn, LLMError, ToolCall, WebSearchOutcome
from src.llm.fake_provider import FakeProvider
from src.logging_setup import configure_logging, describe, log_exception, scrub
from src.memory import store
from src.research import research_rules
from src.tracing import Tracer, describe_event

from .helpers import OFFICIAL, ctx

SECRET = "monto $ 5.000 y CUIL 27-12345678-4"


@pytest.fixture
def logs():
    """Captura lo que escribe la aplicación, aunque configure_logging ya haya desactivado la propagación."""
    lines: list[str] = []

    class Collect(logging.Handler):
        def emit(self, record):
            lines.append(f"{record.levelname} {record.name}: {record.getMessage()}")

    handler, lg = Collect(), logging.getLogger("casas")
    old = lg.level
    lg.addHandler(handler)
    lg.setLevel(logging.DEBUG)
    yield lines
    lg.removeHandler(handler)
    lg.setLevel(old)


# ------------------------------------------------------------------ logging
def test_scrub_removes_personal_data_and_amounts():
    out = scrub(SECRET + "\n  y más " + "x" * 400)
    assert "5.000" not in out and "12345678" not in out and "\n" not in out
    assert scrub("pagó $ 5.000,50 en 80 horas") == "pagó <importe> en 80 horas"
    assert out.endswith("…") and len(out) <= 301


def test_log_exception_keeps_the_path_but_not_the_values(logs):
    # Los valores se arman en tiempo de ejecución: el traceback imprime líneas de código, nunca valores de variables.
    amount, cuil = "$ " + str(5 * 1000), "27-" + str(12345678) + "-4"
    local_only = str(111111 * 9)

    def explode(argument):
        raise ValueError(f"monto {amount}, CUIL {cuil}")

    try:
        explode(local_only)
    except ValueError as e:
        log_exception(logging.getLogger("casas.test"), "falló", e)
    text = "\n".join(logs)
    assert "ValueError" in text and "explode" in text and "test_logging_traces.py" in text
    assert "5000" not in text and "12345678" not in text and local_only not in text


def test_configure_logging_is_idempotent_and_reads_the_level(monkeypatch):
    lg = logging.getLogger("casas")
    saved = (list(lg.handlers), lg.level, lg.propagate)
    lg.handlers = []
    try:
        monkeypatch.setenv("LOG_LEVEL", "warning")
        configure_logging()
        configure_logging()
        assert len([h for h in lg.handlers if getattr(h, "_casas", False)]) == 1
        assert lg.level == logging.WARNING
        monkeypatch.setenv("LOG_LEVEL", "no-es-un-nivel")
        configure_logging()
        assert lg.level == logging.INFO
    finally:
        lg.handlers, lg.level, lg.propagate = saved[0], saved[1], saved[2]


# ------------------------------------------------------------------ fallas atrapadas
def test_tool_crash_is_traced_and_logged_without_values(logs, monkeypatch):
    def boom(self, args):
        raise RuntimeError(SECRET)

    monkeypatch.setattr(Agent, "tool_calculate_payroll", boom)
    s = AgentSession(economic_consent=True)
    out = Agent(FakeProvider(), s).execute_tool("calculate_payroll", {})
    assert out["status"] == "error" and "RuntimeError" in out["message"]
    ev = [e for e in s.tracer.events if e["event"] == "error"]
    assert ev == [{**ev[0], "where": "tool:calculate_payroll", "error_type": "RuntimeError"}]
    assert "5.000" not in json.dumps(s.tracer.events)
    text = "\n".join(logs)
    assert "ERROR casas.agent" in text and "RuntimeError" in text and "5.000" not in text and "12345678" not in text


def test_internal_turn_failure_is_traced_logged_and_rolled_back(logs):
    def boom(_messages):
        raise KeyError(SECRET)

    s = AgentSession()
    with pytest.raises(KeyError):
        Agent(FakeProvider(chat_script=boom), s).handle("¿qué es el SAC?")
    assert s.history == []
    assert [(e["where"], e["error_type"]) for e in s.tracer.events if e["event"] == "error"] == [("turn", "KeyError")]
    assert s.tracer.summary()["errors"] == 1
    assert any("turno cancelado por un error interno" in l and "5.000" not in l for l in logs)


def test_provider_failure_is_a_warning_not_a_second_trace_error(logs):
    def boom(_messages):
        raise LLMError("sin red")

    s = AgentSession()
    with pytest.raises(LLMError):
        Agent(FakeProvider(chat_script=boom), s).handle("hola")
    assert not [e for e in s.tracer.events if e["event"] == "error"]
    assert s.tracer.summary()["errors"] == 1  # el llm_call con error, una sola vez
    assert any(l.startswith("WARNING casas.agent") and "sin red" in l for l in logs)


def test_trace_write_failure_is_logged_once(logs, tmp_path):
    blocker = tmp_path / "archivo"
    blocker.write_text("x")
    t = Tracer(path=blocker / "t.jsonl")  # la "carpeta" es un archivo: escribir falla
    t.decision("a")
    t.decision("b")
    assert len(t.events) == 2  # sigue en memoria
    assert len([l for l in logs if "No se pudo escribir el rastro" in l]) == 1


def test_corrupt_store_file_is_reported(logs, tmp_path):
    bad = tmp_path / "research_cache.json"
    bad.write_text("{no es json", encoding="utf-8")
    store.PersistentResearchCache(bad)
    assert any("research_cache.json" in l and "JSONDecodeError" in l for l in logs)
    logs.clear()
    store.PersistentResearchCache(tmp_path / "no-existe.json")
    assert logs == []  # que el archivo todavía no exista es lo normal: no es un aviso


# ------------------------------------------------------------------ investigación normativa
def events(t: Tracer):
    return [e for e in t.events if e["event"] == "research"]


def bad_json(_prompt):
    raise LLMError("json roto")


def test_research_is_traced_for_every_outcome(logs):
    t, cache = Tracer(), {}
    ok = FakeProvider(search=WebSearchOutcome(True, "informe", [OFFICIAL, "https://blog.example.com/x"]), extraction={"facts": []})
    research_rules(ctx(), ok, cache, tracer=t)
    research_rules(ctx(), ok, cache, tracer=t)  # mismo caso: sale del caché
    research_rules(ctx("2026-10"), FakeProvider(search=LLMError("429 cuota")), tracer=t)
    research_rules(ctx("2026-09"), FakeProvider(search=WebSearchOutcome(False, "de memoria", [])), tracer=t)
    research_rules(ctx("2026-08"), FakeProvider(search=WebSearchOutcome(True, "i", [OFFICIAL]), extraction=bad_json), tracer=t)
    ev = events(t)
    assert [e["outcome"] for e in ev] == ["searched", "cache_hit", "search_failed", "no_search", "extract_failed"]
    searched = ev[0]
    assert searched["sources"] == 2 and searched["official_sources"] == 1 and searched["period"] == "2026-11"
    assert searched["search_performed"] is True and searched["latency_ms"] >= 0
    assert ev[2]["error_type"] == "LLMError" and ev[2]["search_performed"] is False
    raw = json.dumps(t.events)
    assert "429" not in raw and "cuota" not in raw  # el texto del error no va al rastro
    text = "\n".join(logs)
    assert "investigación searched" in text and "investigación cache_hit" in text
    assert any(l.startswith("WARNING casas.research") and "la búsqueda web falló" in l for l in logs)
    assert any("no ejecutó la búsqueda web" in l for l in logs)


def test_agent_research_tool_leaves_a_research_event():
    p = FakeProvider(
        search=WebSearchOutcome(True, "informe", [OFFICIAL]), extraction={"facts": []},
        chat_script=[ChatTurn("", [ToolCall("c1", "research_rules", {
            "period": "2026-11", "task_category": "Personal para tareas generales", "with_retirement": True,
            "payment_mode": "hourly", "weekly_hours": 20, "jurisdiction": "Ciudad Autónoma de Buenos Aires"})]),
            ChatTurn("Listo.")])
    s = AgentSession(economic_consent=True)
    Agent(p, s).handle("buscá la normativa de noviembre de 2026")
    assert [e["outcome"] for e in events(s.tracer)] == ["searched"]


# ------------------------------------------------------------------ visor y mantenimiento de rastros
def make_trace(data_dir, name, age_days=0.0, lines=None):
    p = data_dir / "traces" / f"{name}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines if lines is not None else [json.dumps({"event": "x"})]), encoding="utf-8")
    t = time.time() - age_days * 86400
    os.utime(p, (t, t))
    return p


def test_prune_removes_old_and_excess_traces_but_never_the_current_one(tmp_path, monkeypatch):
    monkeypatch.setenv("CASAS_DATA_DIR", str(tmp_path))
    old = make_trace(tmp_path, "a" * 12, age_days=45)
    cur = make_trace(tmp_path, "b" * 12, age_days=45)  # la sesión en curso, aunque sea vieja
    recent = [make_trace(tmp_path, f"{i:012x}", age_days=i) for i in range(1, 6)]
    assert store.prune_traces(keep="b" * 12, max_age_days=30, max_files=4) == 3  # vencido + 2 por exceso
    assert not old.exists() and cur.exists()
    assert [p.exists() for p in recent] == [True, True, True, False, False]  # quedan los 3 más nuevos + la actual
    assert store.prune_traces(keep="b" * 12) == 0


def test_list_and_read_traces_are_safe(tmp_path, monkeypatch):
    monkeypatch.setenv("CASAS_DATA_DIR", str(tmp_path))
    assert store.list_traces() == [] and store.read_trace("a" * 12) == []
    make_trace(tmp_path, "a" * 12, age_days=2)
    make_trace(tmp_path, "b" * 12, age_days=1,
               lines=[json.dumps({"event": "llm_call"}), '{"event": "tool_ca', json.dumps({"event": "refusal"})])
    (tmp_path / "traces" / "notas.jsonl").write_text("no es un rastro", encoding="utf-8")
    (tmp_path / "checkpoint.json").write_text('{"event": "secreto"}', encoding="utf-8")
    assert store.list_traces() == ["b" * 12, "a" * 12]  # la más reciente primero; ignora archivos ajenos
    assert [e["event"] for e in store.read_trace("b" * 12)] == ["llm_call", "refusal"]  # tolera una línea cortada
    for bad in ("../checkpoint", "..\\checkpoint", "", "zzzzzzzzzzzz", "a" * 13):
        assert store.read_trace(bad) == []


def test_describe_event_is_one_readable_line_without_values():
    assert describe_event({"event": "tool_call", "tool": "calculate_payroll", "status": "ok", "latency_ms": 12.3}) \
        == "calculate_payroll · ok · 12.3 ms"
    assert "10/5 tokens" in describe_event({"event": "llm_call", "provider": "p", "model": "m", "latency_ms": 5,
                                            "usage": {"input_tokens": 10, "output_tokens": 5}})
    assert describe_event({"event": "error", "where": "turn", "error_type": "KeyError"}) == "turn · KeyError"
    assert describe_event({"ts": "t", "session": "s", "event": "research", "outcome": "cache_hit", "period": "2026-11"}) \
        == "outcome=cache_hit · period=2026-11"
