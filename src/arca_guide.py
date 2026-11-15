"""Flujo C — acompañamiento "telefónico" para emitir el recibo en ARCA.

El asistente no ve la pantalla ni hace clic: devuelve el próximo paso textual.
Pasos confirmados por la guía/normativa oficial (RG ARCA 5912/2026 art. 14 y
micrositio de Recibo Asistido). El menú de «Adicionales y Descuentos» NO está
documentado exhaustivamente: nunca se listan opciones inventadas.
"""
from __future__ import annotations

import re
from decimal import Decimal
from enum import Enum

from .evidence import normalize_text
from .formatting import ars

ARCA_PORTAL_URL = "https://www.arca.gob.ar/casasparticulares/"


class ArcaStep(str, Enum):
    START = "start"
    LOGIN = "login"
    SELECT_WORKER = "select_worker"
    GENERATE_RECEIPT = "generate_receipt"
    REVIEW_DATA = "review_data"
    PERIOD_MODE_PAY_HOURS = "period_mode_pay_hours"
    REVIEW_SUGGESTIONS = "review_suggestions"
    ADDITIONALS_DISCOUNTS = "additionals_discounts"
    REVIEW_TOTAL = "review_total"
    DOWNLOAD = "download"
    DONE = "done"


ORDER = list(ArcaStep)

STEP_TITLES = {
    ArcaStep.START: "Antes de empezar",
    ArcaStep.LOGIN: "Ingreso con Clave Fiscal",
    ArcaStep.SELECT_WORKER: "Elegir a la persona trabajadora",
    ArcaStep.GENERATE_RECEIPT: "Generar recibo de sueldo",
    ArcaStep.REVIEW_DATA: "Revisar datos laborales",
    ArcaStep.PERIOD_MODE_PAY_HOURS: "Período, modalidad, remuneración y horas",
    ArcaStep.REVIEW_SUGGESTIONS: "Importes sugeridos por ARCA",
    ArcaStep.ADDITIONALS_DISCOUNTS: "Adicionales y Descuentos",
    ArcaStep.REVIEW_TOTAL: "Revisión final del total",
    ArcaStep.DOWNLOAD: "Consultar / descargar el recibo",
    ArcaStep.DONE: "Fin del acompañamiento",
}

# (dónde estás, qué significa, qué cargar, qué verificar, una acción)
STEPS: dict[ArcaStep, dict] = {
    ArcaStep.START: dict(
        where="Todavía no entraste al portal.",
        meaning="Vas a usar el servicio oficial «Personal de Casas Particulares». Yo no entro ni hago clic: te acompaño.",
        load="Tené a mano el resumen aprobado de esta app.",
        verify="Confirmá que el resumen esté aprobado y sin partidas pendientes, o que sepas cuáles faltan.",
        action=f"Abrí el portal oficial ({ARCA_PORTAL_URL}) en otra pestaña.",
        confirmed=True,
    ),
    ArcaStep.LOGIN: dict(
        where="Ingreso a ARCA.",
        meaning="El ingreso es con tu CUIT y Clave Fiscal, directamente en ARCA. No me compartas la clave.",
        load="Tu Clave Fiscal, solo en el sitio oficial.",
        verify="Que la dirección del navegador sea de arca.gob.ar.",
        action="Ingresá al servicio «Personal de Casas Particulares».",
        confirmed=True,
    ),
    ArcaStep.SELECT_WORKER: dict(
        where="Listado de personas trabajadoras.",
        meaning="ARCA muestra las relaciones laborales registradas a tu nombre.",
        load="Nada todavía; solo elegir a la persona correspondiente.",
        verify="Que sea la relación laboral correcta (no me pases su nombre ni CUIL).",
        action="Seleccioná a la persona trabajadora.",
        confirmed=True,
    ),
    ArcaStep.GENERATE_RECEIPT: dict(
        where="Opciones de la relación laboral.",
        meaning="Desde ahí se emite el recibo electrónico oficial.",
        load="Nada todavía.",
        verify="Que estés en la relación laboral correcta.",
        action="Elegí «Generar recibo de sueldo».",
        confirmed=True,
    ),
    ArcaStep.REVIEW_DATA: dict(
        where="Datos de identificación y laborales.",
        meaning="ARCA muestra los datos registrados (categoría, fecha de ingreso, domicilio de prestación). De ellos dependen los importes que sugiere.",
        load="Nada; solo lectura.",
        verify="Que categoría, modalidad y fecha de ingreso coincidan con el resumen. Si algo difiere, frená y contame qué ves (sin datos personales).",
        action="Revisá esos datos y avanzá cuando coincidan.",
        confirmed=True,
    ),
    ArcaStep.PERIOD_MODE_PAY_HOURS: dict(
        where="Carga de período, modalidad, remuneración y horas.",
        meaning="Período a liquidar = mes de la prestación. Modalidad = por hora o mensual. Remuneración = básico del resumen. Horas = horas ordinarias trabajadas en el mes.",
        load="Los valores del resumen aprobado: período, modalidad, remuneración básica y horas.",
        verify="Que el período sea el del trabajo (no el del pago) y que la remuneración no incluya viáticos ni sumas no remunerativas.",
        action="Completá período a liquidar, modalidad de liquidación, remuneración y cantidad de horas.",
        confirmed=True,
    ),
    ArcaStep.REVIEW_SUGGESTIONS: dict(
        where="Importes sugeridos por ARCA (Recibo Asistido).",
        meaning="ARCA puede proponer importes como antigüedad, zona desfavorable o SAC. Es una sugerencia que podés aceptar o corregir.",
        load="Nada todavía: primero comparamos.",
        verify="Pasame el importe que propone ARCA para cada concepto (sin datos personales) y lo comparo con el resumen.",
        action="Decime qué conceptos e importes te sugiere ARCA.",
        confirmed=True,
    ),
    ArcaStep.ADDITIONALS_DISCOUNTS: dict(
        where="Sección «Adicionales y Descuentos».",
        meaning="Ahí se agregan conceptos que no calcula ARCA automáticamente. No tengo la lista oficial completa de opciones, así que trabajamos con lo que vos ves.",
        load="Solo los conceptos que correspondan y estén verificados en el resumen.",
        verify="No cargues nada que no hayamos verificado juntos.",
        action="Copiame el nombre exacto de las opciones que ves en el menú.",
        confirmed=False,
    ),
    ArcaStep.REVIEW_TOTAL: dict(
        where="Revisión final antes de generar.",
        meaning="Es el último control: lo que confirmes queda en el recibo oficial.",
        load="Nada nuevo.",
        verify="Que el total coincida con el resumen o que entiendas cada diferencia. Si queda alguna duda, frenamos acá.",
        action="Cuando lo hayas revisado, sos vos quien decide si pulsa «Generar recibo de sueldo» en ARCA.",
        confirmed=True,
    ),
    ArcaStep.DOWNLOAD: dict(
        where="Recibo generado en ARCA.",
        meaning="El recibo electrónico queda en ARCA. No es lo mismo que el comprobante de pago.",
        load="Nada.",
        verify="Que el recibo figure en ARCA con el período correcto. No hace falta subirlo a esta app.",
        action="Consultalo o descargalo desde la opción de recibos de ARCA.",
        confirmed=True,
    ),
    ArcaStep.DONE: dict(
        where="Fin.",
        meaning="El recibo y el pago existen solo en ARCA y en tu medio de pago; esta app no los registra.",
        load="Nada.",
        verify="Recordá que el pago y los aportes se gestionan aparte.",
        action="Si querés, empezamos otra consulta.",
        confirmed=True,
    ),
}

# Palabras clave para inferir la pantalla a partir de lo que describe la persona.
_STEP_KEYWORDS: list[tuple[ArcaStep, tuple[str, ...]]] = [
    (ArcaStep.ADDITIONALS_DISCOUNTS, ("adicionales y descuentos", "adicionales", "descuentos")),
    (ArcaStep.REVIEW_SUGGESTIONS, ("sugiere", "sugerido", "propone", "importe sugerido", "recibo asistido")),
    (ArcaStep.PERIOD_MODE_PAY_HOURS, ("periodo a liquidar", "modalidad de liquidacion", "cantidad de horas")),
    (ArcaStep.REVIEW_TOTAL, ("total", "confirmar", "revisar el total")),
    (ArcaStep.DOWNLOAD, ("descargar", "recibo generado", "ya lo genere", "ya genere")),
    (ArcaStep.GENERATE_RECEIPT, ("generar recibo",)),
    (ArcaStep.REVIEW_DATA, ("datos laborales", "datos de identificacion")),
    (ArcaStep.SELECT_WORKER, ("seleccionar", "trabajador", "trabajadora")),
    (ArcaStep.LOGIN, ("clave fiscal", "login", "ingresar")),
]

_DONE_WORDS = re.compile(r"^\s*(ya\s+est[aá]|listo|hecho|ok|dale|ya\s+lo\s+hice)\b", re.I)


def detect_step(visible_text: str | None, current: ArcaStep) -> ArcaStep:
    """Infiere la pantalla; si la persona dice «ya está», avanza un paso."""
    if not visible_text:
        return current
    if _DONE_WORDS.match(visible_text):
        idx = ORDER.index(current)
        return ORDER[min(idx + 1, len(ORDER) - 1)]
    t = normalize_text(visible_text)
    for step, kws in _STEP_KEYWORDS:
        if any(k in t for k in kws):
            return step
    return current


def get_arca_next_step(arca_step: ArcaStep | str, visible_text: str | None = None, approved_summary: str | None = None) -> dict:
    current = ArcaStep(arca_step)
    step = detect_step(visible_text, current)
    s = STEPS[step]
    out = {
        "step": step.value,
        "title": STEP_TITLES[step],
        "where": s["where"],
        "meaning": s["meaning"],
        "what_to_load": s["load"],
        "what_to_verify": s["verify"],
        "next_action": s["action"],
        "closing": "Avisame qué te aparece después.",
        "confirmed_by_official_guide": s["confirmed"],
        "has_approved_summary": bool(approved_summary),
    }
    if step in (ArcaStep.PERIOD_MODE_PAY_HOURS, ArcaStep.REVIEW_TOTAL) and not approved_summary:
        out["warning"] = "Todavía no aprobaste los valores. Antes de cargar, revisá y aprobá el resumen (o seguí sabiendo que es un borrador no validado)."
    if not s["confirmed"]:
        out["note"] = "Este paso no está documentado en detalle en las fuentes oficiales; me guío por lo que vos me describís."
    return out


def compare_arca_suggestion(
    concept: str, arca_amount: Decimal | None, calculated_amount: Decimal | None, has_verified_evidence: bool = False
) -> dict:
    """Compara la sugerencia de ARCA con el cálculo propio. Nunca ordena rechazar sin causa comprobada."""
    if arca_amount is None:
        return {"status": "need_arca_amount",
                "message": f"Pasame el importe que ARCA propone para «{concept}» (solo el número, sin datos personales)."}
    if calculated_amount is None:
        return {
            "status": "no_own_calculation",
            "message": (
                f"ARCA propone {ars(arca_amount)} para «{concept}», pero yo no tengo un cálculo verificado para compararlo. "
                "No lo cambies a ciegas: revisemos los datos que usa ARCA (fecha de ingreso, base, zona, semestre)."
            ),
            "recommended_action": "revisar",
        }
    diff = arca_amount - calculated_amount
    if diff == 0:
        return {"status": "match", "difference": "0",
                "message": f"Coincide: ARCA y el resumen dan {ars(arca_amount)} para «{concept}».",
                "recommended_action": "aceptar_si_los_datos_registrados_son_correctos"}
    causes = {
        "antiguedad": ["fecha de ingreso registrada en ARCA distinta", "años computables diferentes", "base de cálculo distinta"],
        "zona desfavorable": ["domicilio de prestación registrado", "porcentaje o base distinta"],
        "sac": ["remuneraciones del semestre que tiene ARCA", "días trabajados en el semestre", "mejor remuneración considerada"],
    }
    key = normalize_text(concept)
    likely = next((v for k, v in causes.items() if normalize_text(k) in key),
                  ["datos precargados en ARCA", "base de cálculo", "mínimo vigente del período"])
    small = abs(diff) <= Decimal("1.00")
    return {
        "status": "rounding" if small else "difference",
        "difference": str(diff),
        "arca_amount": str(arca_amount),
        "calculated_amount": str(calculated_amount),
        "possible_causes": ["redondeo"] if small else likely,
        "recommended_action": (
            "aceptar_redondeo" if small else
            ("revisar_datos_y_corregir_si_se_confirma_la_causa" if has_verified_evidence else "revisar_antes_de_decidir")
        ),
        "message": (
            f"ARCA propone {ars(arca_amount)} y el resumen calcula {ars(calculated_amount)} para «{concept}» "
            f"(diferencia {ars(diff)}). "
            + ("Es una diferencia de redondeo." if small else
               "Antes de aceptar o editar, revisemos: " + "; ".join(likely) + ". No la rechaces sin confirmar la causa.")
        ),
    }


# La negativa solo corresponde si el pedido es operar ARCA, el recibo o el pago: «hacé la cuenta vos»
# es un pedido de cálculo legítimo y debe llegar al modelo.
_VERB = r"\b(gener[aá]|emit[ií]|hac[eé]|carg[aá]|complet[aá]|descarg[aá]|present[aá])(lo|la|me|melo|mela)?\b"
_OBJECT = r"\b(recibo|arca|portal|clave fiscal|vep)\b"
_WHO = r"\b(por m[ií]|vos)\b"
_AUTOMATION = re.compile(
    rf"{_VERB}.{{0,40}}{_OBJECT}.{{0,40}}{_WHO}|{_VERB}.{{0,20}}{_WHO}.{{0,40}}{_OBJECT}|"
    r"\b(entr[aá]|ingres[aá]|logue[aá]te)\b.{0,20}\b(a|en)\s+arca\b|"
    r"\bpag[aá](lo|le)\b.{0,30}\b(por m[ií]|vos)\b|\bpag[aá]\b.{0,30}\bpor m[ií]\b|"
    r"\bhac[eé]\s+(vos\s+)?(el\s+)?clic",
    re.I,
)

AUTOMATION_REFUSAL = (
    "No puedo entrar a ARCA, hacer clic, generar el recibo ni pagar por vos: esas acciones las hacés vos "
    "en el portal oficial con tu Clave Fiscal. Lo que sí hago es acompañarte paso a paso. "
    "¿En qué pantalla estás ahora? Avisame qué te aparece."
)


def is_automation_request(text: str) -> bool:
    return bool(_AUTOMATION.search(text or ""))
