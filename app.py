"""Asistente de Cálculo para Sueldos de Trabajadores de Casas Particulares — app Streamlit de una sola página.

El caso y el chat viven en st.session_state y se pierden al cerrar, salvo que la persona
apriete «Guardar sesión». La normativa verificada (pública) y las trazas sin valores se
guardan solas en .data/. Pensada para uso local de una sola persona: no tiene autenticación.
"""
from __future__ import annotations

import json
import os
from datetime import date
from decimal import Decimal

import streamlit as st
from dotenv import load_dotenv

from pydantic import ValidationError

from src import catalog
from src.agent import Agent, AgentSession
from src.arca_guide import ARCA_PORTAL_URL, STEP_TITLES, ArcaStep, get_arca_next_step
from src.budget import estimate_monthly_cost, orientative_base
from src.calculator import calculate_payroll
from src.formatting import (
    GROUP_LABEL, LINE_STATUS_LABEL, MONTHS, RESEARCH_STATUS_LABEL, ars, copyable_summary, period_label, period_short,
)
from src.llm.base import LLMError
from src import hitl
from src.llm.factory import get_provider
from src.logging_setup import configure_logging, get_logger
from src.memory import store
from src.privacy import redact
from src.tracing import Tracer, describe_event
from src.research import research_rules
from src.schemas import CaseContext, Inputs, LineStatus, ResearchStatus

load_dotenv()
configure_logging()
log = get_logger("app")
st.set_page_config(page_title="Asistente de Cálculo para Sueldos de Trabajadores de Casas Particulares", page_icon="🏠", layout="wide")

# Mismas listas cerradas que usa el agente: lo que entiende el chat siempre existe en la ficha.
CATEGORIES = list(catalog.CATEGORIES)
JURISDICTIONS = list(catalog.JURISDICTIONS)
VIEWS = ["Presupuesto", "Liquidación", "Te acompaño en ARCA"]
VIEW_FROM_CHOICE = {"Presupuestar": "Presupuesto", "Liquidar": "Liquidación", "Completar en ARCA": "Te acompaño en ARCA"}

# Widget ↔ modelo
CTX_WIDGETS = {"task_category": "c_category", "jurisdiction": "c_jur", "weekly_hours": "c_weekly"}
INPUT_WIDGETS = {
    "hourly_rate": "i_hourly_rate", "monthly_salary": "i_monthly_salary", "planned_monthly_hours": "i_planned",
    "actual_monthly_hours": "i_actual", "overtime_50_hours": "i_ot50", "overtime_100_hours": "i_ot100",
    "travel_amount": "i_travel", "include_sac": "i_sac", "sac_best_semester_salary": "i_sac_best",
    "sac_days_worked_in_semester": "i_sac_days", "holidays_worked_hours": "i_holidays", "absence_notes": "i_absence",
    "no_seniority": "i_no_seniority", "no_unfavorable_zone": "i_no_zone",
}
BOOL_FIELDS = ("include_sac", "no_seniority", "no_unfavorable_zone")


# ------------------------------------------------------------------ estado
def init_state() -> None:
    ss = st.session_state
    if "agent_session" not in ss:
        # En modo demo la normativa es ficticia: nunca se persiste en el caché compartido.
        demo = (os.getenv("LLM_PROVIDER") or "").strip().lower() == "demo"
        sess = AgentSession(research_cache={} if demo else store.PersistentResearchCache())
        sess.tracer = Tracer(path=store.trace_path(sess.tracer.session_id))
        store.prune_traces(keep=sess.tracer.session_id)  # rastros viejos fuera, una vez por sesión
        log.info("sesión %s iniciada", sess.tracer.session_id)
        ss.agent_session = sess
        ss.chat_display = []  # (rol, texto, avisos, herramientas)
        ss.offline_reason = None
        ss.sync_from_agent = False
        today = date.today()
        ss.c_year, ss.c_month = today.year, today.month
        # Los datos que cambian el resultado legal arrancan sin elegir: nada se asume por defecto.
        ss.c_category, ss.c_retiro, ss.c_mode = None, None, None
        ss.c_weekly, ss.c_jur, ss.c_has_entry, ss.c_entry = None, None, False, None
        ss.view = VIEWS[0]
    if "provider" not in ss:
        try:
            ss.provider = get_provider()
            ss.offline_reason = None
        except LLMError as e:
            log.warning("sin proveedor de IA: %s", e)
            ss.provider = None
            ss.offline_reason = str(e)


def sync_widgets_from_agent() -> None:
    """Si el chat completó datos del caso, se reflejan en la ficha antes de dibujar los widgets."""
    ss, s = st.session_state, st.session_state.agent_session
    if not ss.sync_from_agent:
        return
    ss.sync_from_agent = False
    case = s.case
    # El agente solo guarda valores validados; igual se ignora lo que la ficha no pueda mostrar.
    y, _, m = str(case.get("period") or "").partition("-")
    if y.isdigit() and m.isdigit() and 2020 <= int(y) <= 2035 and 1 <= int(m) <= 12:
        ss.c_year, ss.c_month = int(y), int(m)
    if case.get("task_category") in CATEGORIES:
        ss.c_category = case["task_category"]
    if case.get("jurisdiction") in JURISDICTIONS:
        ss.c_jur = case["jurisdiction"]
    if case.get("with_retirement") is not None:
        ss.c_retiro = "Con retiro" if case["with_retirement"] else "Sin retiro"
    if case.get("payment_mode"):
        ss.c_mode = "Por hora" if case["payment_mode"] == "hourly" else "Mensual"
    if case.get("weekly_hours") is not None:
        ss.c_weekly = float(case["weekly_hours"])
    if case.get("entry_date"):
        ss.c_has_entry, ss.c_entry = True, date.fromisoformat(str(case["entry_date"]))
    for field, key in INPUT_WIDGETS.items():
        _set_input_widget(field, key, s.inputs.get(field))


def _set_input_widget(field: str, key: str, v) -> None:
    if v is None:
        return
    ss = st.session_state
    try:
        if field in BOOL_FIELDS:
            ss[key] = bool(v)
        elif field == "absence_notes":
            ss[key] = str(v)
        elif field == "sac_days_worked_in_semester":
            ss[key] = int(v)
        else:
            ss[key] = max(float(v), 0.0)
    except (TypeError, ValueError):
        pass  # un valor que la ficha no puede mostrar no debe romper la página


def restore_hidden_widgets() -> None:
    """Streamlit borra el estado de widgets no dibujados (p. ej. al cambiar de vista); se restaura desde la sesión."""
    ss, s = st.session_state, st.session_state.agent_session
    for field, key in INPUT_WIDGETS.items():
        if key not in ss:
            _set_input_widget(field, key, s.inputs.get(field))
    if "c_entry" not in ss and s.case.get("entry_date"):
        ss.c_entry = date.fromisoformat(str(s.case["entry_date"]))


def dec(v) -> Decimal | None:
    return None if v is None else Decimal(str(v))


def collect_case_from_widgets() -> None:
    ss, s = st.session_state, st.session_state.agent_session
    s.case.update({
        "period": f"{ss.c_year:04d}-{ss.c_month:02d}",
        "task_category": ss.c_category,
        "with_retirement": None if ss.c_retiro is None else ss.c_retiro == "Con retiro",
        "payment_mode": None if ss.c_mode is None else ("hourly" if ss.c_mode == "Por hora" else "monthly"),
        "weekly_hours": dec(ss.c_weekly),
        "jurisdiction": ss.c_jur,
        "entry_date": ss.c_entry.isoformat() if ss.c_has_entry and ss.c_entry else None,
    })
    for field, key in INPUT_WIDGETS.items():
        if key not in ss:
            continue
        v = ss[key]
        if field in BOOL_FIELDS:
            s.inputs[field] = bool(v)
        elif field == "absence_notes":
            s.inputs[field] = redact(v)[0] if v else None  # texto libre: se guarda ya sin datos personales
        elif field == "sac_days_worked_in_semester":
            s.inputs[field] = int(v) if v is not None else None
        elif field in ("overtime_50_hours", "overtime_100_hours", "holidays_worked_hours"):
            s.inputs[field] = dec(v) if v is not None else Decimal("0")
        else:
            s.inputs[field] = dec(v)


def current_context() -> CaseContext | None:
    try:
        return st.session_state.agent_session.context()
    except Exception:  # noqa: BLE001 — ficha incompleta
        return None


def check_approval() -> None:
    """CA-06: si cambió algún dato desde la aprobación, se invalida."""
    ss = st.session_state
    s = ss.agent_session
    if not s.approval and not (s.pending and s.pending.status == "pending"):
        return
    sig = s.approval["signature"] if s.approval else (s.pending.signature if s.pending else None)
    current = s.current_signature()  # misma firma que usan el cálculo y la propuesta
    if current is None or current != sig:
        s.invalidate_approval()
        st.toast("Cambiaron los datos: la aprobación o propuesta anterior quedó sin efecto.", icon="⚠️")


# ------------------------------------------------------------------ acciones
def run_research(ctx: CaseContext, force: bool = False):
    ss = st.session_state
    if ss.provider is None:
        st.error("Sin conexión con el proveedor de IA: no se puede verificar normativa. "
                 "Podés calcular en modo formulario con normativa NO verificada.")
        return None
    cached = ctx.cache_key() in ss.agent_session.research_cache
    with st.status(f"Verificando normas de {period_short(ctx.period)}…", expanded=False) as status:
        res = research_rules(ctx, ss.provider, ss.agent_session.research_cache, force=force,
                             tracer=ss.agent_session.tracer)
        ss.agent_session.last_research = res
        label = "reutilizada de esta sesión" if cached and not force else "búsqueda web realizada"
        status.update(label=f"Normativa {period_short(ctx.period)}: {RESEARCH_STATUS_LABEL[res.status]} ({label})",
                      state="complete" if res.status == ResearchStatus.VERIFICADO else "error")
    return res


def run_calc(mode: str) -> None:
    ss = st.session_state
    ctx = current_context()
    if ctx is None:
        st.warning("Completá la ficha del caso (categoría, retiro, modalidad, horas semanales y jurisdicción).")
        return
    try:
        inputs = ss.agent_session.inputs_model()
    except ValidationError as e:
        st.error("Hay un dato inválido en el formulario: " + "; ".join(x["msg"] for x in e.errors()))
        return
    res = ss.agent_session.research_cache.get(ctx.cache_key()) or run_research(ctx)
    ss.agent_session.last_research = res
    ss.agent_session.invalidate_approval()
    facts = res.facts if res else []
    result = estimate_monthly_cost(ctx, inputs, facts) if mode == "budget" else calculate_payroll(ctx, inputs, facts)
    if res is None:
        result.alerts.insert(0, "Modo formulario: normativa NO verificada. Ningún importe normativo fue validado.")
    ss.agent_session.set_result(result, mode)


def send_chat(text: str) -> None:
    ss = st.session_state
    # En pantalla (y en un eventual «Guardar sesión») queda el texto ya redactado, nunca el original.
    ss.chat_display.append(("user", redact(text)[0], [], []))
    if ss.provider is None:
        ss.chat_display.append(("assistant", f"El chat no está disponible: {ss.offline_reason}. "
                                "Podés usar los formularios en modo local (normativa no verificada).", [], []))
        return
    agent = Agent(ss.provider, ss.agent_session)
    try:
        with st.spinner("Pensando…"):
            reply = agent.handle(text)
    except LLMError as e:
        ss.chat_display.append(("assistant", f"No pude comunicarme con el proveedor de IA ({e}). "
                                "No se verificó normativa ni se simuló una respuesta.", [], []))
        return
    except Exception as e:  # noqa: BLE001 — un error interno no debe tirar la página ni el chat
        ss.chat_display.append(("assistant", f"Hubo un error interno al procesar tu mensaje ({type(e).__name__}). "
                                "No se modificó el caso; podés volver a intentarlo.", [], []))
        return
    ss.chat_display.append(("assistant", reply.text, reply.warnings, reply.tool_log))
    ss.sync_from_agent = True


# ------------------------------------------------------------------ vistas
def save_session_checkpoint() -> None:
    ss, s = st.session_state, st.session_state.agent_session
    store.save_checkpoint({
        "case": {k: (str(v) if v is not None else None) for k, v in s.case.items()},
        "inputs": {k: (str(v) if v is not None else None) for k, v in s.inputs.items() if k != "additional_items"},
        "arca_step": s.arca_step.value,
        "approval": s.approval,
        "chat": [{"role": r, "text": t} for r, t, _w, _tl in ss.chat_display],
    })


def restore_session_checkpoint() -> None:
    ss, s = st.session_state, st.session_state.agent_session
    cp = store.load_checkpoint()
    if not cp:
        return
    case = dict(cp.get("case") or {})
    if case.get("weekly_hours"):
        case["weekly_hours"] = Decimal(case["weekly_hours"])
    if case.get("with_retirement") is not None:
        case["with_retirement"] = str(case["with_retirement"]) == "True"
    s.case = case
    inputs = Inputs.model_validate({k: v for k, v in (cp.get("inputs") or {}).items() if v is not None})
    s.inputs = {k: v for k, v in inputs.model_dump().items() if k != "additional_items" and v is not None}
    s.arca_step = ArcaStep(cp.get("arca_step", "start"))
    s.approval = cp.get("approval")
    s.approved_summary = s.approval["summary"] if s.approval else None
    s.pending = None
    ss.chat_display = [(m["role"], m["text"], [], []) for m in cp.get("chat", [])]
    s.history = [{"role": m["role"], "content": m["text"]} for m in cp.get("chat", [])]
    ss.sync_from_agent = True
    st.toast(f"Sesión restaurada ({cp.get('saved_at', '')}). Volvé a calcular para usar la normativa vigente.", icon="♻️")


def render_sidebar() -> None:
    ss = st.session_state
    with st.sidebar:
        st.header("Normativa consultada")
        ctx = current_context()
        res = ss.agent_session.research_cache.get(ctx.cache_key()) if ctx else None
        if ctx is None:
            st.caption("Completá la ficha del caso para consultar normativa.")
        elif res is None:
            st.info(f"Todavía no se consultaron fuentes para {period_short(ctx.period)}.")
        else:
            st.subheader(f"Fuentes consultadas para {period_short(res.period)}")
            st.markdown(f"**Estado:** {RESEARCH_STATUS_LABEL[res.status]}  \n**Consulta:** {res.checked_at.replace('T', ' ')}")
            for w in res.warnings:
                st.warning(w)
            official = [s for s in res.sources if s.official]
            for s in official:
                st.markdown(f"- [{s.title or s.url}]({s.url})")
            others = [s for s in res.sources if not s.official]
            if others:
                with st.expander(f"Fuentes no oficiales descartadas ({len(others)})"):
                    for s in others:
                        st.caption(s.url)
            if res.facts:
                with st.expander(f"Datos verificados ({len(res.facts)})"):
                    for f in res.facts:
                        st.caption(f"{f.concept.value}: {f.value} {f.unit} · vigencia {f.effective_from}–{f.effective_to or '…'} · [fuente]({f.source_url})")
            if res.rejected:
                with st.expander(f"Datos descartados ({len(res.rejected)})"):
                    for r in res.rejected:
                        st.caption(f"{r['concept']}: {r['reason']}")
        cols = st.columns(2)
        if cols[0].button("Actualizar normativa", disabled=ctx is None or ss.provider is None, use_container_width=True):
            run_research(ctx, force=True)
            st.rerun()
        if cols[1].button("Nueva consulta", use_container_width=True):
            for k in list(ss.keys()):
                del ss[k]
            st.rerun()
        st.divider()
        with st.expander("💾 Persistencia (opcional)"):
            st.caption("Normativa verificada: se guarda sola (datos públicos, vence a las 24 h). "
                       "Tu caso, datos y chat solo se guardan si apretás «Guardar sesión».")
            c = st.columns(2)
            if c[0].button("Guardar sesión", use_container_width=True):
                save_session_checkpoint()
                st.toast("Sesión guardada en .data/checkpoint.json", icon="💾")
            has_cp = store.load_checkpoint() is not None
            if c[1].button("Restaurar", disabled=not has_cp, use_container_width=True):
                restore_session_checkpoint()
                st.rerun()
            if has_cp and st.button("Borrar sesión guardada", use_container_width=True):
                store.delete_checkpoint()
                st.rerun()
        render_trace_viewer()
        if ss.provider is None:
            st.error(f"Modo local: {ss.offline_reason}")
        else:
            st.caption(f"Proveedor de IA: {ss.provider.name} · modelo {ss.provider.model}")
            if ss.provider.name == "demo":
                st.warning("MODO DEMO: normativa y «IA» simuladas, valores ficticios. No es una verificación real.")
        st.caption("Tu caso y el chat se pierden al cerrar, salvo que aprietes «Guardar sesión». "
                   "La sesión guardada es un único archivo local, visible para quien use esta misma instalación.")


TRACE_ROWS_SHOWN = 200


def render_trace_viewer() -> None:
    """Rastro de actividad: qué hizo el agente (herramientas, llamadas al modelo, búsquedas, fallas).
    No contiene importes ni texto de la persona; ver src/tracing.py."""
    ss = st.session_state
    current = ss.agent_session.tracer
    with st.expander("🔍 Rastro de actividad"):
        ids = [current.session_id] + [i for i in store.list_traces() if i != current.session_id]
        chosen = st.selectbox("Sesión", ids, key="trace_session",
                              format_func=lambda i: "Esta sesión" if i == current.session_id else f"Anterior {i}")
        events = current.events if chosen == current.session_id else store.read_trace(chosen)
        if not events:
            st.caption("Todavía no hay actividad registrada.")
            return
        s = Tracer(events=list(events)).summary()
        a, b, c = st.columns(3)
        a.metric("Llamadas al modelo", s["llm_calls"])
        b.metric("Herramientas", s["tool_calls"])
        c.metric("Errores", s["errors"])
        st.caption(f"Tokens entrada/salida: {s['input_tokens']}/{s['output_tokens']} · "
                   f"latencia acumulada {s['latency_ms_total'] / 1000:.1f} s")
        rows = [{"hora": str(e.get("ts", ""))[11:23], "evento": e.get("event"), "detalle": describe_event(e)}
                for e in events[-TRACE_ROWS_SHOWN:]]
        st.dataframe(rows, hide_index=True, use_container_width=True)
        if len(events) > TRACE_ROWS_SHOWN:
            st.caption(f"Se muestran los últimos {TRACE_ROWS_SHOWN} de {len(events)} eventos.")
        st.download_button("Descargar rastro (.jsonl)", "\n".join(json.dumps(e, ensure_ascii=False) for e in events),
                           file_name=f"rastro-{chosen}.jsonl", mime="application/x-ndjson", use_container_width=True)
        st.caption("Sin importes ni texto de la persona. Los rastros se borran solos a los "
                   f"{store.TRACE_RETENTION_DAYS} días.")


def render_case_card() -> None:
    ss = st.session_state
    with st.expander("Ficha del caso (temporal, sin nombre ni CUIL)", expanded=True):
        c = st.columns([1, 1, 2, 1, 1])
        c[0].selectbox("Mes de la prestación", range(1, 13), key="c_month", format_func=lambda m: MONTHS[m - 1].capitalize())
        c[1].number_input("Año", min_value=2020, max_value=2035, step=1, key="c_year")
        c[2].selectbox("Categoría", CATEGORIES, index=None, placeholder="Elegí la categoría", key="c_category")
        c[3].radio("Retiro", ["Con retiro", "Sin retiro"], index=None, key="c_retiro")
        c[4].radio("Modalidad", ["Por hora", "Mensual"], index=None, key="c_mode")
        c = st.columns([1, 2, 1, 1])
        c[0].number_input("Horas semanales pactadas", min_value=0.5, max_value=168.0, step=0.5, value=None, key="c_weekly",
                          help="Definen el tramo de aportes y contribuciones (no son las horas del mes).")
        c[1].selectbox("Jurisdicción de prestación", JURISDICTIONS, index=None, placeholder="Elegí la provincia o CABA", key="c_jur")
        c[2].checkbox("Informar fecha de ingreso", key="c_has_entry", help="Necesaria para la antigüedad.")
        if ss.c_has_entry:
            c[3].date_input("Fecha de ingreso", key="c_entry", format="DD/MM/YYYY",
                            min_value=date(1970, 1, 1), max_value=date(2035, 12, 31))
        st.caption(f"Período a liquidar: **{period_label(f'{ss.c_year:04d}-{ss.c_month:02d}')}** "
                   "(mes del trabajo, no el de pago).")


def amount_inputs(mode: str) -> None:
    ss = st.session_state
    hourly = ss.c_mode != "Mensual"
    c = st.columns(3)
    if hourly:
        c[0].number_input("Valor por hora pactado ($)", min_value=0.0, step=100.0, value=None, key="i_hourly_rate")
    else:
        c[0].number_input("Salario mensual pactado ($)", min_value=0.0, step=1000.0, value=None, key="i_monthly_salary")
    if mode == "budget":
        c[1].number_input("Horas previstas en el mes", min_value=0.0, step=1.0, value=None, key="i_planned")
    else:
        c[1].number_input("Horas ordinarias reales del mes", min_value=0.0, step=1.0, value=None, key="i_actual")
    c[2].number_input("Viáticos / reintegros ($)", min_value=0.0, step=100.0, value=None, key="i_travel",
                      help="Se muestran aparte del básico hasta verificar su tratamiento.")
    c = st.columns(2)
    c[0].checkbox("No corresponde antigüedad (menos de un año)", key="i_no_seniority", disabled=bool(ss.c_has_entry),
                  help="Si no lo marcás ni informás la fecha de ingreso, la antigüedad queda pendiente y el neto no se calcula.")
    c[1].checkbox("No corresponde zona desfavorable", key="i_no_zone",
                  help="Se aplica solo si ninguna fuente oficial indica un porcentaje para la jurisdicción.")


def render_result(mode: str) -> None:
    ss = st.session_state
    result = ss.agent_session.last_result
    if result is None or ss.agent_session.last_mode != mode:
        return
    ctx = current_context()
    if ctx is None:
        st.info("La ficha del caso quedó incompleta: completala y volvé a calcular.")
        return
    if result.period != ctx.period:
        st.info("Cambiaste el período: volvé a calcular para usar la normativa de ese mes.")
        return
    if not ss.agent_session.result_is_current():
        st.warning("Cambiaste datos después del último cálculo: estos importes ya no los reflejan. "
                   "Apretá «Calcular» para actualizarlos.")
    for a in result.alerts:
        (st.warning if "parcial" in a.lower() or "debajo" in a.lower() or "NO verificada" in a else st.info)(a)
    m = st.columns(4)
    m[0].metric("Remuneración" + (" estimada" if mode == "budget" else ""), ars(result.gross_remuneration))
    m[1].metric("Otros desembolsos", ars(result.other_disbursements))
    m[2].metric("Cargas patronales conocidas", ars(result.employer_charges))
    m[3].metric("Costo total " + ("parcial / pendiente de verificar" if result.partial else "estimado"), ars(result.total_employer_cost))
    if mode == "payroll":
        st.caption(f"Neto estimado al trabajador: {ars(result.net_to_worker)} · descuentos: {ars(result.worker_deductions)} "
                   "(los aportes no se suman al neto).")
    rows = [{
        "Concepto": l.label, "Tipo": GROUP_LABEL[l.group], "Importe": ars(l.amount),
        "Estado": LINE_STATUS_LABEL[l.verification_status], "Base / regla": l.calculation_explanation,
        "Fuente": l.evidence_urls[0] if l.evidence_urls else "",
    } for l in result.lines]
    st.dataframe(rows, use_container_width=True, hide_index=True,
                 column_config={"Fuente": st.column_config.LinkColumn("Fuente"), "Base / regla": st.column_config.TextColumn(width="large")})


def render_budget() -> None:
    st.subheader("Planificar el costo mensual")
    amount_inputs("budget")
    inputs = st.session_state.agent_session.inputs_model()
    base = orientative_base(inputs)
    if base is not None:
        st.caption(f"Base orientativa (antes de mínimos y otros conceptos): **{ars(base)}**")
    buttons("budget")
    render_result("budget")


def render_payroll() -> None:
    ss = st.session_state
    st.subheader("Liquidar el sueldo del mes")
    amount_inputs("payroll")
    with st.expander("Horas extra, SAC y situaciones especiales"):
        c = st.columns(3)
        c[0].number_input("Horas extra al 50 %", min_value=0.0, step=1.0, key="i_ot50")
        c[1].number_input("Horas extra al 100 %", min_value=0.0, step=1.0, key="i_ot100")
        c[2].number_input("Horas trabajadas en feriados", min_value=0.0, step=1.0, key="i_holidays")
        c = st.columns(3)
        c[0].checkbox("Incluir SAC / aguinaldo", key="i_sac")
        c[1].number_input("Mejor remuneración mensual del semestre ($)", min_value=0.0, value=None, key="i_sac_best")
        c[2].number_input("Días trabajados en el semestre", min_value=0, max_value=184, value=None, key="i_sac_days")
        st.text_input("Ausencias, licencias u otros hechos (sin datos personales)", key="i_absence")
    buttons("payroll")
    render_result("payroll")
    result = ss.agent_session.last_result
    if result is None or ss.agent_session.last_mode != "payroll":
        return
    ctx = current_context()
    s = ss.agent_session
    if ctx is None or result.period != ctx.period or not s.result_is_current():
        return  # resultado desactualizado: no se puede aprobar ni copiar hasta recalcular
    st.divider()
    if s.approval:
        if s.approval["complete"]:
            st.success("Valores aprobados para cargar en ARCA.")
        else:
            st.warning("BORRADOR NO VALIDADO: hay componentes esenciales pendientes o en conflicto.")
    elif s.pending and s.pending.status == "pending":
        st.info("Hay una propuesta pendiente de tu decisión (ver más arriba).")
    elif st.button("Aprobar valores para cargar en ARCA", type="primary"):
        # Clic humano directo: se propone y se aprueba en el mismo gesto.
        try:
            hitl.propose_approval(s)
            hitl.approve(s)
        except (hitl.HitlError, ValidationError) as e:
            st.error(f"No se pudo aprobar: {e}")
        else:
            st.rerun()
    summary = s.approval["summary"] if s.approval else copyable_summary(ctx, s.inputs_model(), result, approved=False)
    st.markdown("**Resumen copiable** (usá el ícono de copiar):")
    st.code(summary, language=None)


def buttons(mode: str) -> None:
    ss = st.session_state
    c = st.columns([1, 1, 3])
    ctx = current_context()
    if c[0].button("Buscar fuentes del mes", key=f"src_{mode}", disabled=ctx is None or ss.provider is None):
        run_research(ctx)
    if c[1].button("Calcular", key=f"calc_{mode}", type="primary"):
        run_calc(mode)


def render_arca() -> None:
    ss = st.session_state
    s = ss.agent_session
    left, right = st.columns([2, 3])
    with left:
        st.subheader("Resumen aprobado")
        if s.approval:
            if not s.approval["complete"]:
                st.warning("Es un BORRADOR NO VALIDADO: verificá las partidas pendientes antes de generar.")
            st.code(s.approval["summary"], language=None)
        else:
            st.info("Todavía no aprobaste valores en la pestaña Liquidación. Podés conversar igual, pero no cargues importes sin revisar.")
        st.link_button("Abrir portal oficial de Casas Particulares", ARCA_PORTAL_URL, type="primary")
        st.caption("El ingreso con Clave Fiscal se hace solo en ARCA. Las etiquetas y pasos del portal pueden cambiar.")
    with right:
        st.subheader(f"Paso actual: {STEP_TITLES[s.arca_step]}")
        step = get_arca_next_step(s.arca_step, None, s.approved_summary)
        st.markdown(
            f"**Dónde estás:** {step['where']}  \n**Qué significa:** {step['meaning']}  \n"
            f"**Qué cargar:** {step['what_to_load']}  \n**Qué verificar:** {step['what_to_verify']}  \n"
            f"**Próxima acción:** {step['next_action']}"
        )
        if step.get("note"):
            st.caption(step["note"])
        if step.get("warning"):
            st.warning(step["warning"])
        st.selectbox("¿En qué pantalla estás?", list(ArcaStep), index=list(ArcaStep).index(s.arca_step),
                     format_func=lambda x: STEP_TITLES[x], key="arca_step_select", on_change=_set_step)


def _set_step() -> None:
    st.session_state.agent_session.arca_step = st.session_state.arca_step_select


def render_pending_action() -> None:
    """HITL: acción propuesta por el agente, pausada hasta que la persona decida."""
    s = st.session_state.agent_session
    view = hitl.pending_view(s)
    if view is None:
        return
    with st.container(border=True):
        st.subheader("⏸️ Acción propuesta por el asistente — esperando tu decisión")
        st.write("Aprobar los valores de esta liquidación para cargarlos en ARCA.")
        if not view["complete"]:
            st.warning("BORRADOR NO VALIDADO: hay componentes esenciales pendientes o en conflicto.")
        st.code(view["summary"], language=None)
        c = st.columns(3)
        if c[0].button("✅ Aprobar", key="hitl_approve", type="primary"):
            try:
                hitl.approve(s)
            except hitl.HitlError as e:
                st.error(str(e))
            st.rerun()
        with c[1].popover("✏️ Modificar"):
            ov = {}
            if s.case.get("payment_mode") == "monthly":
                ov["monthly_salary"] = st.number_input("Salario mensual ($)", min_value=0.0, value=_f(s.inputs.get("monthly_salary")), key="hm_salary")
            else:
                ov["hourly_rate"] = st.number_input("Valor por hora ($)", min_value=0.0, value=_f(s.inputs.get("hourly_rate")), key="hm_rate")
            ov["actual_monthly_hours"] = st.number_input("Horas reales", min_value=0.0, value=_f(s.inputs.get("actual_monthly_hours")), key="hm_hours")
            ov["travel_amount"] = st.number_input("Viáticos ($)", min_value=0.0, value=_f(s.inputs.get("travel_amount")), key="hm_travel")
            if st.button("Recalcular y volver a proponer", key="hitl_modify"):
                try:
                    hitl.modify(s, ov)
                    st.session_state.sync_from_agent = True
                except hitl.HitlError as e:
                    st.error(str(e))
                st.rerun()
        with c[2].popover("❌ Rechazar"):
            reason = st.text_input("Motivo (opcional)", key="hitl_reason")
            if st.button("Confirmar rechazo", key="hitl_reject"):
                hitl.reject(s, reason or None)
                st.rerun()


def _f(v) -> float | None:
    return None if v is None else float(v)


def render_chat() -> None:
    ss = st.session_state
    st.divider()
    st.subheader("Chat con el asistente")
    st.checkbox("Acepto enviar datos económicos (importes, horas) al proveedor de IA",
                key="economic_consent",
                help="Sin esta casilla, los importes y horas del formulario no se envían y el chat no puede calcular. "
                     "CUIT/CUIL, DNI, mails, teléfonos y claves con formato reconocible se ocultan antes de enviar; "
                     "un nombre o domicilio escrito sin indicarlo puede no detectarse: no los escribas.")
    ss.agent_session.economic_consent = bool(ss.get("economic_consent"))
    for role, text, warns, tools in ss.chat_display:
        with st.chat_message(role):
            st.markdown(text)
            for w in warns:
                st.warning(w)
            if tools:
                with st.expander(f"Herramientas usadas ({len(tools)})"):
                    for t in tools:
                        st.caption(f"{t['tool']} → {str(t['result'].get('status', 'ok'))}")
    prompt = st.chat_input("Escribí tu consulta (por ejemplo: «Estoy en Adicionales y Descuentos»)")
    if prompt:
        send_chat(prompt)
        st.rerun()


# ------------------------------------------------------------------ main
def main() -> None:
    init_state()
    sync_widgets_from_agent()
    restore_hidden_widgets()
    ss = st.session_state

    st.title("🏠 Asistente de Cálculo para Sueldos de Trabajadores de Casas Particulares")
    st.caption("Calcula, explica y te acompaña mientras cargás el recibo en ARCA. No entra a ARCA ni opera por vos.")
    st.info("Aviso: los mensajes del chat y los datos del caso (sin datos personales) se envían a un proveedor externo de IA. "
            "No ingreses nombres, CUIT/CUIL, domicilios ni tu Clave Fiscal.", icon="🔒")
    if ss.provider is None:
        st.error(f"Chat y verificación normativa no disponibles ({ss.offline_reason}). Modo formulario con normativa NO verificada.")

    choice = st.radio("¿Qué querés hacer hoy?", list(VIEW_FROM_CHOICE), horizontal=True,
                      index=VIEWS.index(ss.view), key="view_choice")
    ss.view = VIEW_FROM_CHOICE[choice]
    render_case_card()
    collect_case_from_widgets()
    check_approval()
    render_sidebar()

    render_pending_action()
    tab = ss.view
    if tab == "Presupuesto":
        render_budget()
    elif tab == "Liquidación":
        render_payroll()
    else:
        render_arca()
    render_chat()


main()
