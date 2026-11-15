"""Pruebas de la interfaz con Streamlit AppTest (sin red, sin clave)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture
def at(monkeypatch, tmp_path):
    monkeypatch.setenv("CASAS_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    return AppTest.from_file(APP, default_timeout=30).run()


def texts(elements):
    return [e.value for e in elements]


def test_ca01_first_open_no_profile_no_login(at):
    assert not at.exception
    body = " ".join(str(m.value) for m in at.markdown) + " ".join(texts(at.caption))
    assert "perfil" not in body.lower()
    assert any("Modo formulario" in e for e in texts(at.error))  # sin clave: modo local explícito (CA-11)
    assert not any("Generar recibo" in b.label for b in at.button)


def fill_case(at):
    """La ficha arranca sin elegir: nada legalmente relevante se asume por defecto."""
    at.selectbox(key="c_category").set_value("Personal para tareas generales")
    at.radio(key="c_retiro").set_value("Con retiro")
    at.radio(key="c_mode").set_value("Por hora")
    at.selectbox(key="c_jur").set_value("Ciudad Autónoma de Buenos Aires")
    at.number_input(key="c_weekly").set_value(20.0)
    return at.run()


def fill_budget(at):
    at = fill_case(at)
    at.number_input(key="i_hourly_rate").set_value(5000.0)
    at.number_input(key="i_planned").set_value(80.0)
    at.number_input(key="i_travel").set_value(12000.0)
    return at.run()


def test_ca02_budget_in_local_mode(at):
    at = fill_budget(at)
    assert not at.exception
    assert any("$ 400.000,00" in c for c in texts(at.caption))
    at.button(key="calc_budget").click().run()
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Remuneración estimada"] == "$ 400.000,00"
    assert metrics["Otros desembolsos"] == "$ 12.000,00"
    assert metrics["Cargas patronales conocidas"] == "pendiente"
    assert any("NO verificada" in w for w in texts(at.warning))


def test_inputs_survive_view_switch(at):
    at = fill_budget(at)
    at.radio(key="view_choice").set_value("Liquidar").run()
    at.radio(key="view_choice").set_value("Presupuestar").run()
    assert not at.exception
    assert at.number_input(key="i_hourly_rate").value == 5000.0
    assert at.number_input(key="i_planned").value == 80.0


def test_ca06_approval_invalidated_on_change(at):
    at = fill_case(at)
    at.radio(key="view_choice").set_value("Liquidar").run()
    at.number_input(key="i_hourly_rate").set_value(5000.0)
    at.number_input(key="i_actual").set_value(80.0).run()
    at.button(key="calc_payroll").click().run()
    approve = next(b for b in at.button if b.label.startswith("Aprobar valores"))
    approve.click().run()
    assert at.session_state.agent_session.approval is not None
    assert at.session_state.agent_session.approval["complete"] is False  # normativa no verificada ⇒ borrador
    at.number_input(key="i_actual").set_value(90.0).run()
    assert at.session_state.agent_session.approval is None


def calculated_payroll(at):
    at = fill_case(at)
    at.radio(key="view_choice").set_value("Liquidar").run()
    at.number_input(key="i_hourly_rate").set_value(5000.0)
    at.number_input(key="i_actual").set_value(80.0).run()
    at.button(key="calc_payroll").click().run()
    return at


def approve_buttons(at):
    return [b for b in at.button if b.label.startswith("Aprobar valores")]


def test_no_legal_defaults_and_calc_asks_for_the_case(at):
    s = at.session_state.agent_session
    assert s.case["task_category"] is None and s.case["jurisdiction"] is None
    assert s.case["with_retirement"] is None and s.case["payment_mode"] is None
    at.button(key="calc_budget").click().run()
    assert not at.exception and s.last_result is None
    assert any("Completá la ficha" in w for w in texts(at.warning))


def test_stale_result_cannot_be_approved(at):
    """Calcular con 80 h y cambiar a 120 h sin recalcular: no se puede aprobar el resultado viejo."""
    at = calculated_payroll(at)
    assert approve_buttons(at)
    at.number_input(key="i_actual").set_value(120.0).run()
    assert not at.exception
    assert any("ya no los reflejan" in w for w in texts(at.warning))
    assert not approve_buttons(at)
    assert at.session_state.agent_session.approval is None
    at.button(key="calc_payroll").click().run()  # recalcular rehabilita la aprobación con los importes nuevos
    approve_buttons(at)[0].click().run()
    assert "$ 600.000,00" in at.session_state.agent_session.approval["summary"]


def test_incomplete_case_or_other_period_after_calc_does_not_crash(at):
    at = calculated_payroll(at)
    at.number_input(key="c_weekly").set_value(None).run()
    assert not at.exception and not approve_buttons(at)
    at.number_input(key="c_weekly").set_value(20.0).run()
    at.button(key="calc_payroll").click().run()
    other = 3 if at.session_state.c_month != 3 else 4
    at.selectbox(key="c_month").set_value(other).run()
    assert not at.exception and not approve_buttons(at)


def test_declaring_no_seniority_and_no_zone_closes_those_lines(at):
    at = fill_case(at)
    at.radio(key="view_choice").set_value("Liquidar").run()
    at.number_input(key="i_hourly_rate").set_value(5000.0)
    at.number_input(key="i_actual").set_value(80.0)
    at.checkbox(key="i_no_seniority").check()
    at.checkbox(key="i_no_zone").check().run()
    at.button(key="calc_payroll").click().run()
    lines = {l.code: l.verification_status.value for l in at.session_state.agent_session.last_result.lines}
    assert lines["ANTIG"] == "no_aplica" and lines["ZONA"] == "no_aplica"


def test_values_set_by_the_agent_survive_reruns(at):
    """Un valor canónico puesto por el chat no se revierte al valor por defecto en el rerun siguiente."""
    s = at.session_state.agent_session
    s.case.update(task_category="Asistencia y cuidado de personas", jurisdiction="Río Negro")
    at.session_state.sync_from_agent = True
    at.run()
    at.run()
    assert not at.exception
    assert s.case["task_category"] == "Asistencia y cuidado de personas" and s.case["jurisdiction"] == "Río Negro"


def test_checkpoint_never_stores_or_restores_raw_personal_data(at, tmp_path):
    at.chat_input[0].set_value("mi CUIL es 27-12345678-9 y la clave fiscal: Secreta123").run()
    next(b for b in at.button if b.label == "Guardar sesión").click().run()
    saved = (tmp_path / "checkpoint.json").read_text(encoding="utf-8")
    assert "12345678" not in saved and "Secreta123" not in saved
    next(b for b in at.button if b.label == "Restaurar").click().run()
    history = " ".join(m["content"] for m in at.session_state.agent_session.history)
    assert "12345678" not in history and "Secreta123" not in history
    assert not any("Nada se guarda" in c for c in texts(at.sidebar.caption))


# ------------------------------------------------------------------ visor de rastros
def test_trace_viewer_lists_current_and_previous_sessions(monkeypatch, tmp_path):
    import json

    monkeypatch.setenv("CASAS_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    old = tmp_path / "traces" / ("a" * 12 + ".jsonl")
    old.parent.mkdir(parents=True)
    events = [
        {"ts": "2026-11-10T10:00:00.000", "session": "a" * 12, "event": "llm_call", "provider": "p", "model": "m",
         "latency_ms": 50.0, "usage": {"input_tokens": 10, "output_tokens": 5}, "tool_calls": ["research_rules"], "error": None},
        {"ts": "2026-11-10T10:00:01.000", "session": "a" * 12, "event": "tool_call", "tool": "research_rules",
         "arg_keys": [], "status": "ok", "latency_ms": 20.0},
        {"ts": "2026-11-10T10:00:02.000", "session": "a" * 12, "event": "error", "where": "turn", "error_type": "KeyError"},
    ]
    old.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")

    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("Rastro de actividad" in e.label for e in at.sidebar.expander)
    assert any("Todavía no hay actividad" in c for c in texts(at.sidebar.caption))  # sesión nueva: sin eventos

    at.sidebar.selectbox(key="trace_session").set_value("a" * 12).run()
    assert not at.exception
    metrics = {m.label: m.value for m in at.sidebar.metric}
    assert metrics == {"Llamadas al modelo": "1", "Herramientas": "1", "Errores": "1"}
    rows = at.sidebar.dataframe[0].value
    assert list(rows["evento"]) == ["llm_call", "tool_call", "error"]
    assert "turn · KeyError" in list(rows["detalle"])
