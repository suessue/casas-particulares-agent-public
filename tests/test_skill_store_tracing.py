import json
from datetime import datetime, timedelta

from src.llm.base import ChatTurn, WebSearchOutcome
from src.llm.fake_provider import FakeProvider
from src.memory import store
from src.research import research_rules
from src.schemas import ResearchResult, ResearchStatus
from src.skills.loader import load_skill, procedure_names, skill_prompt, use_skill
from src.tracing import Tracer

from .helpers import OFFICIAL, ctx


# ------------------------------------------------------------------ skill
def test_skill_loads_metadata_and_procedures():
    s = load_skill()
    assert s["meta"]["name"] == "payroll-casas-particulares"
    for proc in ("presupuestar_mes", "liquidar_mes", "acompanar_arca", "comparar_sugerencia_arca",
                 "caso_sin_fuente", "aprobar_valores"):
        assert proc in procedure_names()
    assert "Skill activa" in skill_prompt()


def test_use_skill_progressive_disclosure():
    out = use_skill("Liquidar mes")
    assert out["found"] and "calculate_payroll" in out["instructions"]
    miss = use_skill("inexistente")
    assert miss["found"] is False and "liquidar_mes" in miss["available"]


# ------------------------------------------------------------------ persistencia
def result(status, checked_at, period="2026-11"):
    return ResearchResult(period=period, context_key=["k"], status=status, checked_at=checked_at, search_performed=True)


def test_cache_persists_verified_but_not_failed(tmp_path):
    path = tmp_path / "c.json"
    now = datetime(2026, 11, 10, 12, 0)
    c = store.PersistentResearchCache(path, now=lambda: now)
    k_ok, k_bad = ("2026-11", "a"), ("2026-11", "b")
    c[k_ok] = result(ResearchStatus.VERIFICADO, now.isoformat(timespec="minutes"))
    c[k_bad] = result(ResearchStatus.SIN_FUENTES, now.isoformat(timespec="minutes"))
    again = store.PersistentResearchCache(path, now=lambda: now)
    assert k_ok in again and k_bad not in again


def test_cache_expires_after_ttl(tmp_path):
    path = tmp_path / "c.json"
    t0 = datetime(2026, 11, 10, 12, 0)
    c = store.PersistentResearchCache(path, now=lambda: t0)
    c[("2026-11", "a")] = result(ResearchStatus.VERIFICADO, t0.isoformat(timespec="minutes"))
    later = store.PersistentResearchCache(path, now=lambda: t0 + timedelta(hours=25))
    assert ("2026-11", "a") not in later


def test_cache_key_keeps_periods_apart(tmp_path):
    p = FakeProvider(search=WebSearchOutcome(True, "i", [OFFICIAL]), extraction={"facts": []})
    c = store.PersistentResearchCache(tmp_path / "c.json")
    research_rules(ctx("2026-08"), p, c)
    research_rules(ctx("2026-11"), p, c)
    assert len(p.search_prompts) == 2


def test_checkpoint_roundtrip_and_delete(tmp_path, monkeypatch):
    monkeypatch.setenv("CASAS_DATA_DIR", str(tmp_path))
    assert store.load_checkpoint() is None
    store.save_checkpoint({"case": {"period": "2026-11"}, "chat": []})
    assert store.load_checkpoint()["case"]["period"] == "2026-11"
    assert store.delete_checkpoint() is True and store.load_checkpoint() is None


# ------------------------------------------------------------------ trazas
def test_trace_never_stores_values_by_default(tmp_path):
    t = Tracer(path=tmp_path / "t.jsonl")
    t.tool_call("calculate_payroll", {"hourly_rate": "5000"}, {"status": "ok", "secret": "$ 400.000"}, 12.3)
    t.llm_call("fake", "m", 50.0, {"input_tokens": 10, "output_tokens": 5}, ["calculate_payroll"])
    raw = (tmp_path / "t.jsonl").read_text(encoding="utf-8")
    assert "5000" not in raw and "400.000" not in raw
    ev = [json.loads(line) for line in raw.splitlines()]
    assert ev[0]["arg_keys"] == ["hourly_rate"]
    assert t.summary() == {"llm_calls": 1, "tool_calls": 1, "tools_used": ["calculate_payroll"], "errors": 0,
                           "latency_ms_total": 62.3, "input_tokens": 10, "output_tokens": 5}


def test_agent_records_trace_events():
    from src.agent import Agent, AgentSession
    s = AgentSession()
    a = Agent(FakeProvider(chat_script=[ChatTurn("hola")]), s)
    a.handle("¿Qué es el SAC?")
    assert s.tracer.summary()["llm_calls"] == 1
    a.handle("Generá el recibo por mí")
    assert any(e["event"] == "refusal" for e in s.tracer.events)


def test_cache_is_shared_between_sessions_and_expires_in_memory(tmp_path):
    path = tmp_path / "c.json"
    clock = {"now": datetime(2026, 11, 10, 12, 0)}
    stamp = clock["now"].isoformat(timespec="minutes")
    a = store.PersistentResearchCache(path, now=lambda: clock["now"])
    b = store.PersistentResearchCache(path, now=lambda: clock["now"])
    a[("2026-10", "a")] = result(ResearchStatus.VERIFICADO, stamp, "2026-10")
    b[("2026-11", "b")] = result(ResearchStatus.VERIFICADO, stamp)  # no pisa lo que guardó la otra sesión
    again = store.PersistentResearchCache(path, now=lambda: clock["now"])
    assert ("2026-10", "a") in again and ("2026-11", "b") in again
    clock["now"] += timedelta(hours=25)
    assert ("2026-10", "a") not in a and a.get(("2026-10", "a")) is None  # vence aunque la sesión siga abierta
