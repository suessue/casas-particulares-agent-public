"""Flujo A — presupuesto mensual. Reutiliza las líneas del calculador con horas previstas."""
from __future__ import annotations

from decimal import Decimal

from .calculator import calculate_payroll, r2
from .schemas import CaseContext, Inputs, PayrollResult, RuleFact


def orientative_base(inputs: Inputs) -> Decimal | None:
    """Base orientativa antes de mínimos y demás conceptos (p. ej. 80 h × $ 5.000 = $ 400.000)."""
    if inputs.hourly_rate is not None and inputs.planned_monthly_hours is not None:
        return r2(inputs.hourly_rate * inputs.planned_monthly_hours)
    if inputs.monthly_salary is not None:
        return r2(inputs.monthly_salary)
    return None


def estimate_monthly_cost(ctx: CaseContext, inputs: Inputs, facts: list[RuleFact]) -> PayrollResult:
    result = calculate_payroll(ctx, inputs, facts, mode="budget")
    result.alerts.insert(0, "Presupuesto orientativo: no es una liquidación validada.")
    return result
