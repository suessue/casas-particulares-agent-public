"""Formato en español argentino y resumen copiable ("chuleta" para ARCA)."""
from __future__ import annotations

from decimal import Decimal

from .schemas import CaseContext, Inputs, LineStatus, PayrollResult, ResearchStatus

MONTHS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]

LINE_STATUS_LABEL = {
    LineStatus.VERIFICADO: "✅ verificado",
    LineStatus.ESTIMADO: "🟡 estimado",
    LineStatus.PENDIENTE: "⚠️ REQUIERE REVISIÓN",
    LineStatus.CONFLICTO: "⛔ conflicto de fuentes",
    LineStatus.NO_APLICA: "— no aplica",
}

RESEARCH_STATUS_LABEL = {
    ResearchStatus.VERIFICADO: "✅ Verificado",
    ResearchStatus.PARCIAL: "🟡 Parcial",
    ResearchStatus.SIN_FUENTES: "⚠️ Sin fuentes",
    ResearchStatus.CONFLICTO: "⛔ Conflicto",
}

GROUP_LABEL = {
    "remuneration": "Remunerativo",
    "non_remunerative": "No remunerativo",
    "other_disbursement": "Otros desembolsos",
    "employer_charge": "Carga patronal",
    "worker_deduction": "Descuento al trabajador",
    "info": "Control",
}


def ars(amount: Decimal | None) -> str:
    """$ 400.000,00 — None se muestra como pendiente, nunca como $ 0."""
    if amount is None:
        return "pendiente"
    q = f"{amount:,.2f}"  # 400,000.00
    q = q.replace(",", "§").replace(".", ",").replace("§", ".")
    return f"$ {q}"


def period_label(period: str) -> str:
    y, m = period.split("-")
    return f"{MONTHS[int(m) - 1]} de {y}"


def period_short(period: str) -> str:
    y, m = period.split("-")
    return f"{m}/{y}"


def copyable_summary(ctx: CaseContext, inputs: Inputs, result: PayrollResult, approved: bool) -> str:
    hours = inputs.actual_monthly_hours if inputs.actual_monthly_hours is not None else inputs.planned_monthly_hours
    lines = [
        f"RESUMEN PARA ARCA — período {period_short(ctx.period)} ({period_label(ctx.period)})",
        "Estado: " + ("APROBADO por el usuario" if approved else "BORRADOR NO VALIDADO"),
        f"Modalidad: {'por hora' if ctx.payment_mode == 'hourly' else 'mensual'} · "
        f"{'con' if ctx.with_retirement else 'sin'} retiro · categoría: {ctx.task_category}",
        f"Horas semanales pactadas: {ctx.weekly_hours} · Horas del mes: {hours if hours is not None else 'pendiente'}",
        f"Jurisdicción: {ctx.jurisdiction}",
        "",
        "Conceptos:",
    ]
    for l in result.lines:
        if l.verification_status == LineStatus.NO_APLICA:
            continue
        lines.append(f"- {l.label} [{GROUP_LABEL[l.group]}]: {ars(l.amount)} — {LINE_STATUS_LABEL[l.verification_status]}")
    lines += [
        "",
        f"Remuneración bruta: {ars(result.gross_remuneration)}",
        f"No remunerativo: {ars(result.non_remunerative_total)}",
        f"Neto estimado al trabajador: {ars(result.net_to_worker)}",
        f"Otros desembolsos (viáticos/reintegros): {ars(result.other_disbursements)}",
        f"Cargas patronales conocidas: {ars(result.employer_charges)}",
        f"Costo total {'PARCIAL ' if result.partial else ''}estimado: {ars(result.total_employer_cost)}",
    ]
    pend = [l.label for l in result.lines if l.verification_status in (LineStatus.PENDIENTE, LineStatus.CONFLICTO)]
    if pend:
        lines += ["", "Partidas pendientes de verificar: " + ", ".join(pend)]
    lines += ["", "Los importes que sugiera ARCA deben cotejarse antes de generar el recibo."]
    return "\n".join(lines)
