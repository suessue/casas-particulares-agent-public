"""Validación de fuentes y selección de hechos normativos por período.

Toda decisión sobre si un dato está "verificado" se toma acá, por software,
y no la toma el LLM.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse

from .catalog import normalize_jurisdiction, normalize_text  # noqa: F401 (normalize_text se reexporta)
from .schemas import CaseContext, Concept, LineStatus, ResearchStatus, RuleFact

ALLOWED_DOMAINS: tuple[str, ...] = (
    "arca.gob.ar",
    "argentina.gob.ar",
    "boletinoficial.gob.ar",
    "biblioteca.arca.gob.ar",
)

# Conceptos imprescindibles para considerar verificada la investigación de un período.
ESSENTIAL_CONCEPTS: dict[str, tuple[Concept, ...]] = {
    "hourly": (Concept.MIN_HOURLY_RATE,),
    "monthly": (Concept.MIN_MONTHLY_SALARY,),
}


def is_official_url(url: str, allowed: tuple[str, ...] = ALLOWED_DOMAINS) -> bool:
    """HTTPS y hostname exacto o subdominio de un dominio permitido."""
    try:
        parsed = urlparse(url.strip())
    except (ValueError, AttributeError):
        return False
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        return False
    host = parsed.hostname.lower().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in allowed)


def normalize_url(url: str) -> str:
    p = urlparse(url.strip())
    path = p.path.rstrip("/") or "/"
    query = f"?{p.query}" if p.query else ""
    return f"{p.scheme}://{(p.hostname or '').lower()}{path}{query}"


# Un hecho sin fecha de fin solo se da por vigente si es reciente respecto del período.
OPEN_ENDED_MAX_AGE_MONTHS = 6


def _months(period: str) -> int:
    y, m = period.split("-")
    return int(y) * 12 + int(m)


def staleness_reason(f: RuleFact, period: str) -> str | None:
    """Motivo por el que un hecho SIN fecha de fin no puede darse por verificado para el período."""
    if f.effective_to:
        return None
    if period > f.checked_at[:7]:
        return f"la fuente no fija fecha de fin y {period} es posterior a la consulta: puede publicarse una norma nueva"
    if _months(period) - _months(f.effective_from) > OPEN_ENDED_MAX_AGE_MONTHS:
        return (f"la fuente rige desde {f.effective_from} sin fecha de fin: "
                f"no se pudo confirmar que siga vigente en {period}")
    return None


def period_in_range(period: str, start: str, end: str | None) -> bool:
    """Los períodos AAAA-MM se comparan lexicográficamente sin ambigüedad."""
    return start <= period and (end is None or period <= end)


def validate_facts(
    facts: list[RuleFact], cited_urls: set[str], period: str
) -> tuple[list[RuleFact], list[dict]]:
    """Descarta hechos sin fuente oficial real, no citados por la búsqueda o fuera del período."""
    cited = {normalize_url(u) for u in cited_urls}
    kept: list[RuleFact] = []
    rejected: list[dict] = []
    for f in facts:
        reason = None
        if not f.source_url:
            reason = "sin URL de fuente"
        elif not is_official_url(f.source_url):
            reason = "la fuente no es un dominio oficial permitido (HTTPS)"
        elif normalize_url(f.source_url) not in cited:
            reason = "la URL no figura entre las fuentes devueltas por la búsqueda web"
        elif not f.effective_from:
            reason = "sin mes de vigencia"
        elif f.effective_to and f.effective_to < f.effective_from:
            reason = "vigencia inconsistente"
        elif not period_in_range(period, f.effective_from, f.effective_to):
            reason = f"vigencia {f.effective_from}..{f.effective_to or '∞'} no cubre {period}"
        elif f.concept != Concept.OTHER and f.unit != "text" and f.value is None:
            reason = "sin valor"
        if reason:
            rejected.append({"concept": f.concept.value, "source_url": f.source_url, "reason": reason})
        else:
            kept.append(f)
    return kept, rejected


def facts_for_period(facts: list[RuleFact], period: str) -> list[RuleFact]:
    return [f for f in facts if period_in_range(period, f.effective_from, f.effective_to)]


def _matches(f: RuleFact, ctx: CaseContext) -> tuple[bool, int]:
    """Indica si el hecho aplica al caso y qué tan específico es."""
    score = 0
    if f.category:
        a, b = normalize_text(f.category), normalize_text(ctx.task_category)
        if not (a == b or a in b or b in a):
            return False, 0
        score += 1
    if f.with_retirement is not None:
        if f.with_retirement != ctx.with_retirement:
            return False, 0
        score += 1
    if f.weekly_tranche is not None:
        if f.weekly_tranche != ctx.tranche:
            return False, 0
        score += 1
    if f.jurisdiction:
        # Comparación exacta sobre el nombre canónico: «Buenos Aires» no es CABA.
        a = normalize_jurisdiction(f.jurisdiction) or normalize_text(f.jurisdiction)
        b = normalize_jurisdiction(ctx.jurisdiction) or normalize_text(ctx.jurisdiction)
        if a != b:
            return False, 0
        score += 1
    return True, score


@dataclass
class FactSelection:
    status: LineStatus
    fact: RuleFact | None = None
    candidates: list[RuleFact] = field(default_factory=list)
    reason: str = ""

    @property
    def urls(self) -> list[str]:
        if self.fact:
            return [self.fact.source_url]
        return sorted({c.source_url for c in self.candidates})


def _selected(chosen: RuleFact, top: list[RuleFact], period: str, reason: str = "") -> FactSelection:
    """Verificado solo si el valor figura en el informe de la búsqueda y la vigencia es confiable."""
    doubts = [reason] if reason else []
    status = LineStatus.VERIFICADO
    if chosen.confidence == "low":
        status = LineStatus.ESTIMADO
        doubts.append(chosen.notes or "dato de baja confianza")
    stale = staleness_reason(chosen, period)
    if stale:
        status = LineStatus.ESTIMADO
        doubts.append(stale)
    return FactSelection(status, chosen, top, reason="; ".join(doubts))


def select_fact(facts: list[RuleFact], concept: Concept, ctx: CaseContext) -> FactSelection:
    """Elige el hecho aplicable a (concepto, período, contexto) o informa pendiente/conflicto."""
    pool = []
    for f in facts_for_period(facts, ctx.period):
        if f.concept != concept:
            continue
        ok, score = _matches(f, ctx)
        if ok:
            pool.append((score, f))
    if not pool:
        return FactSelection(LineStatus.PENDIENTE, reason=f"sin fuente oficial para {concept.value} en {ctx.period}")
    best = max(s for s, _ in pool)
    top = [f for s, f in pool if s == best]
    values = {f.value for f in top}
    if len(values) == 1:
        chosen = max(top, key=lambda f: f.published_at or "")
        return _selected(chosen, top, ctx.period)
    # Valores distintos: la publicación más reciente (p. ej. rectificatoria) prevalece
    # solo si todas tienen fecha y la más reciente es única.
    dated = [f for f in top if f.published_at]
    if len(dated) == len(top):
        latest = max(f.published_at for f in dated)
        newest = [f for f in dated if f.published_at == latest]
        if len({f.value for f in newest}) == 1:
            return _selected(newest[0], top, ctx.period,
                             reason=f"prevalece la publicación del {latest} (posible rectificación)")
    return FactSelection(LineStatus.CONFLICTO, None, top, reason=f"fuentes contradictorias para {concept.value}")


def aggregate_status(facts: list[RuleFact], ctx: CaseContext, search_performed: bool) -> ResearchStatus:
    if not search_performed or not facts:
        return ResearchStatus.SIN_FUENTES
    essential = ESSENTIAL_CONCEPTS[ctx.payment_mode]
    selections = [select_fact(facts, c, ctx) for c in essential]
    if any(s.status == LineStatus.CONFLICTO for s in selections):
        return ResearchStatus.CONFLICTO
    if all(s.status == LineStatus.VERIFICADO for s in selections):
        return ResearchStatus.VERIFICADO
    return ResearchStatus.PARCIAL
