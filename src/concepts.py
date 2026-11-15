"""Glosario de conceptos (data/arca_concepts.yaml) y explain_arca_concept()."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from .evidence import normalize_text
from .schemas import Concept, RuleFact

GLOSSARY_PATH = Path(__file__).resolve().parent.parent / "data" / "arca_concepts.yaml"

REQUIRED_KEYS = {
    "canonical_name", "aliases", "plain_explanation", "required_inputs", "general_calculation",
    "remunerative_classification_if_verified", "show_in_arca_when", "cautions", "official_sources",
    "last_verified_at", "ui_presence_verified",
}

# Hechos normativos relacionados con cada entrada del glosario
RELATED_FACTS = {
    "remuneracion_basica": (Concept.MIN_HOURLY_RATE, Concept.MIN_MONTHLY_SALARY),
    "antiguedad": (Concept.SENIORITY_PCT_PER_YEAR,),
    "zona_desfavorable": (Concept.UNFAVORABLE_ZONE_PCT,),
    "sumas_no_remunerativas": (Concept.ONE_OFF_NON_REM_SUM, Concept.NON_REM_SUM_HOURLY, Concept.NON_REM_SUM_MONTHLY),
    "horas_extra": (Concept.OVERTIME_RULE,),
}


@lru_cache(maxsize=1)
def load_glossary() -> tuple[dict, ...]:
    with open(GLOSSARY_PATH, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    for entry in data:
        missing = REQUIRED_KEYS - entry.keys()
        if missing:
            raise ValueError(f"Entrada {entry.get('canonical_name')} sin campos: {missing}")
    return tuple(data)


def find_concept(name: str) -> dict | None:
    q = normalize_text(name)
    if not q:
        return None
    best = None
    for entry in load_glossary():
        names = [entry["canonical_name"].replace("_", " "), entry.get("display_name", "")] + entry["aliases"]
        for n in map(normalize_text, names):
            if q == n:
                return entry
            if n and (n in q or q in n) and best is None:
                best = entry
    return best


def explain_arca_concept(name: str, period: str | None = None, facts: list[RuleFact] | None = None) -> dict:
    entry = find_concept(name)
    if entry is None:
        return {
            "found": False,
            "message": (
                f"No tengo «{name}» en el glosario. Copiame el texto exacto que ves en ARCA "
                "y lo busco en la documentación oficial antes de cargar nada."
            ),
        }
    related = RELATED_FACTS.get(entry["canonical_name"], ())
    period_facts = [
        {"concept": f.concept.value, "value": str(f.value) if f.value is not None else None, "unit": f.unit,
         "vigencia": f"{f.effective_from}..{f.effective_to or ''}", "source_url": f.source_url}
        for f in (facts or []) if f.concept in related
    ]
    return {
        "found": True,
        "name": entry.get("display_name", entry["canonical_name"]),
        "explanation": entry["plain_explanation"],
        "required_inputs": entry["required_inputs"],
        "general_calculation": entry["general_calculation"],
        "classification": entry["remunerative_classification_if_verified"],
        "when_in_arca": entry["show_in_arca_when"],
        "cautions": entry["cautions"],
        "official_sources": entry["official_sources"],
        "ui_presence_verified": entry["ui_presence_verified"],
        "period": period,
        "period_facts": period_facts,
        "period_facts_note": None if period_facts else (
            f"No hay datos normativos verificados para {period} sobre este concepto; hay que buscarlos antes de cargarlo."
            if period else "Elegí un período para verificar la regla aplicable."
        ),
    }
