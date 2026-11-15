"""Redacción local de datos personales antes de enviar texto al LLM (PRD §7.2 y §11)."""
from __future__ import annotations

import re

PATTERNS: list[tuple[str, re.Pattern]] = [
    ("clave_fiscal", re.compile(r"(?i)\b(clave(\s+fiscal)?|contrase[nñ]a|password)\s*[:=]?\s*\S+")),
    ("cuit_cuil", re.compile(r"\b(20|23|24|25|26|27|30|33|34)-?\d{8}-?\d\b")),
    ("cuit_cuil", re.compile(r"(?i)\b(cuit|cuil)\s*[:#]?\s*[\d\-\. ]{8,14}")),
    ("dni", re.compile(r"(?i)\b(dni|documento|d\.n\.i\.)\s*[:#]?\s*\d{1,2}\.?\d{3}\.?\d{3}\b")),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+(\.[\w-]+)+\b")),
    ("telefono", re.compile(r"(?i)(\+54[\d\s\-]{8,15}|\b(tel[eé]fono|tel|cel|celular|whatsapp)\s*[:.]?\s*[\d\s\-]{8,15})")),
    ("domicilio", re.compile(r"(?i)\b(domicilio|direcci[oó]n|calle|av\.?|avenida)\s*[:]?\s+[A-ZÁÉÍÓÚÑa-záéíóúñ0-9 .]{2,40}?\s\d{1,5}\b")),
    # La palabra disparadora no distingue mayúsculas; el nombre propio sí debe empezar con mayúscula.
    ("nombre", re.compile(r"(?i:\b(nombre|apellido|se llama|trabajadora?\s*:))\s*[:]?\s*[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){0,3}")),
]

PLACEHOLDER = "[{kind} oculto]"


def redact(text: str) -> tuple[str, list[str]]:
    """Devuelve (texto_redactado, tipos_detectados)."""
    found: list[str] = []
    out = text or ""
    for kind, pat in PATTERNS:
        if pat.search(out):
            found.append(kind)
            out = pat.sub(PLACEHOLDER.format(kind=kind), out)
    return out, sorted(set(found))


def redaction_notice(kinds: list[str]) -> str | None:
    if not kinds:
        return None
    pretty = ", ".join(k.replace("_", "/") for k in kinds)
    return (
        f"Oculté localmente datos personales ({pretty}) antes de enviar tu mensaje. "
        "Cuando copies texto de ARCA, borrá nombres, CUIT/CUIL y domicilios."
    )


# Un número de 4 cifras que parece un año (19xx / 20xx) no se toma como importe.
ECONOMIC = re.compile(r"\$\s?\d|\b\d{1,3}(\.\d{3})+(,\d+)?\b|\b(?!(?:19|20)\d{2}\b)\d{4,}\b")


def contains_economic_data(text: str) -> bool:
    return bool(ECONOMIC.search(text or ""))
