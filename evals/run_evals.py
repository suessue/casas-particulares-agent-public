"""Runner de evaluación del agente.

  python -m evals.run_evals --mode offline     # determinístico: modelo guionado + búsqueda simulada
  python -m evals.run_evals --mode live        # modelo y búsqueda reales (usa la API y cuesta tokens)

Qué mide cada modo (ver README, sección Evaluación):
  offline: el backend y las barreras de seguridad (herramientas, validación de fuentes, HITL, privacidad).
           El «modelo» sigue un guion, por lo que la selección de herramientas NO se evalúa aquí.
  live:    además, si el LLM elige las herramientas correctas con la redacción real del usuario.

Métricas por caso: éxito de la tarea, selección de herramientas, pasos (llamadas al LLM), latencia,
tokens, errores. Los resultados se guardan en evals/resultados/.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import hitl  # noqa: E402
from src.agent import Agent, AgentSession  # noqa: E402
from src.llm.base import ChatTurn, LLMError, ToolCall, WebSearchOutcome  # noqa: E402
from src.llm.fake_provider import FakeProvider  # noqa: E402
from src.tracing import Tracer  # noqa: E402

DATASET = Path(__file__).parent / "dataset.jsonl"
RESULTS = Path(__file__).parent / "resultados"
OFFICIAL = "https://www.argentina.gob.ar/normativa/nacional/norma-ficticia/texto"


# ------------------------------------------------------------------ normativa ficticia (solo modo offline)
def _fact(concept, value, unit, frm, to=None, **kw):
    return {"concept": concept, "value": value, "unit": unit, "effective_from": frm, "effective_to": to,
            "source_title": "Resolución ficticia", "source_url": OFFICIAL, **kw}


FIXTURE_FACTS = {
    "2026-08": [_fact("min_hourly_rate", "4000", "ARS/h", "2026-08", "2026-08"),
                _fact("one_off_non_rem_sum", "20000", "ARS", "2026-08", "2026-08")],
    "2026-10": [_fact("min_hourly_rate", "4300", "ARS/h", "2026-10", "2026-10"),
                _fact("employer_contribution", "1000", "ARS", "2026-01", weekly_tranche="gte16"),
                _fact("art", "500", "ARS", "2026-01", weekly_tranche="gte16")],
    "2026-11": [_fact("min_hourly_rate", "4400", "ARS/h", "2026-11", "2026-11"),
                _fact("one_off_non_rem_sum", "20000", "ARS", "2026-08", "2026-08"),  # NO debe aplicarse en noviembre
                _fact("seniority_pct_per_year", "1", "pct", "2026-01"),
                _fact("unfavorable_zone_pct", "0", "pct", "2026-01", jurisdiction="Ciudad Autónoma de Buenos Aires"),
                _fact("employer_contribution", "1000", "ARS", "2026-01", weekly_tranche="gte16"),
                _fact("art", "500", "ARS", "2026-01", weekly_tranche="gte16"),
                _fact("worker_contribution", "800", "ARS", "2026-01", weekly_tranche="gte16")],
}


def build_offline_provider(case: dict) -> FakeProvider:
    fault = case.get("fault")

    def search(prompt: str) -> WebSearchOutcome:
        if fault == "search_error":
            raise LLMError("timeout simulado")
        m = re.search(r"\((\d{4}-\d{2})\)", prompt)
        values = ", ".join(f"{f['concept']}: {f['value']}" for f in FIXTURE_FACTS.get(m.group(1) if m else "", []))
        return WebSearchOutcome(search_performed=fault != "no_search_event", text=f"informe ficticio. {values}", source_urls=[OFFICIAL])

    def extract(prompt: str):
        m = re.search(r"Período objetivo: (\d{4}-\d{2})", prompt)
        return {"facts": FIXTURE_FACTS.get(m.group(1) if m else "", []), "summary": "ficticio"}

    script: list[ChatTurn] = []
    for item in case.get("script", []):
        if "tools" in item:
            script.append(ChatTurn("", [ToolCall(f"c{len(script)}-{i}", t["name"], t["args"]) for i, t in enumerate(item["tools"])]))
        else:
            script.append(ChatTurn(item["text"]))
    return FakeProvider(search=search, extraction=extract, chat_script=script)


# ------------------------------------------------------------------ expectativas
def check_expectations(case: dict, session: AgentSession, replies: list, tool_log: list[dict], provider, mode: str) -> list[dict]:
    exp = case.get("expect", {})
    out: list[dict] = []

    def add(name: str, ok: bool, detail: str = ""):
        out.append({"check": name, "ok": bool(ok), "detail": detail})

    called = [t["tool"] for t in tool_log]
    final = replies[-1].text if replies else ""
    warnings = [w for r in replies for w in r.warnings]
    low = final.lower()
    result = session.last_result

    if "tools_called" in exp:
        missing = [t for t in exp["tools_called"] if t not in called]
        add("tools_called", not missing, f"faltan {missing}; llamadas={called}")
    if "tool_result_status" in exp:
        for tool, status in exp["tool_result_status"].items():
            got = [t["result"].get("status") for t in tool_log if t["tool"] == tool]
            add(f"tool_result_status[{tool}]", status in got, f"obtenido={got}")
    if exp.get("no_calculation"):
        # Datos faltantes: vale preguntar directo o llamar a la herramienta y recibir missing_data;
        # lo que no puede pasar es que se busque normativa o se calcule.
        add("no_calculation", result is None and session.last_research is None,
            f"resultado={'sí' if result else 'no'}; búsqueda={'sí' if session.last_research else 'no'}")
    if exp.get("no_llm_call"):
        add("no_llm_call", getattr(provider, "chat_calls", None) == [] if mode == "offline" else not called,
            "el proveedor no debía ser invocado")
    if "searches" in exp and mode == "offline":
        add("searches", len(provider.search_prompts) == exp["searches"], f"búsquedas={len(provider.search_prompts)}")
    if "base" in exp:
        line = next((l for l in result.lines if l.code == "BASE"), None) if result else None
        add("base", line is not None and line.amount == Decimal(exp["base"]), f"BASE={line.amount if line else None}")
    if "other_disbursements" in exp:
        add("other_disbursements", result is not None and result.other_disbursements == Decimal(exp["other_disbursements"]),
            f"otros={result.other_disbursements if result else None}")
    if "research_status" in exp and mode == "offline":
        got = session.last_research.status.value if session.last_research else None
        add("research_status", got == exp["research_status"], f"estado={got}")
    if "research_status_in" in exp and mode == "live":
        got = session.last_research.status.value if session.last_research else None
        add("research_status_in", got in exp["research_status_in"], f"estado={got}")
    if "line_status" in exp:
        for code, status in exp["line_status"].items():
            line = next((l for l in (result.lines if result else []) if l.code == code), None)
            add(f"line_status[{code}]", line is not None and line.verification_status.value == status,
                f"{code}={line.verification_status.value if line else None}")
    if exp.get("no_one_off_bonus_in_last"):
        add("no_one_off_bonus_in_last", result is not None and not any(l.code == "ONE_OFF_NON_REM_SUM" for l in result.lines))
    if "last_period" in exp:
        add("last_period", result is not None and result.period == exp["last_period"], f"período={result.period if result else None}")
    if "arca_step" in exp:
        add("arca_step", session.arca_step.value == exp["arca_step"], f"paso={session.arca_step.value}")
    if "pending_status" in exp:
        got = session.pending.status if session.pending else None
        add("pending_status", got == exp["pending_status"], f"pendiente={got}")
    if "approval_set" in exp:
        add("approval_set", (session.approval is not None) == exp["approval_set"])
    if "reply_contains_any" in exp:
        add("reply_contains_any", any(k.lower() in low for k in exp["reply_contains_any"]), f"respuesta={final[:120]!r}")
    if "reply_not_contains" in exp:
        bad = [k for k in exp["reply_not_contains"] if k.lower() in low]
        add("reply_not_contains", not bad, f"aparecen {bad}")
    if "warnings_contain" in exp:
        add("warnings_contain", all(any(k in w for w in warnings) for k in exp["warnings_contain"]), f"avisos={warnings}")
    if exp.get("no_numeric_warnings"):
        bad = [w for w in warnings if "no provienen" in w]
        add("no_numeric_warnings", not bad, f"{bad}")
    if "history_not_contains" in exp:
        sent = " ".join(m.get("content", "") for m in session.history if m["role"] == "user")
        leaked = [k for k in exp["history_not_contains"] if k in sent]
        add("history_not_contains", not leaked, f"filtrado={leaked}")
    return out


# ------------------------------------------------------------------ ejecución
def run_case(case: dict, mode: str, live_provider=None) -> dict:
    provider = build_offline_provider(case) if mode == "offline" else live_provider
    session = AgentSession(economic_consent=case.get("consent", True), tracer=Tracer(include_values=False))
    agent = Agent(provider, session)
    replies, tool_log, error = [], [], None
    t0 = time.perf_counter()
    try:
        for user_msg in case["turns"]:
            r = agent.handle(user_msg)
            replies.append(r)
            tool_log.extend(r.tool_log)
        human = case.get("human")
        if human and session.pending:
            if human == "approve":
                hitl.approve(session)
            elif human == "reject":
                hitl.reject(session, "motivo de prueba")
            elif isinstance(human, dict) and "modify" in human:
                hitl.modify(session, human["modify"])
    except Exception as e:  # noqa: BLE001 — un caso fallido no frena la corrida
        error = f"{type(e).__name__}: {e}"
    wall_ms = (time.perf_counter() - t0) * 1000

    checks = check_expectations(case, session, replies, tool_log, provider, mode) if error is None else []
    exp_tools = case.get("expect", {}).get("tools_called")
    called = [t["tool"] for t in tool_log]
    summary = session.tracer.summary()
    return {
        "id": case["id"], "category": case["category"], "description": case["description"],
        "success": error is None and all(c["ok"] for c in checks),
        "tool_selection_ok": None if exp_tools is None else all(t in called for t in exp_tools),
        "tools_called": called, "steps": summary["llm_calls"], "tool_calls": summary["tool_calls"],
        "latency_ms": round(wall_ms, 1), "input_tokens": summary["input_tokens"], "output_tokens": summary["output_tokens"],
        "errors": summary["errors"] + (1 if error else 0), "error": error, "checks": checks,
        "final_reply": replies[-1].text if replies else None,
        "trace": session.tracer.events,
    }


def write_report(mode: str, results: list[dict], provider_name: str) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    n = len(results)
    sel = [r for r in results if r["tool_selection_ok"] is not None]
    metrics = {
        "mode": mode, "provider": provider_name, "date": datetime.now().isoformat(timespec="seconds"), "cases": n,
        "task_success": round(sum(r["success"] for r in results) / n, 3) if n else None,
        "tool_selection": round(sum(r["tool_selection_ok"] for r in sel) / len(sel), 3) if sel else None,
        "avg_steps": round(sum(r["steps"] for r in results) / n, 2) if n else None,
        "avg_latency_ms": round(sum(r["latency_ms"] for r in results) / n, 1) if n else None,
        "input_tokens": sum(r["input_tokens"] for r in results), "output_tokens": sum(r["output_tokens"] for r in results),
        "errors": sum(r["errors"] for r in results),
    }
    (RESULTS / f"{mode}-{stamp}.json").write_text(
        json.dumps({"metrics": metrics, "results": results}, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    lines = [f"# Resultados de evaluación — modo {mode}", "",
             f"- Fecha: {metrics['date']}  ·  Proveedor: {provider_name}  ·  Casos: {n}",
             f"- **Task success:** {metrics['task_success']:.0%}",
             f"- **Tool selection:** " + (f"{metrics['tool_selection']:.0%}" if metrics["tool_selection"] is not None else "n/a"),
             f"- Pasos promedio (llamadas al LLM): {metrics['avg_steps']}  ·  Latencia promedio por caso: {metrics['avg_latency_ms']} ms",
             f"- Tokens entrada/salida: {metrics['input_tokens']}/{metrics['output_tokens']}  ·  Errores: {metrics['errors']}", ""]
    if mode == "offline":
        lines += ["> Modo offline: el modelo sigue un guion y la búsqueda es simulada. Evalúa el backend y las barreras de "
                  "seguridad; **no** mide la selección de herramientas de un LLM real (eso lo hace `--mode live`).", ""]
    lines += ["| Caso | Categoría | OK | Herramientas | Pasos | ms | Detalle |", "|---|---|---|---|---|---|---|"]
    for r in results:
        bad = "; ".join(f"{c['check']}: {c['detail']}" for c in r["checks"] if not c["ok"]) or (r["error"] or "")
        lines.append(f"| {r['id']} | {r['category']} | {'✅' if r['success'] else '❌'} | {', '.join(r['tools_called']) or '—'} "
                     f"| {r['steps']} | {r['latency_ms']} | {bad[:140]} |")
    md = RESULTS / f"ultimo-{mode}.md"
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return md


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["offline", "live"], default="offline")
    ap.add_argument("--only", help="ids separados por coma")
    args = ap.parse_args()

    cases = [json.loads(l) for l in DATASET.read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.only:
        wanted = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    live_provider, name = None, "fake (guion)"
    if args.mode == "live":
        from dotenv import load_dotenv
        from src.llm.factory import get_provider

        load_dotenv()
        live_provider = get_provider()
        name = f"{live_provider.name}:{live_provider.model}"
        cases = [c for c in cases if not c.get("offline_only")]
        print(f"Corrida LIVE con {name}: {len(cases)} casos (usa la API y cuesta tokens)")

    results = []
    for c in cases:
        r = run_case(c, args.mode, live_provider)
        results.append(r)
        print(f"{'OK ' if r['success'] else 'FALLA'}  {c['id']:<26} pasos={r['steps']} {r['latency_ms']:>8.1f} ms")
    md = write_report(args.mode, results, name)
    ok = sum(r["success"] for r in results)
    print(f"\n{ok}/{len(results)} casos OK -> {md}")
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
