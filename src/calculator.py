"""Motor de cálculo determinístico (solo Decimal, sin I/O, sin LLM).

Redondeo: cada línea se calcula con precisión completa y se redondea a 2
decimales con ROUND_HALF_UP; los totales son la suma de las líneas redondeadas.
Un dato o regla faltante produce amount=None y estado pendiente, nunca cero.
"""
from __future__ import annotations

import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .evidence import select_fact
from .schemas import (
    CaseContext,
    Concept,
    Inputs,
    LineStatus,
    PayrollLine,
    PayrollResult,
    RuleFact,
)

CENT = Decimal("0.01")
HUNDRED = Decimal("100")


def r2(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def period_end(period: str) -> date:
    y, m = (int(p) for p in period.split("-"))
    return date(y, m, calendar.monthrange(y, m)[1])


def completed_years(entry: date, until: date) -> int:
    years = until.year - entry.year - ((until.month, until.day) < (entry.month, entry.day))
    return max(years, 0)


def missing_context_inputs(ctx: CaseContext | None, inputs: Inputs, mode: str) -> list[str]:
    """Datos imprescindibles que faltan antes de poder declarar un cálculo (CA-05)."""
    missing: list[str] = []
    if ctx is None:
        return ["período", "categoría", "con/sin retiro", "modalidad", "horas semanales", "jurisdicción"]
    if not ctx.task_category.strip():
        missing.append("categoría")
    if not ctx.jurisdiction.strip():
        missing.append("jurisdicción")
    hours = inputs.planned_monthly_hours if mode == "budget" else inputs.actual_monthly_hours
    if ctx.payment_mode == "hourly":
        if inputs.hourly_rate is None:
            missing.append("valor por hora")
        if hours is None:
            missing.append("horas previstas del mes" if mode == "budget" else "horas reales trabajadas en el mes")
    elif inputs.monthly_salary is None:
        missing.append("salario mensual pactado")
    return missing


# ---------------------------------------------------------------- líneas

def _doubt(sel) -> str:
    """Explica por qué un dato con fuente quedó como estimado en vez de verificado."""
    return f" Estimado: {sel.reason}." if sel.status == LineStatus.ESTIMADO and sel.reason else ""


def base_line(ctx: CaseContext, inputs: Inputs, hours: Decimal | None) -> PayrollLine:
    if ctx.payment_mode == "hourly":
        if inputs.hourly_rate is None or hours is None:
            return PayrollLine(
                code="BASE", label="Remuneración básica", amount=None, essential=True,
                calculation_explanation="Falta el valor por hora o la cantidad de horas.",
                verification_status=LineStatus.PENDIENTE, period=ctx.period,
            )
        return PayrollLine(
            code="BASE", label="Remuneración básica", amount=r2(hours * inputs.hourly_rate), essential=True,
            calculation_explanation=f"{hours} h × $ {inputs.hourly_rate} por hora (valor pactado).",
            verification_status=LineStatus.VERIFICADO, period=ctx.period,
        )
    if inputs.monthly_salary is None:
        return PayrollLine(
            code="BASE", label="Remuneración básica", amount=None, essential=True,
            calculation_explanation="Falta el salario mensual pactado.",
            verification_status=LineStatus.PENDIENTE, period=ctx.period,
        )
    return PayrollLine(
        code="BASE", label="Remuneración básica", amount=r2(inputs.monthly_salary), essential=True,
        calculation_explanation="Salario mensual pactado.",
        verification_status=LineStatus.VERIFICADO, period=ctx.period,
    )


def minimum_check_line(ctx: CaseContext, inputs: Inputs, facts: list[RuleFact]) -> tuple[PayrollLine, str | None]:
    """Compara lo pactado con el mínimo oficial del mismo tipo (horario vs mensual)."""
    concept = Concept.MIN_HOURLY_RATE if ctx.payment_mode == "hourly" else Concept.MIN_MONTHLY_SALARY
    agreed = inputs.hourly_rate if ctx.payment_mode == "hourly" else inputs.monthly_salary
    unit = "por hora" if ctx.payment_mode == "hourly" else "mensual"
    sel = select_fact(facts, concept, ctx)
    if sel.fact is None:
        status = sel.status
        return PayrollLine(
            code="MIN_CHECK", label=f"Control de mínimo {unit}", amount=None, group="info", essential=True,
            calculation_explanation=f"No se pudo verificar el mínimo {unit} de {ctx.period}: {sel.reason}.",
            verification_status=status, evidence_urls=sel.urls, period=ctx.period,
        ), None
    minimum = sel.fact.value
    if agreed is None:
        return PayrollLine(
            code="MIN_CHECK", label=f"Mínimo {unit} oficial", amount=minimum, group="info", essential=True,
            calculation_explanation=f"Mínimo {unit} para {ctx.task_category} ({'con' if ctx.with_retirement else 'sin'} retiro) en {ctx.period}. Falta el valor pactado para comparar.",
            verification_status=LineStatus.PENDIENTE, evidence_urls=sel.urls, period=ctx.period,
        ), None
    alert = None
    if agreed < minimum:
        alert = (
            f"El valor pactado ($ {agreed} {unit}) está por debajo del mínimo oficial verificado "
            f"($ {minimum}) para {ctx.period}. Revisalo antes de cargar en ARCA."
        )
    return PayrollLine(
        code="MIN_CHECK", label=f"Mínimo {unit} oficial", amount=minimum, group="info", essential=True,
        calculation_explanation=(
            f"Pactado $ {agreed} vs mínimo $ {minimum}. "
            + ("Por debajo del mínimo." if alert else "Cumple el mínimo; no se trasladan porcentajes de aumento del mínimo al salario pactado automáticamente.")
            + _doubt(sel)
        ),
        verification_status=sel.status, evidence_urls=sel.urls, period=ctx.period,
    ), alert


def seniority_line(ctx: CaseContext, base: Decimal | None, facts: list[RuleFact], declared_none: bool = False) -> PayrollLine:
    if ctx.entry_date is None and declared_none:
        return PayrollLine(
            code="ANTIG", label="Adicional por antigüedad", amount=None,
            calculation_explanation="No corresponde según lo que informaste (menos de un año de antigüedad).",
            verification_status=LineStatus.NO_APLICA, period=ctx.period,
        )
    if ctx.entry_date is None:
        return PayrollLine(
            code="ANTIG", label="Adicional por antigüedad", amount=None,
            calculation_explanation="Falta la fecha de ingreso para calcular años computables.",
            verification_status=LineStatus.PENDIENTE, period=ctx.period,
        )
    years = completed_years(ctx.entry_date, period_end(ctx.period))
    if years == 0:
        return PayrollLine(
            code="ANTIG", label="Adicional por antigüedad", amount=None,
            calculation_explanation="Menos de un año completo de antigüedad al cierre del período.",
            verification_status=LineStatus.NO_APLICA, period=ctx.period,
        )
    sel = select_fact(facts, Concept.SENIORITY_PCT_PER_YEAR, ctx)
    if sel.fact is None or base is None:
        why = sel.reason if sel.fact is None else "falta la remuneración básica"
        return PayrollLine(
            code="ANTIG", label="Adicional por antigüedad", amount=None,
            calculation_explanation=(
                f"{years} año(s) desde el ingreso; no se calcula: {why}. "
                "Verificá también qué años son computables según la norma vigente."
            ),
            verification_status=LineStatus.PENDIENTE if sel.status != LineStatus.CONFLICTO else LineStatus.CONFLICTO,
            evidence_urls=sel.urls, period=ctx.period,
        )
    pct = sel.fact.value * years
    return PayrollLine(
        code="ANTIG", label="Adicional por antigüedad", amount=r2(base * pct / HUNDRED),
        calculation_explanation=(
            f"{sel.fact.value} % × {years} año(s) = {pct} % sobre $ {base}. "
            "Estimado: confirmá años computables (no todo vínculo anterior se computa igual)."
        ),
        verification_status=LineStatus.ESTIMADO, evidence_urls=sel.urls, period=ctx.period,
    )


def zone_line(ctx: CaseContext, base: Decimal | None, facts: list[RuleFact], declared_none: bool = False) -> PayrollLine:
    sel = select_fact(facts, Concept.UNFAVORABLE_ZONE_PCT, ctx)
    if sel.fact is None and declared_none and sel.status != LineStatus.CONFLICTO:
        return PayrollLine(
            code="ZONA", label="Zona desfavorable", amount=None,
            calculation_explanation=f"No corresponde según lo que informaste para «{ctx.jurisdiction}» (sin fuente oficial que lo contradiga).",
            verification_status=LineStatus.NO_APLICA, period=ctx.period,
        )
    if sel.fact is None:
        return PayrollLine(
            code="ZONA", label="Zona desfavorable", amount=None,
            calculation_explanation=f"No hay porcentaje verificado para «{ctx.jurisdiction}» en {ctx.period}. No se aplica a todas las provincias.",
            verification_status=sel.status if sel.status == LineStatus.CONFLICTO else LineStatus.PENDIENTE,
            evidence_urls=sel.urls, period=ctx.period,
        )
    if sel.fact.value == 0:
        return PayrollLine(
            code="ZONA", label="Zona desfavorable", amount=None,
            calculation_explanation="La fuente indica que no corresponde para esta jurisdicción.",
            verification_status=LineStatus.NO_APLICA, evidence_urls=sel.urls, period=ctx.period,
        )
    if base is None:
        return PayrollLine(
            code="ZONA", label="Zona desfavorable", amount=None,
            calculation_explanation="Falta la remuneración básica.",
            verification_status=LineStatus.PENDIENTE, evidence_urls=sel.urls, period=ctx.period,
        )
    return PayrollLine(
        code="ZONA", label="Zona desfavorable", amount=r2(base * sel.fact.value / HUNDRED),
        calculation_explanation=f"{sel.fact.value} % sobre $ {base} ({sel.fact.jurisdiction or ctx.jurisdiction}). Verificá la base e interacción con antigüedad.",
        verification_status=LineStatus.ESTIMADO, evidence_urls=sel.urls, period=ctx.period,
    )


def overtime_lines(ctx: CaseContext, inputs: Inputs) -> list[PayrollLine]:
    lines = []
    rate = inputs.hourly_rate  # no se deriva valor hora de un mensual sin regla verificada
    for hours, pct, code in ((inputs.overtime_50_hours, Decimal("50"), "HE50"), (inputs.overtime_100_hours, Decimal("100"), "HE100")):
        if not hours:
            continue
        if rate is None:
            lines.append(PayrollLine(
                code=code, label=f"Horas extra {pct} %", amount=None,
                calculation_explanation="Falta un valor hora verificable para calcular el recargo.",
                verification_status=LineStatus.PENDIENTE, period=ctx.period,
            ))
            continue
        amount = r2(hours * rate * (HUNDRED + pct) / HUNDRED)
        lines.append(PayrollLine(
            code=code, label=f"Horas extra {pct} %", amount=amount,
            calculation_explanation=(
                f"{hours} h × $ {rate} × {(HUNDRED + pct) / HUNDRED}. "
                "Confirmá que esas horas son realmente extraordinarias y el tipo de día/horario."
            ),
            verification_status=LineStatus.ESTIMADO, period=ctx.period,
        ))
    return lines


def non_remunerative_lines(ctx: CaseContext, hours: Decimal | None, facts: list[RuleFact]) -> list[PayrollLine]:
    """Sumas no remunerativas: solo las cuya vigencia cubre exactamente este período."""
    lines = []
    for concept, label in (
        (Concept.ONE_OFF_NON_REM_SUM, "Suma no remunerativa (única vez)"),
        (Concept.NON_REM_SUM_MONTHLY, "Suma no remunerativa mensual"),
        (Concept.NON_REM_SUM_HOURLY, "Suma no remunerativa por hora"),
    ):
        sel = select_fact(facts, concept, ctx)
        if sel.status == LineStatus.PENDIENTE:
            continue  # no hay suma vigente para el período; no se replica de otros meses
        if sel.fact is None:
            lines.append(PayrollLine(
                code=concept.value.upper(), label=label, amount=None, group="non_remunerative",
                calculation_explanation=sel.reason, verification_status=LineStatus.CONFLICTO,
                evidence_urls=sel.urls, period=ctx.period,
            ))
            continue
        if concept == Concept.NON_REM_SUM_HOURLY:
            if hours is None:
                amount, expl, st = None, "Faltan las horas del mes.", LineStatus.PENDIENTE
            else:
                amount = r2(hours * sel.fact.value)
                expl, st = f"{hours} h × $ {sel.fact.value} (vigente {sel.fact.effective_from}).", sel.status
        else:
            amount = r2(sel.fact.value)
            expl = f"Importe fijado para {ctx.period}. Verificá si corresponde proporcional a la jornada."
            st = LineStatus.ESTIMADO
        lines.append(PayrollLine(
            code=concept.value.upper(), label=label, amount=amount, group="non_remunerative",
            calculation_explanation=expl, verification_status=st, evidence_urls=sel.urls, period=ctx.period,
        ))
    return lines


def sac_line(ctx: CaseContext, inputs: Inputs) -> PayrollLine | None:
    if not inputs.include_sac:
        return None
    if inputs.sac_best_semester_salary is None or inputs.sac_days_worked_in_semester is None:
        return PayrollLine(
            code="SAC", label="SAC / aguinaldo", amount=None,
            calculation_explanation=(
                "REQUIERE REVISIÓN: falta la mejor remuneración mensual del semestre y/o los días trabajados. "
                "Cargalos o cotejá la sugerencia de ARCA."
            ),
            verification_status=LineStatus.PENDIENTE, period=ctx.period,
        )
    days = Decimal(inputs.sac_days_worked_in_semester)
    full = Decimal("180")
    prop = min(days, full) / full
    amount = r2(inputs.sac_best_semester_salary / 2 * prop)
    return PayrollLine(
        code="SAC", label="SAC / aguinaldo", amount=amount,
        calculation_explanation=f"50 % de $ {inputs.sac_best_semester_salary} × {min(days, full)}/180 días (proporcional). Estimado: verificá la base del semestre.",
        verification_status=LineStatus.ESTIMADO, period=ctx.period,
    )


def travel_line(ctx: CaseContext, inputs: Inputs) -> PayrollLine | None:
    if inputs.travel_amount is None:
        return None
    return PayrollLine(
        code="VIAT", label="Viáticos / reintegro de gastos", amount=r2(inputs.travel_amount), group="other_disbursement",
        calculation_explanation=(
            "Se muestra separado del básico. Su tratamiento (reintegro, pago convencional o componente salarial) "
            "y su ubicación en ARCA deben verificarse; no se asume un campo «Viáticos»."
        ),
        verification_status=LineStatus.PENDIENTE, period=ctx.period,
    )


def additional_item_lines(ctx: CaseContext, inputs: Inputs) -> list[PayrollLine]:
    lines = []
    for i, item in enumerate(inputs.additional_items, 1):
        group = "worker_deduction" if item.kind == "deduction" else (
            "non_remunerative" if item.remunerative is False else "remuneration"
        )
        lines.append(PayrollLine(
            code=f"ITEM{i}", label=item.label, amount=r2(item.amount) if item.amount is not None else None,
            group=group,
            calculation_explanation="Ítem informado por el usuario; clasificación remunerativa "
            + ("no determinada." if item.remunerative is None else ("remunerativa." if item.remunerative else "no remunerativa.")),
            verification_status=LineStatus.ESTIMADO if item.amount is not None else LineStatus.PENDIENTE,
            period=ctx.period,
        ))
    return lines


def charge_lines(ctx: CaseContext, facts: list[RuleFact]) -> list[PayrollLine]:
    """Contribuciones patronales, ART y aportes del trabajador según tramo de horas SEMANALES."""
    lines = []
    for concept, code, label, group in (
        (Concept.EMPLOYER_CONTRIBUTION, "CONTRIB", "Contribuciones patronales", "employer_charge"),
        (Concept.ART, "ART", "Cuota ART", "employer_charge"),
        (Concept.WORKER_CONTRIBUTION, "APORTE", "Aportes del trabajador", "worker_deduction"),
    ):
        sel = select_fact(facts, concept, ctx)
        tramo = {"lt12": "menos de 12 h", "12to16": "12 a menos de 16 h", "gte16": "16 h o más"}[ctx.tranche.value]
        if sel.fact is None:
            lines.append(PayrollLine(
                code=code, label=label, amount=None, group=group,
                calculation_explanation=f"Sin importe oficial verificado para {ctx.period} (tramo {tramo} semanales). Pendiente de verificar.",
                verification_status=sel.status, evidence_urls=sel.urls, period=ctx.period,
            ))
            continue
        lines.append(PayrollLine(
            code=code, label=label, amount=r2(sel.fact.value), group=group,
            calculation_explanation=f"Importe fijo para el tramo {tramo} semanales, vigente {sel.fact.effective_from}." + _doubt(sel),
            verification_status=sel.status, evidence_urls=sel.urls, period=ctx.period,
        ))
    return lines


def review_lines(ctx: CaseContext, inputs: Inputs) -> list[PayrollLine]:
    lines = []
    if inputs.holidays_worked_hours:
        lines.append(PayrollLine(
            code="FERIADO", label="Feriados trabajados", amount=None,
            calculation_explanation=f"REQUIERE REVISIÓN: {inputs.holidays_worked_hours} h en feriado. El recargo no está implementado como cálculo automático.",
            verification_status=LineStatus.PENDIENTE, period=ctx.period,
        ))
    if inputs.absence_notes:
        lines.append(PayrollLine(
            code="AUSENCIAS", label="Ausencias / licencias", amount=None, group="info",
            calculation_explanation=f"REQUIERE REVISIÓN: «{inputs.absence_notes}». Verificá su tratamiento antes de emitir.",
            verification_status=LineStatus.PENDIENTE, period=ctx.period,
        ))
    return lines


# ---------------------------------------------------------------- totales

def _sum(lines: list[PayrollLine], group: str) -> tuple[Decimal | None, bool]:
    """Suma un grupo; devuelve (total, completo). Si hay pendientes, el total es parcial."""
    sel = [l for l in lines if l.group == group and l.verification_status != LineStatus.NO_APLICA]
    known = [l.amount for l in sel if l.amount is not None]
    complete = all(l.amount is not None for l in sel)
    if not sel:
        return Decimal("0.00"), True
    return (sum(known, Decimal("0.00")) if known else None), complete


def summarize(period: str, lines: list[PayrollLine], alerts: list[str], missing: list[str]) -> PayrollResult:
    gross, c1 = _sum(lines, "remuneration")
    nonrem, c2 = _sum(lines, "non_remunerative")
    other, c3 = _sum(lines, "other_disbursement")
    charges, c4 = _sum(lines, "employer_charge")
    deductions, c5 = _sum(lines, "worker_deduction")
    complete = all((c1, c2, c3, c4, c5))
    net = None
    if gross is not None and c1 and c2 and c5:
        net = gross + (nonrem or Decimal("0")) - (deductions or Decimal("0"))
    total = None
    if gross is not None:
        total = gross + (nonrem or Decimal("0")) + (other or Decimal("0")) + (charges or Decimal("0"))
    res = PayrollResult(
        period=period, lines=lines, alerts=alerts, missing_inputs=missing,
        gross_remuneration=gross, non_remunerative_total=nonrem, other_disbursements=other,
        employer_charges=charges, worker_deductions=deductions, net_to_worker=net,
        total_employer_cost=total, partial=not complete,
    )
    if res.partial:
        res.alerts.append("Costo parcial: hay partidas pendientes de verificar (no se imputan como $ 0).")
    return res


def calculate_payroll(ctx: CaseContext, inputs: Inputs, facts: list[RuleFact], mode: str = "payroll") -> PayrollResult:
    """Liquidación (mode='payroll', horas reales) o presupuesto (mode='budget', horas previstas)."""
    hours = inputs.planned_monthly_hours if mode == "budget" else inputs.actual_monthly_hours
    missing = missing_context_inputs(ctx, inputs, mode)
    alerts: list[str] = []
    lines: list[PayrollLine] = []

    base = base_line(ctx, inputs, hours)
    lines.append(base)
    min_line, alert = minimum_check_line(ctx, inputs, facts)
    lines.append(min_line)
    if alert:
        alerts.append(alert)
    lines.append(seniority_line(ctx, base.amount, facts, inputs.no_seniority))
    lines.append(zone_line(ctx, base.amount, facts, inputs.no_unfavorable_zone))
    lines.extend(overtime_lines(ctx, inputs))
    lines.extend(non_remunerative_lines(ctx, hours, facts))
    sac = sac_line(ctx, inputs)
    if sac:
        lines.append(sac)
    lines.extend(additional_item_lines(ctx, inputs))
    travel = travel_line(ctx, inputs)
    if travel:
        lines.append(travel)
    lines.extend(charge_lines(ctx, facts))
    lines.extend(review_lines(ctx, inputs))
    if missing:
        alerts.insert(0, "Faltan datos antes de declarar el cálculo: " + ", ".join(missing) + ".")
    return summarize(ctx.period, lines, alerts, missing)
