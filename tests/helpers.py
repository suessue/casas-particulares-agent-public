"""Datos ficticios para tests. Los valores NO son normativa real."""
from __future__ import annotations

from decimal import Decimal

from src.schemas import CaseContext, Concept, RuleFact

OFFICIAL = "https://www.argentina.gob.ar/normativa/nacional/norma-ficticia/texto"
OFFICIAL_2 = "https://www.boletinoficial.gob.ar/detalleAviso/primera/ficticio"


def ctx(period: str = "2026-11", **kw) -> CaseContext:
    data = dict(
        period=period, task_category="Personal para tareas generales", with_retirement=True,
        payment_mode="hourly", weekly_hours=Decimal("20"), jurisdiction="Ciudad de Buenos Aires",
    )
    data.update(kw)
    return CaseContext(**data)


def fact(concept: Concept, value: str | None, frm: str, to: str | None = None, **kw) -> RuleFact:
    data = dict(
        concept=concept, value=Decimal(value) if value is not None else None,
        unit=kw.pop("unit", "ARS/h"), effective_from=frm, effective_to=to,
        source_title="Resolución ficticia", source_url=kw.pop("source_url", OFFICIAL),
        checked_at="2026-11-10T10:00", confidence=kw.pop("confidence", "high"),
    )
    data.update(kw)
    return RuleFact(**data)
