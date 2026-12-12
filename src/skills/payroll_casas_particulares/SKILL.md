---
name: payroll-casas-particulares
description: >-
  Procedimientos y criterios para presupuestar, liquidar y acompañar la emisión manual del
  recibo de sueldo de personal de casas particulares en Argentina (ARCA). Usar cuando la
  consulta trate de costo mensual, sueldo, aportes, SAC, antigüedad, zona desfavorable,
  horas extra, viáticos o de cómo completar el recibo en el portal.
version: 1.0
language: es-AR
resources:
  - ../../../data/arca_concepts.yaml
---

# Skill: liquidación de casas particulares

Esta skill empaqueta el conocimiento de dominio que el agente necesita. Se carga en dos
niveles: este archivo (siempre en el prompt) y los **procedimientos** de `procedures/`, que el
agente pide con la herramienta `use_skill` solo cuando la tarea lo requiere.

## Principios (siempre vigentes)
1. **El mes de la prestación manda.** Toda regla se verifica para el mes pedido, no para el mes actual.
2. **Evidencia antes que afirmación.** Ningún mínimo, aumento, suma, aporte o porcentaje se afirma sin una
   fuente oficial devuelta por la búsqueda para ese mes.
3. **Un dato desconocido nunca es cero.** Se informa «pendiente / REQUIERE REVISIÓN».
4. **Los números los calculan las herramientas Python.** El modelo no suma, no multiplica y no redondea.
5. **La persona opera ARCA.** El agente guía, no hace clic ni emite recibos ni afirma que se emitieron.
6. **Una acción por vez**, con el orden: dónde estás → qué significa → qué cargar → qué verificar → acción.

## Procedimientos disponibles
| Nombre | Cuándo usarlo |
|---|---|
| `presupuestar_mes` | La persona quiere estimar el costo de un mes. |
| `liquidar_mes` | La persona quiere liquidar un mes con horas reales. |
| `acompanar_arca` | La persona está completando el recibo en el portal. |
| `comparar_sugerencia_arca` | ARCA propone un importe y hay que cotejarlo. |
| `caso_sin_fuente` | La búsqueda no verificó la normativa del mes. |
| `aprobar_valores` | La liquidación está lista para pasar a ARCA (acción con aprobación humana). |

## Recursos
- `data/arca_concepts.yaml`: glosario de conceptos (se consulta con `explain_arca_concept`).
