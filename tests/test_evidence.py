from decimal import Decimal

from src.evidence import is_official_url, select_fact, validate_facts
from src.llm.base import LLMError, WebSearchOutcome
from src.llm.fake_provider import FakeProvider
from src.research import parse_amount, research_rules
from src.schemas import Concept, LineStatus, ResearchStatus

from .helpers import OFFICIAL, OFFICIAL_2, ctx, fact


def test_official_url_validation():
    assert is_official_url("https://www.arca.gob.ar/casasparticulares/")
    assert is_official_url("https://biblioteca.arca.gob.ar/search/query/norma.aspx?p=x")
    assert is_official_url("https://servicioscf.arca.gob.ar/publico/x")
    assert not is_official_url("http://www.arca.gob.ar/")  # sin HTTPS
    assert not is_official_url("https://arca.gob.ar.evil.com/")
    assert not is_official_url("https://fakearca.gob.ar/")
    assert not is_official_url("https://user@www.arca.gob.ar/")
    assert not is_official_url("https://www.infobae.com/casas-particulares")


def test_validate_rejects_uncited_nonofficial_and_wrong_month():
    facts = [
        fact(Concept.MIN_HOURLY_RATE, "1", "2026-11", "2026-11"),  # ok
        fact(Concept.MIN_HOURLY_RATE, "1", "2026-11", source_url="https://www.argentina.gob.ar/no-citada"),
        fact(Concept.MIN_HOURLY_RATE, "1", "2026-11", source_url="https://noticias.com.ar/aumento"),
        fact(Concept.MIN_HOURLY_RATE, "1", "2026-09", "2026-09"),
    ]
    kept, rejected = validate_facts(facts, {OFFICIAL}, "2026-11")
    assert len(kept) == 1
    reasons = " | ".join(r["reason"] for r in rejected)
    assert "no figura entre las fuentes" in reasons
    assert "dominio oficial" in reasons
    assert "no cubre 2026-11" in reasons


def test_conflict_and_rectification():
    a = fact(Concept.MIN_HOURLY_RATE, "100", "2026-11", published_at="2026-07-01")
    b = fact(Concept.MIN_HOURLY_RATE, "110", "2026-11", published_at="2026-07-20", source_url=OFFICIAL_2)
    assert select_fact([a, b], Concept.MIN_HOURLY_RATE, ctx()).fact.value == Decimal("110")
    c = fact(Concept.MIN_HOURLY_RATE, "120", "2026-11", source_url=OFFICIAL_2)
    assert select_fact([a, c], Concept.MIN_HOURLY_RATE, ctx()).status == LineStatus.CONFLICTO


def test_category_and_retirement_matching():
    f = fact(Concept.MIN_HOURLY_RATE, "100", "2026-11", category="Supervisor/a", with_retirement=False)
    assert select_fact([f], Concept.MIN_HOURLY_RATE, ctx()).status == LineStatus.PENDIENTE


def test_parse_amount_formats():
    assert parse_amount("1.234,56") == Decimal("1234.56")
    assert parse_amount("4400.50") == Decimal("4400.50")
    assert parse_amount("$ 20.000") == Decimal("20000")
    assert parse_amount("abc") is None


def test_ca04_month_without_source_is_pending():
    p = FakeProvider(search=WebSearchOutcome(True, "no se encontró escala", [OFFICIAL]), extraction={"facts": []})
    res = research_rules(ctx("2027-05"), p)
    assert res.status == ResearchStatus.SIN_FUENTES
    assert res.facts == []


def test_ca11_search_failure_is_explicit():
    res = research_rules(ctx(), FakeProvider(search=LLMError("timeout")))
    assert res.status == ResearchStatus.SIN_FUENTES and not res.search_performed
    assert "falló" in res.warnings[0]


def test_model_without_search_event_is_not_verified():
    p = FakeProvider(search=WebSearchOutcome(False, "Según mi conocimiento el mínimo es 4000", []),
                     extraction={"facts": [{"concept": "min_hourly_rate", "value": "4000"}]})
    res = research_rules(ctx(), p)
    assert res.status == ResearchStatus.SIN_FUENTES and res.facts == []


def test_hallucinated_url_rejected_and_partial():
    p = FakeProvider(
        search=WebSearchOutcome(True, "informe", [OFFICIAL]),
        extraction={"facts": [
            {"concept": "min_hourly_rate", "value": "4400", "unit": "ARS/h", "effective_from": "2026-11",
             "source_title": "x", "source_url": "https://www.argentina.gob.ar/inventada"},
            {"concept": "art", "value": "500", "unit": "ARS", "effective_from": "2026-01",
             "source_title": "x", "source_url": OFFICIAL},
        ]},
    )
    res = research_rules(ctx(), p)
    assert res.status == ResearchStatus.PARCIAL
    assert [f.concept for f in res.facts] == [Concept.ART]


def _research(report, value="4400", **kw):
    p = FakeProvider(search=WebSearchOutcome(True, report, [OFFICIAL]), extraction={"facts": [
        {"concept": "min_hourly_rate", "value": value, "unit": "ARS/h", "effective_from": "2026-11",
         "effective_to": "2026-11", "source_title": "x", "source_url": OFFICIAL, **kw}]})
    return research_rules(ctx(), p)


def test_value_must_appear_in_the_search_report_to_be_verified():
    ok = _research("La escala fija $ 4.400,00 por hora para noviembre.")
    assert ok.status == ResearchStatus.VERIFICADO
    assert select_fact(ok.facts, Concept.MIN_HOURLY_RATE, ctx()).status == LineStatus.VERIFICADO
    invented = _research("La escala de noviembre está publicada en el anexo.")
    assert invented.status == ResearchStatus.PARCIAL  # URL oficial citada, pero el número no sale del informe
    sel = select_fact(invented.facts, Concept.MIN_HOURLY_RATE, ctx())
    assert sel.status == LineStatus.ESTIMADO and "no figura" in sel.reason
    assert any("no figuran textualmente" in w for w in invented.warnings)


def test_open_ended_fact_is_only_estimated_when_old_or_for_a_future_month():
    recent = fact(Concept.MIN_HOURLY_RATE, "100", "2026-09")
    assert select_fact([recent], Concept.MIN_HOURLY_RATE, ctx("2026-11")).status == LineStatus.VERIFICADO
    old = fact(Concept.MIN_HOURLY_RATE, "100", "2025-06")
    sel = select_fact([old], Concept.MIN_HOURLY_RATE, ctx("2026-11"))
    assert sel.status == LineStatus.ESTIMADO and "sin fecha de fin" in sel.reason
    future = select_fact([recent], Concept.MIN_HOURLY_RATE, ctx("2026-12"))  # consultado en 2026-11
    assert future.status == LineStatus.ESTIMADO and "posterior a la consulta" in future.reason
    bounded = fact(Concept.MIN_HOURLY_RATE, "100", "2025-06", "2026-12")
    assert select_fact([bounded], Concept.MIN_HOURLY_RATE, ctx("2026-11")).status == LineStatus.VERIFICADO


def test_buenos_aires_province_fact_does_not_apply_to_caba():
    f = fact(Concept.UNFAVORABLE_ZONE_PCT, "20", "2026-11", "2026-11", unit="pct", jurisdiction="Buenos Aires")
    assert select_fact([f], Concept.UNFAVORABLE_ZONE_PCT, ctx(jurisdiction="CABA")).status == LineStatus.PENDIENTE
    assert select_fact([f], Concept.UNFAVORABLE_ZONE_PCT, ctx(jurisdiction="Provincia de Buenos Aires")).fact is f
