"""Reglas por período: el bono único de agosto no se repite en noviembre (PRD §7.4, CA-03)."""
from decimal import Decimal

from src.calculator import calculate_payroll
from src.evidence import select_fact
from src.llm.base import WebSearchOutcome
from src.llm.fake_provider import FakeProvider
from src.research import research_rules
from src.schemas import Concept, Inputs, LineStatus

from .helpers import OFFICIAL, OFFICIAL_2, ctx, fact

AUG_BONUS = fact(Concept.ONE_OFF_NON_REM_SUM, "20000", "2026-08", "2026-08", unit="ARS")
AUG_MIN = fact(Concept.MIN_HOURLY_RATE, "4000", "2026-08", "2026-08")
NOV_MIN = fact(Concept.MIN_HOURLY_RATE, "4400", "2026-11", "2026-11")
ALL = [AUG_BONUS, AUG_MIN, NOV_MIN]


def test_august_bonus_applies_only_in_august():
    inputs = Inputs(hourly_rate=Decimal("5000"), actual_monthly_hours=Decimal("80"))
    aug = calculate_payroll(ctx("2026-08"), inputs, ALL)
    nov = calculate_payroll(ctx("2026-11"), inputs, ALL)
    assert any(l.code == "ONE_OFF_NON_REM_SUM" and l.amount == Decimal("20000.00") for l in aug.lines)
    assert not any(l.code == "ONE_OFF_NON_REM_SUM" for l in nov.lines)
    assert nov.non_remunerative_total == Decimal("0.00")


def test_minimum_is_per_month():
    assert select_fact(ALL, Concept.MIN_HOURLY_RATE, ctx("2026-08")).fact.value == Decimal("4000")
    assert select_fact(ALL, Concept.MIN_HOURLY_RATE, ctx("2026-11")).fact.value == Decimal("4400")
    assert select_fact(ALL, Concept.MIN_HOURLY_RATE, ctx("2026-09")).status == LineStatus.PENDIENTE  # sin interpolar


def _provider_for_period():
    """Simula búsqueda: devuelve el texto y los hechos que mencionan el período pedido."""
    def search(prompt):
        return WebSearchOutcome(search_performed=True, text=prompt[:40], source_urls=[OFFICIAL, OFFICIAL_2])

    def extract(prompt):
        facts = [
            {"concept": "one_off_non_rem_sum", "value": "20.000", "unit": "ARS", "effective_from": "2026-08",
             "effective_to": "2026-08", "source_title": "Res 6/2026", "source_url": OFFICIAL},
            {"concept": "min_hourly_rate", "value": "4000", "unit": "ARS/h", "effective_from": "2026-08",
             "effective_to": "2026-08", "source_title": "Res 6/2026", "source_url": OFFICIAL},
            {"concept": "min_hourly_rate", "value": "4400", "unit": "ARS/h", "effective_from": "2026-11",
             "effective_to": "2026-11", "source_title": "Res 6/2026", "source_url": OFFICIAL},
        ]
        return {"facts": facts, "summary": "ficticio"}

    return FakeProvider(search=search, extraction=extract)


def test_ca03_separate_research_per_period_and_no_bonus_carryover():
    provider = _provider_for_period()
    cache: dict = {}
    aug = research_rules(ctx("2026-08"), provider, cache)
    nov = research_rules(ctx("2026-11"), provider, cache)
    assert len(provider.search_prompts) == 2  # dos búsquedas reales separadas
    assert "agosto de 2026" in provider.search_prompts[0] and "noviembre de 2026" in provider.search_prompts[1]
    assert any(f.concept == Concept.ONE_OFF_NON_REM_SUM for f in aug.facts)
    assert not any(f.concept == Concept.ONE_OFF_NON_REM_SUM for f in nov.facts)
    assert any("no cubre 2026-11" in r["reason"] for r in nov.rejected)
    # mismo período y contexto ⇒ se reutiliza sin nueva búsqueda
    research_rules(ctx("2026-11"), provider, cache)
    assert len(provider.search_prompts) == 2
    # "Actualizar normativa" fuerza nueva búsqueda
    research_rules(ctx("2026-11"), provider, cache, force=True)
    assert len(provider.search_prompts) == 3
