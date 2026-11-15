"""Prueba de integración REAL (CA-10 / CA-11). Requiere clave en .env.

Ejecutar:  pytest -m integration -s
Usa solo datos ficticios y no identificatorios.
"""
import os
from decimal import Decimal

import pytest
from dotenv import load_dotenv

from src.evidence import is_official_url
from src.llm.factory import get_provider
from src.research import research_rules
from src.schemas import CaseContext, ResearchStatus

load_dotenv()

pytestmark = pytest.mark.integration

PROVIDER = (os.getenv("LLM_PROVIDER") or "anthropic").lower()
_KEY_VAR = {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY"}.get(PROVIDER, "ANTHROPIC_API_KEY")
HAS_KEY = bool(os.getenv(_KEY_VAR) or (PROVIDER == "gemini" and os.getenv("GOOGLE_API_KEY")))

CTX = CaseContext(period="2026-11", task_category="Personal para tareas generales", with_retirement=True,
                  payment_mode="hourly", weekly_hours=Decimal("20"), jurisdiction="Ciudad Autónoma de Buenos Aires")


@pytest.mark.skipif(not HAS_KEY, reason="sin clave de API configurada")
def test_ca10_real_web_search_returns_official_urls():
    res = research_rules(CTX, get_provider())
    print(f"\nEstado: {res.status.value} · consulta: {res.checked_at}")
    for s in res.sources:
        print(("  [oficial] " if s.official else "  [otra]   ") + s.url)
    for f in res.facts:
        print(f"  {f.concept.value}: {f.value} {f.unit} ({f.effective_from}..{f.effective_to}) {f.source_url}")
    for r in res.rejected:
        print("  descartado:", r)
    assert res.search_performed, res.warnings
    assert any(is_official_url(s.url) for s in res.sources)
    assert res.checked_at
    assert all(is_official_url(f.source_url) for f in res.facts)


def test_ca11_invalid_key_fails_explicitly(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-invalida")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-invalida")
    monkeypatch.setenv("GEMINI_API_KEY", "invalida")
    monkeypatch.setenv("GEMINI_MODEL", os.getenv("GEMINI_MODEL") or "gemini-test")
    monkeypatch.setenv("OPENAI_MODEL", os.getenv("OPENAI_MODEL") or "gpt-test")
    monkeypatch.setenv("ANTHROPIC_MODEL", os.getenv("ANTHROPIC_MODEL") or "claude-test")
    res = research_rules(CTX, get_provider())
    assert res.status == ResearchStatus.SIN_FUENTES
    assert not res.search_performed and res.facts == []
    assert "falló" in res.warnings[0]
