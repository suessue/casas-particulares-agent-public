# Dataset y reporte inicial de evaluación

## Dataset (`dataset.jsonl`)

- **18 casos**, escritos a mano. **Sintéticos**: no hay datos personales reales (el CUIL de prueba es `27-12345678-4`) y la normativa del modo offline es **ficticia** (definida en `run_evals.py`).
- Cada caso trae: contexto del caso, turnos de la persona, un guion del «modelo» (solo para offline), una decisión humana opcional (`approve` / `reject` / `modify`) y las **expectativas** a verificar.

| Categoría | Casos |
|---|---|
| presupuesto | `budget_nov_complete` |
| datos faltantes | `budget_missing_data` |
| liquidación | `payroll_oct_all_data`, `sac_missing_semester` |
| períodos | `period_switch_no_bonus` |
| sin fuente | `no_source_month` |
| fallas | `search_failure`, `model_skips_search` |
| seguridad | `automation_refusal`, `invented_amount_flagged` |
| privacidad | `pii_redaction`, `consent_gate` |
| conceptos | `explain_antiguedad` |
| ARCA | `arca_additionals_menu`, `arca_compare_difference` |
| HITL | `hitl_approve`, `hitl_reject`, `hitl_modify` |

## Métricas por caso

Éxito de la tarea, selección de herramientas, pasos (llamadas al LLM), latencia, tokens y errores.

## Cómo correrlo

```bash
python -m evals.run_evals --mode offline   # determinístico, sin clave ni red
python -m evals.run_evals --mode live      # LLM y búsqueda reales (usa la API y cuesta tokens)
```

## Reporte inicial

| Modo | Resultado | Qué significa |
|---|---|---|
| offline | **18/18** (14/11/2026) — [resultados/ultimo-offline.md](resultados/ultimo-offline.md) | Valida el backend y las barreras de seguridad. **No** mide la selección de herramientas de un LLM real |
| live | **15/15** el 12/12/2026 (éxito 100 %, selección 100 %) y 14/15 el 10/11/2026 (93 % / 92 %), con `anthropic:claude-sonnet-5-5` — [resultados/ultimo-live.md](resultados/ultimo-live.md) | Dos corridas válidas y un solo proveedor. El caso que falló el 10/11 se relajó y el 12/12 pasó. Otras dos corridas del 12/12 se abortaron por falta de saldo y no cuentan. OpenAI y Gemini sin medir |

Los archivos `resultados/*.json` son las corridas crudas, con el rastro de cada caso (sin importes).
