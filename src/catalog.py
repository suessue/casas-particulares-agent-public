"""Listas cerradas de categorías y jurisdicciones, compartidas por la interfaz y el agente.

El agente solo puede guardar en el caso un valor canónico de estas listas: así lo que
entiende el chat y lo que muestra la ficha nunca difieren.
"""
from __future__ import annotations

import unicodedata

CATEGORIES: tuple[str, ...] = (
    "Personal para tareas generales",
    "Asistencia y cuidado de personas",
    "Personal para tareas específicas",
    "Caseros/as",
    "Supervisor/a",
)

CABA = "Ciudad Autónoma de Buenos Aires"
JURISDICTIONS: tuple[str, ...] = (
    CABA, "Buenos Aires", "Catamarca", "Chaco", "Chubut", "Córdoba", "Corrientes",
    "Entre Ríos", "Formosa", "Jujuy", "La Pampa", "La Rioja", "Mendoza", "Misiones", "Neuquén", "Río Negro",
    "Salta", "San Juan", "San Luis", "Santa Cruz", "Santa Fe", "Santiago del Estero", "Tierra del Fuego", "Tucumán",
)

_CATEGORY_ALIASES = {
    "ninera": CATEGORIES[1], "cuidadora": CATEGORIES[1], "cuidador": CATEGORIES[1], "cuidado": CATEGORIES[1],
    "empleada domestica": CATEGORIES[0], "limpieza": CATEGORIES[0],
    "casera": CATEGORIES[3], "supervisora": CATEGORIES[4],
}
_JURISDICTION_ALIASES = {
    "caba": CABA, "c.a.b.a.": CABA, "capital federal": CABA, "ciudad de buenos aires": CABA,
    "provincia de buenos aires": "Buenos Aires", "pba": "Buenos Aires",
}


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    nfkd = unicodedata.normalize("NFKD", value)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()


def _canonical(value: str | None, options: tuple[str, ...], aliases: dict[str, str]) -> str | None:
    q = normalize_text(value)
    if not q:
        return None
    for o in options:
        if normalize_text(o) == q:
            return o
    if q in aliases:
        return aliases[q]
    hits = [o for o in options if q in normalize_text(o) or normalize_text(o) in q]
    return hits[0] if len(hits) == 1 else None  # ambiguo o desconocido: no se adivina


def normalize_category(value: str | None) -> str | None:
    return _canonical(value, CATEGORIES, _CATEGORY_ALIASES)


def normalize_jurisdiction(value: str | None) -> str | None:
    return _canonical(value, JURISDICTIONS, _JURISDICTION_ALIASES)
