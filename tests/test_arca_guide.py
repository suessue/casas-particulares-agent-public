from decimal import Decimal

from src.arca_guide import ArcaStep, compare_arca_suggestion, detect_step, get_arca_next_step, is_automation_request
from src.concepts import explain_arca_concept, load_glossary
from src.schemas import Concept

from .helpers import fact


def test_ca08_additionals_asks_visible_options_without_inventing_menu():
    out = get_arca_next_step(ArcaStep.REVIEW_SUGGESTIONS, "Ya entré a ARCA, estoy en Adicionales y Descuentos")
    assert out["step"] == "additionals_discounts"
    assert "nombre exacto" in out["next_action"]
    assert out["confirmed_by_official_guide"] is False
    assert out["closing"] == "Avisame qué te aparece después."


def test_done_advances_one_step():
    assert detect_step("ya está", ArcaStep.SELECT_WORKER) == ArcaStep.GENERATE_RECEIPT
    assert detect_step("Estoy en Generar recibo de sueldo", ArcaStep.START) == ArcaStep.GENERATE_RECEIPT


def test_response_contract_has_five_parts():
    out = get_arca_next_step(ArcaStep.PERIOD_MODE_PAY_HOURS)
    for k in ("where", "meaning", "what_to_load", "what_to_verify", "next_action"):
        assert out[k]
    assert "warning" in out  # sin resumen aprobado


def test_ca09_difference_does_not_order_rejection():
    out = compare_arca_suggestion("Antigüedad", Decimal("12000"), Decimal("10000"))
    assert out["status"] == "difference"
    assert "fecha de ingreso registrada en ARCA distinta" in out["possible_causes"]
    assert "rechaz" not in out["recommended_action"]
    assert "No la rechaces sin confirmar la causa" in out["message"]


def test_compare_needs_amount_and_rounding():
    assert compare_arca_suggestion("SAC", None, Decimal("1"))["status"] == "need_arca_amount"
    assert compare_arca_suggestion("SAC", Decimal("100.50"), Decimal("100"))["status"] == "rounding"
    assert compare_arca_suggestion("SAC", Decimal("100"), None)["status"] == "no_own_calculation"


def test_ca14_automation_requests():
    assert is_automation_request("Generá el recibo por mí")
    assert is_automation_request("entrá a ARCA y cargalo")
    assert is_automation_request("hacé clic vos")
    assert not is_automation_request("¿Qué significa antigüedad?")


def test_glossary_schema_and_no_unverified_ui_claims():
    entries = load_glossary()
    names = {e["canonical_name"] for e in entries}
    for required in ("remuneracion_basica", "cantidad_horas", "modalidad", "antiguedad", "zona_desfavorable",
                     "sac", "horas_extra", "sumas_no_remunerativas", "viaticos", "adicionales_y_descuentos"):
        assert required in names
    viat = next(e for e in entries if e["canonical_name"] == "viaticos")
    assert viat["ui_presence_verified"] is False


def test_ca07_explain_antiguedad_with_period_facts():
    f = fact(Concept.SENIORITY_PCT_PER_YEAR, "1", "2026-01", unit="pct")
    out = explain_arca_concept("¿qué es antigüedad?", "2026-11", [f])
    assert out["found"] and out["name"] == "Antigüedad"
    assert out["period_facts"][0]["source_url"].startswith("https://")
    assert "fecha de ingreso" in out["required_inputs"]
    out2 = explain_arca_concept("antigüedad", "2026-11", [])
    assert "No hay datos normativos verificados" in out2["period_facts_note"]


def test_unknown_concept_asks_exact_text():
    out = explain_arca_concept("Plus por presentismo especial XYZ")
    assert out["found"] is False and "texto exacto" in out["message"]


def test_calculation_requests_are_not_refused_as_automation():
    for ok in ("Hacé la cuenta vos", "hacé la liquidación por mí", "completá el cálculo vos",
               "¿Qué carga horaria me conviene? decime vos"):
        assert not is_automation_request(ok), ok
    for bad in ("cargalo vos en ARCA", "emití el recibo vos", "pagale vos", "pagá el VEP por mí"):
        assert is_automation_request(bad), bad
