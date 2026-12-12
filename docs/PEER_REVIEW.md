# Peer review — hallazgos priorizados

## Tipo de revisión y sus límites

El proyecto lo hizo una sola persona, así que la revisión es una **auto-revisión estructurada con una rúbrica explícita**, con una capa de análisis asistido por un LLM. Esto sigue las alternativas que ofrece el curso para quien trabaja sola.

| | |
|---|---|
| **Revisora** | Suellen Batista Dias (autora), actuando como su propio par |
| **Rúbrica** | Checklist de criterios de revisión de la Clase 16 (12 puntos, ver abajo). Pendiente: cruzarla con los criterios de éxito de la Clase 12 y anotar acá los puntos que agreguen |
| **Capa asistida** | Auditoría del repositorio hecha con un LLM (Claude Code) contra esa misma rúbrica, el 14/11/2026 |
| **Límite** | Un LLM puede variar y tener sesgos, y no reemplaza el análisis humano: se usó como una capa más de detección, **no como veredicto**. Cada hallazgo lo confirmó la autora |
| **Pendiente (opcional)** | Revisión externa de un conocido técnico con la misma rúbrica; sus hallazgos se agregan en la última sección |

**Criterio de prioridad:** P0 = crítico, bloquea la defensa o la reproducibilidad; P1 = importante, debilita la evidencia; P2 = mejora.

## Resultado por criterio de la rúbrica

| # | Criterio | Estado | Hallazgos |
|---|---|---|---|
| 1 | Alcance final conciso | ✅ Cumple | — |
| 2 | Must / Won't now | ✅ Cumple | #2 |
| 3 | Criterios de aceptación del flujo principal | ✅ Cumple | — |
| 4 | Matriz requisito-evidencia | ✅ Cumple | #2 |
| 5 | Diagrama que coincide con el código | ✅ Cumple | — |
| 6 | Al menos una traza end-to-end | ✅ Cumple | #3 |
| 7 | Quality gates declarados | ⚠️ Cumple con reservas | #5 (live con una sola corrida) |
| 8 | Guion y plan B de la demo | ✅ Cumple | #1, #3 |
| 9 | README con estructura completa | ✅ Cumple | #12 |
| 10 | Peer review con hallazgos P0/P1/P2 | ⚠️ Auto-revisión | Este documento; revisión externa opcional |
| 11 | Poder explicar la mayor limitación | ✅ Cumple | #8 |
| 12 | Arranque desde un entorno limpio | ⚠️ Cumple con reservas | #7 (Docker sin probar), #9 |

## Hallazgos priorizados

| # | Prio | Hallazgo | Responsable | Fecha objetivo | Estado |
|---|---|---|---|---|---|
| 1 | P0 | La demo dependía de una clave de API y de red: sin ellas el chat no funcionaba (sin plan B ni versión pública) | Suellen | 14/11/2026 | ✅ Resuelto: proveedor `demo` (`src/llm/demo_provider.py`) + test |
| 2 | P0 | Faltaban `tfi.yaml`, trayecto, bloqueos, matriz requisito-evidencia y quality gates con umbrales | Suellen | 14/11/2026 | ✅ Resuelto: `tfi.yaml`, [ENTREGA.md](ENTREGA.md) |
| 3 | P0 | Sin traza end-to-end narrada ni guion cronometrado de ≤ 5 min con plan B | Suellen | 14/11/2026 | ✅ Resuelto: [TRAZA.md](TRAZA.md), [demo.md](demo.md) |
| 4 | P0 | Documentos en inglés (`ONBOARDING.md`, `COSTS.md`) y mezcla de español neutro y argentino | Suellen | 14/11/2026 | ✅ Resuelto: traducidos y normalizados |
| 5 | P1 | Evals live con una sola corrida; un caso (`budget_missing_data`) se relajó después sin repetir la corrida | Suellen | 18/11/2026 | ⏳ Repetir 3 corridas y reportar la variación |
| 6 | P1 | Proveedores OpenAI y Gemini sin medir (CA-10 y CA-19 sin prueba real) | Suellen | 18/11/2026 | ⏳ Pendiente |
| 7 | P1 | Imagen Docker sin construir ni probar | Suellen | 17/11/2026 | ⏳ Pendiente |
| 8 | P1 | No se nombraba la mayor limitación | Suellen | 14/11/2026 | ✅ Resuelto: [ENTREGA.md](ENTREGA.md) §10 |
| 9 | P1 | `.env` local con claves reales (ignorado por git, no versionado): riesgo si se comparte la carpeta | Suellen | 17/11/2026 | ⏳ Rotar las claves antes de compartir el código |
| 10 | P2 | `.gitignore` mínimo (6 líneas) | Suellen | 14/11/2026 | ✅ Resuelto |
| 11 | P2 | `evals/resultados/*.json` versionados pero excluidos de la imagen Docker | Suellen | 21/11/2026 | ⏳ Decidir si se versionan solo los `ultimo-*.md` |
| 12 | P2 | Comandos del README solo para Windows | Suellen | 14/11/2026 | ✅ Resuelto: variantes Linux/macOS |
| 13 | P2 | Filtro de datos personales por patrones: un nombre escrito sin anunciarlo puede no detectarse | Suellen | 30/11/2026 | ⏳ Limitación conocida (README §13) |
| 14 | P2 | La revisión es una auto-revisión: tiene puntos ciegos propios | Suellen | 21/11/2026 | ⏳ Cruzar con la rúbrica de la Clase 12 y, si se puede, pedir una lectura externa |

## Revisión externa (completar si la hay)

| Revisor/a | Fecha | Hallazgo nuevo | Prio | Responsable | Fecha objetivo |
|---|---|---|---|---|---|
| | | | | | |
