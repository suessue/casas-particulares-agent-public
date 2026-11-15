"""Proveedor de DEMOSTRACIÓN (LLM_PROVIDER=demo): corre sin clave de API y sin red.

Sirve para el plan B de la demo y para que cualquiera que clone el repositorio pueda recorrer el
flujo principal. NO consulta normativa real: usa una búsqueda simulada con valores FICTICIOS y una
URL oficial inventada, y un «modelo» por reglas que reconoce unas pocas frases del guion. La app lo
avisa en pantalla. Para evaluar calidad de un LLM real hay que usar anthropic, openai o gemini.
"""
from __future__ import annotations

import json
import re
from typing import Any

from .base import ChatTurn, ToolCall, ToolSpec, WebSearchOutcome

DEMO_URL = "https://www.argentina.gob.ar/normativa/nacional/demo-ficticia/texto"
DEMO_NOTICE = (
    "MODO DEMO: sin conexión a un LLM ni a fuentes oficiales. La normativa y la «IA» son simuladas "
    "y los valores son ficticios."
)

_MONTHS = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
           "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
_MONEY = r"\$\s?(\d{1,3}(?:\.\d{3})+|\d+)"


def _num(s: str) -> str:
    return s.replace(".", "")


def _facts(period: str) -> list[dict]:
    def f(concept, value, unit, **kw):
        return {"concept": concept, "value": value, "unit": unit, "effective_from": period, "effective_to": period,
                "source_title": "Resolución ficticia (demo)", "source_url": DEMO_URL, **kw}

    return [
        f("min_hourly_rate", "4400", "ARS/h"),
        {**f("employer_contribution", "1000", "ARS", weekly_tranche="gte16"), "effective_from": "2026-01", "effective_to": None},
        {**f("art", "500", "ARS", weekly_tranche="gte16"), "effective_from": "2026-01", "effective_to": None},
        {**f("worker_contribution", "800", "ARS", weekly_tranche="gte16"), "effective_from": "2026-01", "effective_to": None},
    ]


class DemoProvider:
    name = "demo"
    model = "demo-simulado"

    # ---- búsqueda y extracción simuladas
    def web_search(self, system: str, prompt: str, allowed_domains: list[str]) -> WebSearchOutcome:
        m = re.search(r"\((\d{4}-\d{2})\)", prompt)
        facts = _facts(m.group(1) if m else "2026-11")
        values = ", ".join(f"{x['concept']}: {x['value']}" for x in facts)
        return WebSearchOutcome(search_performed=True, text=f"Informe ficticio de demostración. {values}",
                                source_urls=[DEMO_URL], raw_event_types=["demo_search"])

    def complete_json(self, system: str, prompt: str) -> Any:
        m = re.search(r"Período objetivo: (\d{4}-\d{2})", prompt)
        return {"facts": _facts(m.group(1) if m else "2026-11"), "summary": "ficticio (demo)"}

    # ---- «modelo» por reglas
    def chat(self, system: str, messages: list[dict], tools: list[ToolSpec]) -> ChatTurn:
        last = messages[-1]
        if last["role"] == "tool":
            return self._after_tools(messages)
        text = (last.get("content") or "").lower()
        n = len(messages)

        def call(name: str, args: dict) -> ChatTurn:
            return ChatTurn("", [ToolCall(f"demo-{n}", name, args)])

        if any(k in text for k in ("liquid", "cuánto", "cuanto", "presupuest", "costar")):
            args: dict = {"context": {}, "inputs": {}}
            mo = re.search(r"(" + "|".join(_MONTHS) + r")(?:\s+de)?\s+(20\d{2})", text)
            if mo:
                args["context"]["period"] = f"{mo.group(2)}-{_MONTHS[mo.group(1)]:02d}"
            h = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:horas|hs|h)\b", text)
            if h:
                args["inputs"]["actual_monthly_hours"] = h.group(1).replace(",", ".")
            r = re.search(r"a\s+" + _MONEY, text)
            if r:
                args["inputs"]["hourly_rate"] = _num(r.group(1))
            v = re.search(_MONEY + r"\s+de\s+vi[aá]ticos", text)
            if v:
                args["inputs"]["travel_amount"] = _num(v.group(1))
            tool = "estimate_monthly_cost" if any(k in text for k in ("cuánto", "cuanto", "presupuest", "costar")) else "calculate_payroll"
            return call(tool, args)
        if "aprobaci" in text or "aprobar" in text:
            return call("propose_arca_summary", {})
        if "arca me propone" in text or "me propone" in text:
            m = re.search(_MONEY, text)
            return call("compare_arca_suggestion", {"concept": "antigüedad", "arca_amount": _num(m.group(1)) if m else None})
        if "estoy en" in text:
            return call("get_arca_next_step", {"visible_text": last.get("content", "")})
        if "qué es" in text or "que es" in text:
            return call("explain_arca_concept", {"name": last.get("content", "").rstrip("?")})
        return ChatTurn(DEMO_NOTICE + " Probá con: «Liquidá noviembre de 2026: trabajó 80 horas a $ 5.000, con "
                        "$ 12.000 de viáticos, y dejá lista la aprobación para ARCA».")

    def _after_tools(self, messages: list[dict]) -> ChatTurn:
        tools: list[dict] = []
        for m in reversed(messages):
            if m["role"] == "tool":
                tools.append(m)
            else:
                break
        t = tools[0]
        try:
            res = json.loads(t["content"])
        except ValueError:
            res = {}
        name = t.get("name")
        if res.get("status") == "missing_data":
            return ChatTurn(f"Para seguir me faltan estos datos: {', '.join(map(str, res.get('missing', [])))}. "
                            "Completalos en la ficha o decímelos.")
        if res.get("status") in ("consent_required", "invalid_data", "error", "cannot_propose"):
            return ChatTurn(res.get("message") or "No pude completar el pedido; revisá los datos de la ficha.")
        # Si el mensaje del usuario pedía dejar lista la aprobación, se encadena la propuesta.
        asked = next((m for m in reversed(messages) if m["role"] == "user"), {"content": ""})
        wants_approval = "aprobaci" in (asked.get("content") or "").lower()
        proposed = any(m.get("name") == "propose_arca_summary" for m in messages if m["role"] == "tool")
        if name in ("calculate_payroll", "estimate_monthly_cost") and wants_approval and not proposed and name == "calculate_payroll":
            return ChatTurn("", [ToolCall(f"demo-{len(messages)}", "propose_arca_summary", {})])
        if name == "propose_arca_summary":
            return ChatTurn("Dejé la propuesta pendiente: revisá el resumen y decidí si aprobás, modificás o rechazás. " + DEMO_NOTICE)
        if name in ("calculate_payroll", "estimate_monthly_cost"):
            return ChatTurn("Listo: el detalle por concepto está en la pantalla, con base, regla y fuente de cada línea; "
                            "lo no verificado figura como pendiente. " + DEMO_NOTICE)
        if name == "compare_arca_suggestion":
            return ChatTurn("Comparé el importe de ARCA con el calculado. Antes de aceptarlo o editarlo, revisemos la fecha "
                            "de ingreso y los años computables; no lo cambies sin confirmar la causa.")
        return ChatTurn(str(res.get("message") or res.get("explanation") or res.get("instruction") or
                            "Seguimos paso a paso: contame qué ves en la pantalla de ARCA."))
