"""Human-in-the-Loop: acciones propuestas por el agente que quedan PAUSADAS hasta que
la persona las apruebe, las modifique o las rechace.

La acción gobernada es «aprobar valores para cargar en ARCA»: es la que habilita el
resumen que la persona usará para completar el recibo. El agente solo puede PROPONERLA;
la aprobación la ejecuta únicamente la interfaz tras un clic humano.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from .approval import approval_signature
from .budget import estimate_monthly_cost  # noqa: F401  (re-export para tests)
from .calculator import calculate_payroll
from .formatting import copyable_summary
from .privacy import redact
from .schemas import Inputs, PayrollResult

KIND_APPROVE_VALUES = "approve_values_for_arca"

# Campos que la persona puede corregir al "Modificar" antes de aprobar
EDITABLE_INPUTS = ("hourly_rate", "monthly_salary", "actual_monthly_hours", "travel_amount",
                   "overtime_50_hours", "overtime_100_hours")


@dataclass
class PendingAction:
    kind: str
    summary: str  # texto que se mostraría/copiaría si se aprueba
    complete: bool  # False = borrador no validado
    signature: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    status: str = "pending"  # pending | approved | rejected | modified
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    note: str | None = None


class HitlError(RuntimeError):
    pass


def _facts(session) -> list:
    res = session.last_research
    return res.facts if res else []


def propose_approval(session) -> PendingAction:
    """Crea la acción pendiente a partir de la última liquidación. No aprueba nada."""
    if session.last_result is None or session.last_mode != "payroll":
        raise HitlError("Primero hay que calcular la liquidación (modo liquidación).")
    ctx, inputs = session.context(), session.inputs_model()
    if session.last_result.period != ctx.period:
        raise HitlError("La liquidación calculada es de otro período; volvé a calcular.")
    if not session.result_is_current():
        # Los importes del resumen salen de last_result: si los datos cambiaron, ya no los representan.
        raise HitlError("Los datos cambiaron desde el último cálculo; volvé a calcular antes de aprobar.")
    complete = session.last_result.can_be_complete
    summary = copyable_summary(ctx, inputs, session.last_result, approved=False)
    action = PendingAction(
        kind=KIND_APPROVE_VALUES, summary=summary, complete=complete,
        signature=approval_signature(ctx, inputs, _facts(session)),
    )
    session.pending = action
    return action


def approve(session) -> dict:
    """Ejecuta la acción pausada. Solo debe llamarse desde la interfaz tras un clic humano."""
    a = session.pending
    if a is None or a.status != "pending":
        raise HitlError("No hay una acción pendiente para aprobar.")
    ctx, inputs = session.context(), session.inputs_model()
    if approval_signature(ctx, inputs, _facts(session)) != a.signature:
        a.status = "rejected"
        a.note = "Los datos cambiaron después de la propuesta."
        raise HitlError("Los datos cambiaron después de la propuesta; hay que volver a proponerla.")
    summary = copyable_summary(ctx, inputs, session.last_result, approved=a.complete)
    session.approval = {"signature": a.signature, "complete": a.complete, "summary": summary}
    session.approved_summary = summary
    a.status = "approved"
    session.note_decision("APROBADA" + ("" if a.complete else " como BORRADOR NO VALIDADO"))
    return session.approval


def reject(session, reason: str | None = None) -> None:
    a = session.pending
    if a is None or a.status != "pending":
        raise HitlError("No hay una acción pendiente para rechazar.")
    reason = redact(reason)[0] if reason else None  # el motivo viaja al historial que ve el proveedor
    a.status, a.note = "rejected", reason
    session.approval = None
    session.approved_summary = None
    session.note_decision("RECHAZADA" + (f" (motivo: {reason})" if reason else ""))


def modify(session, overrides: dict[str, Any]) -> PendingAction:
    """La persona corrige datos: se recalcula con la normativa ya verificada del período y se
    genera una NUEVA propuesta pendiente (la anterior queda como 'modified')."""
    old = session.pending
    if old is None or old.status != "pending":
        raise HitlError("No hay una acción pendiente para modificar.")
    clean: dict[str, Any] = {}
    for k, v in overrides.items():
        if k not in EDITABLE_INPUTS:
            raise HitlError(f"El campo «{k}» no se puede modificar desde la revisión.")
        clean[k] = None if v in (None, "") else Decimal(str(v))
    session.inputs.update(clean)
    ctx, inputs = session.context(), session.inputs_model()
    session.set_result(calculate_payroll(ctx, inputs, _facts(session)), "payroll")
    old.status = "modified"
    session.note_decision("MODIFICADA por la persona; se recalculó y hay una nueva propuesta pendiente")
    return propose_approval(session)


def pending_view(session) -> dict | None:
    a = session.pending
    if a is None or a.status != "pending":
        return None
    return {"id": a.id, "kind": a.kind, "complete": a.complete, "status": a.status, "summary": a.summary}


def result_headline(result: PayrollResult) -> dict:
    return {"gross": str(result.gross_remuneration), "partial": result.partial}
