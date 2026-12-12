from decimal import Decimal

import pytest

from src import hitl
from src.agent import Agent, AgentSession
from src.llm.base import ChatTurn, ToolCall, WebSearchOutcome
from src.llm.fake_provider import FakeProvider

from .helpers import OFFICIAL

FACTS = [{"concept": "min_hourly_rate", "value": "4400", "unit": "ARS/h", "effective_from": "2026-11",
          "effective_to": "2026-11", "source_title": "x", "source_url": OFFICIAL}]
CALC_ARGS = {"context": {"period": "2026-11", "task_category": "tareas generales", "with_retirement": True,
                         "payment_mode": "hourly", "weekly_hours": 20, "jurisdiction": "CABA"},
             "inputs": {"hourly_rate": "5000", "actual_monthly_hours": 80}}


def make(chat_script):
    p = FakeProvider(search=WebSearchOutcome(True, "informe: mínimo $ 4.400 por hora", [OFFICIAL]), extraction={"facts": FACTS}, chat_script=chat_script)
    return Agent(p, AgentSession(economic_consent=True)), p


def calculated_session():
    a, _ = make([])
    a.execute_tool("calculate_payroll", CALC_ARGS)
    return a, a.s


def test_agent_can_only_propose_never_approve():
    a, p = make([
        ChatTurn("", [ToolCall("1", "calculate_payroll", CALC_ARGS)]),
        ChatTurn("", [ToolCall("2", "propose_arca_summary", {})]),
        ChatTurn("Dejé la propuesta pendiente: revisala y decidí."),
    ])
    reply = a.handle("Liquidá noviembre")
    assert [t["tool"] for t in reply.tool_log] == ["calculate_payroll", "propose_arca_summary"]
    assert reply.tool_log[1]["result"]["status"] == "pending_human_approval"
    assert a.s.pending.status == "pending"
    assert a.s.approval is None and a.s.approved_summary is None  # nada se aprobó


def test_propose_requires_calculation_first():
    a, _ = make([])
    out = a.execute_tool("propose_arca_summary", {})
    assert out["status"] == "cannot_propose" and a.s.pending is None


def test_approve_flow_and_agent_notified():
    a, s = calculated_session()
    a.execute_tool("propose_arca_summary", {})
    hitl.approve(s)
    assert s.approval and s.approved_summary and s.pending.status == "approved"
    assert s.approval["complete"] is True  # base y mínimo verificados
    assert s.history[-1]["content"].endswith("APROBADA]")


def test_unverified_minimum_makes_draft_not_validated():
    p = FakeProvider(search=WebSearchOutcome(True, "informe: mínimo $ 4.400 por hora", [OFFICIAL]), extraction={"facts": []})
    a = Agent(p, AgentSession(economic_consent=True))
    a.execute_tool("calculate_payroll", CALC_ARGS)
    a.execute_tool("propose_arca_summary", {})
    assert a.s.pending.complete is False
    hitl.approve(a.s)
    assert a.s.approval["complete"] is False and "BORRADOR NO VALIDADO" in a.s.approval["summary"]
    assert "APROBADA como BORRADOR NO VALIDADO" in a.s.history[-1]["content"]


def test_reject_clears_and_informs_agent():
    a, s = calculated_session()
    a.execute_tool("propose_arca_summary", {})
    hitl.reject(s, "las horas están mal")
    assert s.pending.status == "rejected" and s.approval is None
    assert "RECHAZADA" in s.history[-1]["content"] and "las horas están mal" in s.history[-1]["content"]


def test_modify_recalculates_and_creates_new_pending():
    a, s = calculated_session()
    a.execute_tool("propose_arca_summary", {})
    first = s.pending
    new = hitl.modify(s, {"actual_monthly_hours": "90"})
    assert first.status == "modified" and new is s.pending and new.status == "pending"
    assert s.last_result.gross_remuneration == Decimal("450000.00")
    hitl.approve(s)
    assert "450.000,00" in s.approval["summary"]


def test_modify_rejects_non_editable_fields():
    a, s = calculated_session()
    a.execute_tool("propose_arca_summary", {})
    with pytest.raises(hitl.HitlError):
        hitl.modify(s, {"weekly_hours": "1"})


def test_data_change_blocks_approval():
    a, s = calculated_session()
    a.execute_tool("propose_arca_summary", {})
    s.inputs["actual_monthly_hours"] = Decimal("99")  # el dato cambió sin pasar por la propuesta
    with pytest.raises(hitl.HitlError):
        hitl.approve(s)
    assert s.approval is None


def test_recalculation_discards_old_pending():
    a, s = calculated_session()
    a.execute_tool("propose_arca_summary", {})
    a.execute_tool("calculate_payroll", {"inputs": {"actual_monthly_hours": 70}})
    assert s.pending.status == "rejected"


def test_stale_result_cannot_be_proposed():
    """Los importes del resumen salen del último cálculo: si los datos cambiaron, hay que recalcular."""
    a, s = calculated_session()
    s.inputs["actual_monthly_hours"] = Decimal("120")
    with pytest.raises(hitl.HitlError, match="volvé a calcular"):
        hitl.propose_approval(s)
    assert a.execute_tool("propose_arca_summary", {})["status"] == "cannot_propose"
    a.execute_tool("calculate_payroll", {})
    assert "$ 600.000,00" in hitl.propose_approval(s).summary


def test_reject_reason_is_redacted_before_reaching_history():
    a, s = calculated_session()
    a.execute_tool("propose_arca_summary", {})
    hitl.reject(s, "el CUIL 27-12345678-9 está mal")
    assert "12345678" not in s.history[-1]["content"]


def test_firma_no_distingue_decimales_equivalentes():
    """Regresión: el chat propone con 5000 y la ficha normaliza a 5000.0; la propuesta no debe invalidarse."""
    from decimal import Decimal

    from src.approval import approval_signature
    from src.schemas import CaseContext, Inputs

    ctx = CaseContext(period="2026-11", task_category="Personal para tareas generales", with_retirement=True,
                      payment_mode="hourly", weekly_hours=Decimal("20"), jurisdiction="Ciudad Autónoma de Buenos Aires")
    ctx2 = ctx.model_copy(update={"weekly_hours": Decimal("20.0")})
    a = Inputs(hourly_rate=Decimal("5000"), actual_monthly_hours=Decimal("80"))
    b = Inputs(hourly_rate=Decimal("5000.0"), actual_monthly_hours=Decimal("80.0"))
    assert approval_signature(ctx, a, []) == approval_signature(ctx2, b, [])
    c = Inputs(hourly_rate=Decimal("5001"), actual_monthly_hours=Decimal("80"))
    assert approval_signature(ctx, a, []) != approval_signature(ctx, c, [])
