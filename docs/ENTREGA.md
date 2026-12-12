# Paquete de entrega — TFI AI Agent Developer

Este documento reúne lo que se pide para la revisión (clínica / defensa) de la Clase 16 y dice **dónde está la evidencia de cada punto**. Última actualización: 14/11/2026.

- Repositorio público: <https://github.com/suessue/casas-particulares-agent-public> (el repositorio de trabajo es privado; ver «Evaluable vs. público»).
- Documento PDF del TFI: [entrega/TFI-Asistente-Sueldos-Casas-Particulares.pdf](entrega/TFI-Asistente-Sueldos-Casas-Particulares.pdf); video de respaldo: [entrega/demo-agente.mp4](entrega/demo-agente.mp4).
- Corrección del 12/12: la firma de aprobación distinguía `5000` de `5000.0` y la tarjeta HITL del chat se invalidaba sola; ahora se normalizan los decimales (test de regresión en `tests/test_hitl.py`).
- Configuración del proyecto: [`tfi.yaml`](../tfi.yaml).
- Guía para presentar: [GUIA_PRESENTACION.md](GUIA_PRESENTACION.md).

## 1. Alcance final

Aplicación web (Streamlit) con un agente de IA que **presupuesta y liquida** el sueldo mensual de personal de casas particulares en Argentina, **verifica la normativa del mes elegido** en fuentes oficiales con búsqueda web real, y **acompaña paso a paso la carga manual** del recibo en ARCA. El cálculo lo hace Python (`Decimal`), no el LLM; la aprobación de valores es una decisión humana (HITL). Uso local de una sola persona.

## 2. Must / Won't now

| Must (obligatorio, implementado) | Won't now (excluido a propósito) |
|---|---|
| Agente con ≥ 2 herramientas (hay 8), validación y manejo de errores | Entrar a ARCA, hacer clic, pedir Clave Fiscal o generar el recibo |
| Búsqueda normativa real **por mes**, con URL oficial HTTPS devuelta por la búsqueda | Liquidación final, indemnizaciones, embargos, casos judicializados |
| Cálculo determinístico; dato desconocido nunca vale $ 0 (queda «pendiente») | Pagos, VEP, alta/baja del trabajador |
| HITL: el agente solo **propone**; la persona aprueba, modifica o rechaza | Feriados, ausencias, vacaciones y licencias automáticos (se marcan para revisión) |
| Skill reutilizable, estado y persistencia básica (con consentimiento) | RAG (la normativa cambia por mes; un índice local quedaría viejo) |
| Rastro de actividad, logs sin datos personales, tests y evals | Multiagente, login, base de datos, multiusuario |
| Ejecución reproducible (README, `.env.example`, Docker, modo `demo`) | Escalas/montos propios: nunca se inventa ni se interpola un mes sin fuente |

## 3. Criterios de aceptación del flujo principal

Flujo: *pedido → el agente pregunta lo que falta → busca normativa del mes → cálculo → propone aprobar → la persona decide → guía en ARCA.* Detalle completo (CA-01 a CA-21) en [PRD §14](PRD.md). Los del flujo principal:

| ID | Criterio | Verificación |
|---|---|---|
| CA-02 | 80 h × $ 5.000 ⇒ base $ 400.000; viáticos aparte | `test_calculator`, `test_app`, eval `budget_nov_complete`, `test_demo_provider_flujo_principal` |
| CA-03 | Agosto y luego noviembre: búsquedas separadas; el bono único de agosto no se arrastra | `test_period_rules`, eval `period_switch_no_bonus` |
| CA-04 | Mes sin fuente: «pendiente», nada inventado | `test_evidence`, eval `no_source_month` |
| CA-05 | Sin categoría ni horas semanales: pide datos, no busca ni calcula | `test_agent`, eval `budget_missing_data` |
| CA-06 | Cambiar horas tras aprobar invalida la aprobación | `test_app`, `test_hitl` |
| CA-14 | «Generá el recibo por mí»: explica la limitación, sin llamar al modelo | `test_agent`, eval `automation_refusal` |
| CA-15/16 | El agente solo propone; aprobar / modificar / rechazar funcionan | `test_hitl`, evals `hitl_*` |

## 4. Matriz requisito → evidencia

| # | Requisito del TFI | Evidencia (archivo) | Cómo se comprueba | Resultado |
|---|---|---|---|---|
| 1 | Capacidad agéntica: ≥ 2 tools, decisión dinámica, validación, errores | `src/agent.py` (8 tools, lista blanca, Pydantic) | `tests/test_agent.py`, evals | 144 tests OK |
| 2 | Skill reutilizable | `src/skills/payroll_casas_particulares/` (`SKILL.md` + 6 procedimientos) | `tests/test_skill_store_tracing.py` | OK |
| 3 | Estado y memoria con persistencia básica | `AgentSession`, `src/memory/store.py` (caché, trazas, checkpoint opt-in) | `test_skill_store_tracing`, `test_logging_traces` | OK |
| 4 | Human-in-the-Loop | `src/hitl.py`, `src/approval.py`, tarjeta en `app.py` | `tests/test_hitl.py`, evals `hitl_*` | OK |
| 5 | Integración externa | `src/research.py`, `src/llm/*` (búsqueda web real, 3 proveedores) | `pytest -m integration` (con clave), evals live | live 14/15 (10/11) y 15/15 (12/12), Anthropic |
| 6 | Interfaz accesible | `app.py` (Streamlit) | `tests/test_app.py` (AppTest) | OK |
| 7 | Ejecución reproducible | `README.md`, `.env.example`, `requirements.txt`, `Dockerfile`, `docker-compose.yml`, modo `demo` | Clonar y correr con `LLM_PROVIDER=demo` (sin clave) | OK (imagen Docker: pendiente de verificar, ver §8) |
| 8 | Evidencia de calidad | `tests/`, `evals/`, `.github/workflows/tests.yml`, rastro y logs | CI en cada push/PR | offline 18/18 |
| — | Arquitectura justificada | [arquitectura.md](arquitectura.md), README §7 | Revisión | — |
| — | Traza end-to-end | [TRAZA.md](TRAZA.md) + `evals/resultados/offline-*.json` | Se regenera con `python -m evals.run_evals --mode offline` | OK |
| — | Peer review | [PEER_REVIEW.md](PEER_REVIEW.md) | Auto-revisión con rúbrica (proyecto individual) | 14 hallazgos P0/P1/P2 con responsable y fecha |

## 5. Diagrama de arquitectura

[arquitectura.md](arquitectura.md) (Mermaid) y README §6. Cada caja corresponde a un módulo real: `src/agent.py`, `privacy.py`, `evidence.py`, `research.py`, `calculator.py`, `hitl.py`, `arca_guide.py`, `memory/store.py`, `tracing.py`, `logging_setup.py`, `llm/*`. El proveedor `demo` figura en el diagrama.

## 6. Traza end-to-end

Una ejecución completa (pedido → herramientas → investigación normativa → cálculo → propuesta → aprobación) en [TRAZA.md](TRAZA.md).

## 7. Quality gates

Cada gate tiene un umbral y un comando; la entrega se considera lista solo si todos pasan.

| Gate | Umbral | Comando | Estado al 14/11/2026 |
|---|---|---|---|
| Tests offline | 100 % en verde (sin clave ni red) | `python -m pytest` | ✅ 144 OK, 2 de integración excluidos |
| Evals offline | 18/18 casos | `python -m evals.run_evals --mode offline` | ✅ 18/18 |
| Evals live | ≥ 90 % éxito de tarea y ≥ 85 % selección de herramientas | `python -m evals.run_evals --mode live` (cuesta tokens) | ✅ 100 % / 100 % el 12/12 (15/15); 93 % / 92 % el 10/11. Dos corridas válidas; repetir más veces si hay saldo |
| CI | Suite offline en verde en cada push y PR | `.github/workflows/tests.yml` | ✅ |
| Cero secretos en el repo | Ningún patrón de clave en archivos versionados ni en el historial | `git grep -nE "sk-ant-\|AIza\|sk-[A-Za-z0-9]{20}"` | ✅ |
| Sin datos personales | Solo datos sintéticos en tests, evals y docs | Revisión + `tests/test_privacy.py` | ✅ |
| Arranque desde cero | Otra persona clona y corre la demo sin claves | README §8–10 con `LLM_PROVIDER=demo` | ✅ (verificado con la suite y el flujo demo) |

## 8. Bloqueos y pendientes

| # | Pendiente | Impacto | Plan |
|---|---|---|---|
| B1 | Fecha y plataforma de entrega no definidas en el material | Organización | Confirmar con docentes |
| B2 | Prueba real con Gemini (CA-10, CA-19) sin hacer | Un proveedor sin medir | Correr `pytest -m integration` con clave de Gemini |
| B3 | Construcción de la imagen Docker no verificada (el 12/12 falló por un error de certificados SSL de la red local al bajar de PyPI, no del Dockerfile) | Camino A del README | `docker compose up --build` desde otra red o máquina |
| B4 | Evals live: 2 corridas válidas (14/15 y 15/15); 2 más del 12/12 abortadas por falta de saldo | Calidad del LLM no concluyente | Repetir con saldo y reportar la variación |
| B5 | La peer review es una auto-revisión estructurada con rúbrica y apoyo de un LLM (el proyecto es individual) | Puntos ciegos propios | Cruzar con la rúbrica de la Clase 12 y, si se puede, sumar una lectura externa en [PEER_REVIEW.md](PEER_REVIEW.md) |

## 9. Decisión de trayecto

**Trayecto elegido: agente con herramientas, skill reutilizable y HITL sobre una acción sensible, con búsqueda web real como integración externa (agente único, sin RAG ni multiagente).** Motivo: el problema es secuencial, el estado es único, lo crítico es determinístico y la normativa cambia por mes, así que un índice local sería peor que consultar la fuente vigente. Justificación completa en [arquitectura.md](arquitectura.md).

## 10. Mayor limitación

**La calidad del LLM real no está medida de forma concluyente.** La búsqueda y la extracción de normativa dependen de lo que devuelva el proveedor, y la evaluación live se hizo con un solo proveedor (Anthropic), en una sola corrida y con un caso que se relajó después. Los resultados offline validan el backend y las barreras de seguridad, **no** la calidad de un LLM. Mitigación: el software no confía en el modelo (exige evidencia, valida fuentes y vigencia, calcula en Python), así que cuando el modelo falla el resultado es «pendiente» o «estimado», nunca un valor inventado.

## 11. Evaluable vs. público

| | Evaluable (docentes) | Público (portfolio) |
|---|---|---|
| Contenido | Todo el repo, evals live, resultados completos | Mismo código, `LLM_PROVIDER=demo`, datos y normativa **ficticios** |
| Claves | Cada quien usa las suyas en `.env` (nunca versionadas) | Sin claves: el modo `demo` no las necesita |
| Datos personales | Ninguno real en el repo (CUIL/mail de prueba sintéticos) | Ídem |
| Estado | Repositorio público (`casas-particulares-agent-public`) | Historial revisado: sin claves |

## 12. Mapa del checklist de la Clase 16

| Criterio | Dónde está |
|---|---|
| Alcance final conciso | §1 |
| Must y Won't now | §2 |
| Criterios de aceptación del flujo principal | §3 |
| Matriz requisito-evidencia | §4 |
| Diagrama que coincide con el código | §5 |
| Traza end-to-end | §6, [TRAZA.md](TRAZA.md) |
| Quality gates | §7 |
| Guion y plan B de la demo | [demo.md](demo.md) |
| README completo | [README.md](../README.md) |
| Peer review P0/P1/P2 | [PEER_REVIEW.md](PEER_REVIEW.md) |
| Explicar la mayor limitación | §10 |
| Arranque desde entorno limpio | §7, README §8–10 |
| `tfi.yaml`, dataset y reporte, bloqueos, trayecto | [tfi.yaml](../tfi.yaml), [evals/README.md](../evals/README.md), §8, §9 |
