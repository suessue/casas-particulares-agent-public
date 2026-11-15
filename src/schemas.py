"""Modelos Pydantic efímeros (solo viven en memoria de la sesión).

Importes siempre en Decimal. Un valor desconocido es None, nunca cero.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator

PERIOD_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def validate_period(value: str) -> str:
    if not PERIOD_RE.match(value or ""):
        raise ValueError("El período debe tener formato AAAA-MM")
    return value


class ResearchStatus(str, Enum):
    """Estado de la investigación normativa de un período (PRD §7.3)."""

    VERIFICADO = "VERIFICADO"
    PARCIAL = "PARCIAL"
    SIN_FUENTES = "SIN_FUENTES"
    CONFLICTO = "CONFLICTO"


class LineStatus(str, Enum):
    """Estado de cada línea / concepto liquidado (PRD §5)."""

    VERIFICADO = "verificado"
    ESTIMADO = "estimado"
    PENDIENTE = "pendiente"
    CONFLICTO = "conflicto"
    NO_APLICA = "no_aplica"


class Concept(str, Enum):
    """Vocabulario canónico de hechos normativos que el calculador sabe usar."""

    MIN_HOURLY_RATE = "min_hourly_rate"  # mínimo por hora (ARS/h)
    MIN_MONTHLY_SALARY = "min_monthly_salary"  # mínimo mensual (ARS/mes)
    SENIORITY_PCT_PER_YEAR = "seniority_pct_per_year"  # % por año de antigüedad
    UNFAVORABLE_ZONE_PCT = "unfavorable_zone_pct"  # % zona desfavorable (por jurisdicción)
    ONE_OFF_NON_REM_SUM = "one_off_non_rem_sum"  # suma no remunerativa por única vez
    NON_REM_SUM_HOURLY = "non_rem_sum_hourly"  # suma no remunerativa por hora
    NON_REM_SUM_MONTHLY = "non_rem_sum_monthly"  # suma no remunerativa mensual
    EMPLOYER_CONTRIBUTION = "employer_contribution"  # contribución patronal (por tramo)
    WORKER_CONTRIBUTION = "worker_contribution"  # aporte del trabajador (por tramo)
    ART = "art"  # cuota ART (por tramo)
    OVERTIME_RULE = "overtime_rule"  # recargos horas extra (50/100)
    OTHER = "other"  # se conserva solo como nota


class WeeklyTranche(str, Enum):
    """Tramos de horas semanales usados por las tablas de aportes/contribuciones."""

    LT12 = "lt12"  # menos de 12 h semanales
    H12_16 = "12to16"  # de 12 a menos de 16
    GTE16 = "gte16"  # 16 o más


def weekly_tranche(weekly_hours: Decimal) -> WeeklyTranche:
    if weekly_hours < 12:
        return WeeklyTranche.LT12
    if weekly_hours < 16:
        return WeeklyTranche.H12_16
    return WeeklyTranche.GTE16


class CaseContext(BaseModel):
    period: str  # AAAA-MM de la prestación
    task_category: str
    with_retirement: bool
    payment_mode: Literal["hourly", "monthly"]
    weekly_hours: Decimal = Field(gt=0, le=Decimal("168"))
    jurisdiction: str
    entry_date: date | None = None

    @field_validator("period")
    @classmethod
    def _check_period(cls, v: str) -> str:
        return validate_period(v)

    @property
    def tranche(self) -> WeeklyTranche:
        return weekly_tranche(self.weekly_hours)

    def cache_key(self) -> tuple:
        """Clave del caché normativo: período + contexto legal relevante."""
        return (
            self.period,
            self.task_category.strip().lower(),
            self.with_retirement,
            self.payment_mode,
            self.jurisdiction.strip().lower(),
            self.tranche.value,
        )


class AdditionalItem(BaseModel):
    label: str
    amount: Decimal | None = None
    kind: Literal["addition", "deduction"] = "addition"
    remunerative: bool | None = None  # None = no determinado


class Inputs(BaseModel):
    hourly_rate: Decimal | None = Field(default=None, ge=0)
    monthly_salary: Decimal | None = Field(default=None, ge=0)
    planned_monthly_hours: Decimal | None = Field(default=None, ge=0)
    actual_monthly_hours: Decimal | None = Field(default=None, ge=0)
    overtime_50_hours: Decimal = Field(default=Decimal("0"), ge=0)
    overtime_100_hours: Decimal = Field(default=Decimal("0"), ge=0)
    travel_amount: Decimal | None = Field(default=None, ge=0)
    additional_items: list[AdditionalItem] = Field(default_factory=list)
    # SAC: requiere la mejor remuneración mensual del semestre y días trabajados
    include_sac: bool = False
    sac_best_semester_salary: Decimal | None = Field(default=None, ge=0)
    sac_days_worked_in_semester: int | None = Field(default=None, ge=0, le=184)
    # Situaciones que requieren revisión manual
    holidays_worked_hours: Decimal = Field(default=Decimal("0"), ge=0)
    absence_notes: str | None = None
    # Declaraciones de la persona: permiten cerrar la liquidación cuando el concepto no corresponde
    no_seniority: bool = False  # sin adicional por antigüedad (menos de un año)
    no_unfavorable_zone: bool = False  # no corresponde zona desfavorable


class RuleFact(BaseModel):
    """Hecho normativo extraído de una fuente oficial (PRD §7.2 paso 4)."""

    concept: Concept
    value: Decimal | None
    unit: Literal["ARS", "ARS/h", "ARS/mes", "pct", "text"]
    effective_from: str  # AAAA-MM
    effective_to: str | None = None  # AAAA-MM inclusive; None = sin fecha de fin conocida
    payment_period: str | None = None
    category: str | None = None  # None = aplica a todas
    with_retirement: bool | None = None
    weekly_tranche: WeeklyTranche | None = None
    jurisdiction: str | None = None
    source_title: str
    source_url: str
    published_at: str | None = None
    checked_at: str
    confidence: Literal["high", "medium", "low"] = "medium"
    notes: str | None = None

    @field_validator("effective_from")
    @classmethod
    def _from(cls, v: str) -> str:
        return validate_period(v)

    @field_validator("effective_to")
    @classmethod
    def _to(cls, v: str | None) -> str | None:
        return validate_period(v) if v else v


class SourceRef(BaseModel):
    url: str
    title: str | None = None
    official: bool = False


class ResearchResult(BaseModel):
    period: str
    context_key: list
    status: ResearchStatus
    facts: list[RuleFact] = Field(default_factory=list)
    rejected: list[dict] = Field(default_factory=list)  # hechos descartados y motivo
    sources: list[SourceRef] = Field(default_factory=list)
    checked_at: str
    search_performed: bool
    warnings: list[str] = Field(default_factory=list)
    summary: str | None = None


class PayrollLine(BaseModel):
    code: str
    label: str
    amount: Decimal | None
    calculation_explanation: str
    verification_status: LineStatus
    evidence_urls: list[str] = Field(default_factory=list)
    group: Literal["remuneration", "non_remunerative", "other_disbursement", "employer_charge", "worker_deduction", "info"] = "remuneration"
    essential: bool = False  # si queda pendiente, la liquidación no puede quedar completa
    period: str | None = None


class PayrollResult(BaseModel):
    period: str
    lines: list[PayrollLine]
    alerts: list[str] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    gross_remuneration: Decimal | None = None
    non_remunerative_total: Decimal | None = None
    other_disbursements: Decimal | None = None
    employer_charges: Decimal | None = None
    worker_deductions: Decimal | None = None
    net_to_worker: Decimal | None = None
    total_employer_cost: Decimal | None = None
    partial: bool = True  # True = hay partidas pendientes ⇒ costo parcial

    @property
    def can_be_complete(self) -> bool:
        return not any(
            l.essential and l.verification_status in (LineStatus.PENDIENTE, LineStatus.CONFLICTO)
            for l in self.lines
        )
