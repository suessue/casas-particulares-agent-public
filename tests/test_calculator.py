from datetime import date
from decimal import Decimal

from src.budget import estimate_monthly_cost, orientative_base
from src.calculator import calculate_payroll, completed_years, r2
from src.formatting import ars
from src.schemas import Concept, Inputs, LineStatus, WeeklyTranche

from .helpers import ctx, fact


def line(result, code):
    return next(l for l in result.lines if l.code == code)


def test_ca02_budget_base_and_travel_separate():
    inputs = Inputs(hourly_rate=Decimal("5000"), planned_monthly_hours=Decimal("80"), travel_amount=Decimal("12000"))
    assert orientative_base(inputs) == Decimal("400000.00")
    res = estimate_monthly_cost(ctx(), inputs, facts=[])
    assert line(res, "BASE").amount == Decimal("400000.00")
    travel = line(res, "VIAT")
    assert travel.group == "other_disbursement" and travel.amount == Decimal("12000.00")
    assert res.gross_remuneration == Decimal("400000.00")  # viáticos no sumados al básico
    assert res.other_disbursements == Decimal("12000.00")


def test_missing_rules_are_pending_never_zero():
    res = calculate_payroll(ctx(), Inputs(hourly_rate=Decimal("5000"), actual_monthly_hours=Decimal("80")), facts=[])
    for code in ("MIN_CHECK", "CONTRIB", "ART", "APORTE", "ZONA"):
        l = line(res, code)
        assert l.amount is None
        assert l.verification_status == LineStatus.PENDIENTE
    assert res.partial is True
    assert res.employer_charges is None
    assert not res.can_be_complete
    assert ars(None) == "pendiente"


def test_below_minimum_alert():
    facts = [fact(Concept.MIN_HOURLY_RATE, "6000", "2026-11", "2026-11",
                  category="tareas generales", with_retirement=True)]
    res = calculate_payroll(ctx(), Inputs(hourly_rate=Decimal("5000"), actual_monthly_hours=Decimal("80")), facts)
    assert any("por debajo del mínimo" in a for a in res.alerts)
    assert line(res, "MIN_CHECK").verification_status == LineStatus.VERIFICADO


def test_hourly_minimum_not_compared_with_monthly_minimum():
    facts = [fact(Concept.MIN_MONTHLY_SALARY, "900000", "2026-11", unit="ARS/mes")]
    res = calculate_payroll(ctx(), Inputs(hourly_rate=Decimal("5000"), actual_monthly_hours=Decimal("80")), facts)
    assert line(res, "MIN_CHECK").amount is None  # no usa el mínimo mensual para una modalidad horaria


def test_charges_use_weekly_tranche():
    facts = [
        fact(Concept.EMPLOYER_CONTRIBUTION, "100", "2026-01", unit="ARS", weekly_tranche=WeeklyTranche.LT12),
        fact(Concept.EMPLOYER_CONTRIBUTION, "300", "2026-01", unit="ARS", weekly_tranche=WeeklyTranche.GTE16),
    ]
    res = calculate_payroll(ctx(weekly_hours=Decimal("20")), Inputs(hourly_rate=Decimal("1"), actual_monthly_hours=Decimal("1")), facts)
    assert line(res, "CONTRIB").amount == Decimal("300.00")
    res = calculate_payroll(ctx(weekly_hours=Decimal("8")), Inputs(hourly_rate=Decimal("1"), actual_monthly_hours=Decimal("1")), facts)
    assert line(res, "CONTRIB").amount == Decimal("100.00")


def test_worker_deduction_not_added_to_employer_cost():
    facts = [
        fact(Concept.MIN_HOURLY_RATE, "100", "2026-11", unit="ARS/h"),
        fact(Concept.UNFAVORABLE_ZONE_PCT, "0", "2026-01", unit="pct"),
        fact(Concept.EMPLOYER_CONTRIBUTION, "1000", "2026-01", unit="ARS"),
        fact(Concept.ART, "500", "2026-01", unit="ARS"),
        fact(Concept.WORKER_CONTRIBUTION, "2000", "2026-01", unit="ARS"),
    ]
    c = ctx(entry_date=date(2026, 5, 1))  # menos de un año ⇒ antigüedad no aplica
    res = calculate_payroll(c, Inputs(hourly_rate=Decimal("200"), actual_monthly_hours=Decimal("10")), facts)
    assert res.gross_remuneration == Decimal("2000.00")
    assert res.employer_charges == Decimal("1500.00")
    assert res.total_employer_cost == Decimal("3500.00")
    assert res.net_to_worker == Decimal("0.00")
    assert res.partial is False


def test_overtime_surcharges():
    res = calculate_payroll(ctx(), Inputs(hourly_rate=Decimal("1000"), actual_monthly_hours=Decimal("10"),
                                          overtime_50_hours=Decimal("2"), overtime_100_hours=Decimal("1")), [])
    assert line(res, "HE50").amount == Decimal("3000.00")
    assert line(res, "HE100").amount == Decimal("2000.00")


def test_overtime_with_monthly_salary_is_pending():
    res = calculate_payroll(ctx(payment_mode="monthly"), Inputs(monthly_salary=Decimal("500000"),
                                                               overtime_50_hours=Decimal("2")), [])
    assert line(res, "HE50").amount is None


def test_sac_requires_semester_data():
    res = calculate_payroll(ctx(), Inputs(hourly_rate=Decimal("1"), actual_monthly_hours=Decimal("1"), include_sac=True), [])
    sac = line(res, "SAC")
    assert sac.amount is None and "REQUIERE REVISIÓN" in sac.calculation_explanation
    res = calculate_payroll(ctx(), Inputs(hourly_rate=Decimal("1"), actual_monthly_hours=Decimal("1"), include_sac=True,
                                          sac_best_semester_salary=Decimal("600000"), sac_days_worked_in_semester=90), [])
    assert line(res, "SAC").amount == Decimal("150000.00")


def test_seniority_needs_entry_date_and_rule():
    inputs = Inputs(hourly_rate=Decimal("1000"), actual_monthly_hours=Decimal("100"))
    assert line(calculate_payroll(ctx(), inputs, []), "ANTIG").verification_status == LineStatus.PENDIENTE
    c = ctx(entry_date=date(2023, 11, 30))
    assert completed_years(c.entry_date, date(2026, 11, 30)) == 3
    res = calculate_payroll(c, inputs, [fact(Concept.SENIORITY_PCT_PER_YEAR, "1", "2026-01", unit="pct")])
    assert line(res, "ANTIG").amount == Decimal("3000.00")


def test_zone_zero_is_no_aplica():
    res = calculate_payroll(ctx(), Inputs(hourly_rate=Decimal("1"), actual_monthly_hours=Decimal("1")),
                            [fact(Concept.UNFAVORABLE_ZONE_PCT, "0", "2026-01", unit="pct", jurisdiction="Ciudad de Buenos Aires")])
    assert line(res, "ZONA").verification_status == LineStatus.NO_APLICA


def test_ca05_missing_context_inputs():
    res = calculate_payroll(ctx(task_category=" "), Inputs(), [])
    assert "categoría" in res.missing_inputs and "valor por hora" in res.missing_inputs
    assert res.alerts[0].startswith("Faltan datos")


def test_holidays_require_review():
    res = calculate_payroll(ctx(), Inputs(hourly_rate=Decimal("1"), actual_monthly_hours=Decimal("1"),
                                          holidays_worked_hours=Decimal("4")), [])
    assert line(res, "FERIADO").amount is None


def test_rounding_half_up():
    assert r2(Decimal("10.005")) == Decimal("10.01")
    assert ars(Decimal("400000")) == "$ 400.000,00"


def test_declared_not_applicable_lets_net_pay_be_computed():
    facts = [fact(Concept.MIN_HOURLY_RATE, "100", "2026-11", "2026-11"),
             fact(Concept.EMPLOYER_CONTRIBUTION, "1000", "2026-11", "2026-11", unit="ARS"),
             fact(Concept.ART, "500", "2026-11", "2026-11", unit="ARS"),
             fact(Concept.WORKER_CONTRIBUTION, "300", "2026-11", "2026-11", unit="ARS")]
    base = dict(hourly_rate=Decimal("200"), actual_monthly_hours=Decimal("10"))
    pending = calculate_payroll(ctx(), Inputs(**base), facts)
    assert pending.net_to_worker is None and pending.partial  # sin declarar nada, sigue pendiente (nunca cero)
    res = calculate_payroll(ctx(), Inputs(**base, no_seniority=True, no_unfavorable_zone=True), facts)
    assert line(res, "ANTIG").verification_status == LineStatus.NO_APLICA
    assert line(res, "ZONA").verification_status == LineStatus.NO_APLICA
    assert res.net_to_worker == Decimal("1700.00") and res.partial is False


def test_official_zone_percentage_wins_over_the_declaration():
    zone = fact(Concept.UNFAVORABLE_ZONE_PCT, "20", "2026-11", "2026-11", unit="pct")
    res = calculate_payroll(ctx(), Inputs(hourly_rate=Decimal("100"), actual_monthly_hours=Decimal("10"),
                                          no_unfavorable_zone=True), [zone])
    assert line(res, "ZONA").amount == Decimal("200.00")
