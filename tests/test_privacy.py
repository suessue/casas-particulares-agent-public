import re
from pathlib import Path

from src.privacy import contains_economic_data, redact

ROOT = Path(__file__).resolve().parent.parent


def test_redacts_identifiers():
    text = ("Mi CUIT es 20-12345678-3, DNI 30.123.456, mail juan@example.com, tel: 11 5555 1234, "
            "domicilio: Av. Siempreviva 742, clave fiscal: Secreta123")
    out, kinds = redact(text)
    for leaked in ("12345678", "30.123.456", "juan@example.com", "5555", "Siempreviva", "Secreta123"):
        assert leaked not in out
    assert {"cuit_cuil", "dni", "email", "telefono", "domicilio", "clave_fiscal"} <= set(kinds)


def test_amounts_are_not_redacted():
    out, kinds = redact("80 horas a $ 5.000 y viáticos $ 12.000; total 1.200.000")
    assert "5.000" in out and "1.200.000" in out and kinds == []


def test_economic_detection():
    assert contains_economic_data("le pago $ 5.000 la hora")
    assert not contains_economic_data("¿qué es antigüedad?")


def test_ca13_no_forbidden_dependencies_or_code():
    reqs = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    for bad in ("playwright", "selenium", "sqlite", "pyautogui", "requests-html"):
        assert bad not in reqs
    code = "\n".join(p.read_text(encoding="utf-8").lower() for p in [*(ROOT / "src").rglob("*.py"), ROOT / "app.py"])
    for bad in ("playwright", "selenium", "sqlite3", "set_cookie", "webdriver"):
        assert bad not in code
    # Solo estos módulos pueden escribir archivos locales (caché público, trazas sin valores, checkpoint opt-in).
    writers = {"store.py", "tracing.py"}
    for path in [*(ROOT / "src").rglob("*.py"), ROOT / "app.py"]:
        txt = path.read_text(encoding="utf-8")
        if path.name not in writers:
            assert not re.search(r"write_text|write_bytes|open\([^)]*['\"][wa]", txt), f"{path.name} escribe archivos"


def test_name_trigger_needs_a_capitalised_name():
    assert redact("el nombre del concepto es antigüedad")[1] == []
    out, kinds = redact("se llama María Pérez")
    assert "María" not in out and kinds == ["nombre"]


def test_years_are_not_amounts_but_money_is():
    assert not contains_economic_data("liquidá noviembre de 2026")
    assert contains_economic_data("le pago 5000 la hora") and contains_economic_data("$ 2000")
