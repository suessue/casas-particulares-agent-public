# Traza end-to-end de una ejecución completa

Caso: **eval `hitl_approve`** (offline, determinística). Pedido: *«Liquidá noviembre de 2026: 80 horas a $ 5.000, y dejá lista la aprobación para cargar en ARCA»*, tareas generales, con retiro, por hora, 20 h semanales, CABA. Corrida del 14/11/2026: 3 llamadas al modelo, 2 herramientas, resultado OK. Archivo crudo: `evals/resultados/offline-20261114-144604.json` (campo `trace`).

> Es la corrida **offline**: el «modelo» sigue un guion y la búsqueda es simulada con normativa ficticia. Sirve para mostrar el recorrido del backend. Para ver la corrida con un LLM real, usá `--mode live`, o la app con una clave (el rastro queda en `.data/traces/`).

## Recorrido

| # | Evento del rastro | Qué pasó | Quién decide |
|---|---|---|---|
| 0 | Entrada | La app redacta datos personales (no había) y verifica el consentimiento para datos económicos | Software |
| 1 | `llm_call` → `calculate_payroll` | El modelo elige liquidar | LLM |
| 2 | `research` (`searched`, `VERIFICADO`, 1 fuente oficial, 6 hechos, 1 rechazado) | Búsqueda web **forzada** para 2026-11. `evidence.py` descartó 1 hecho: el bono único de agosto, cuya vigencia no cubre noviembre | Software |
| 3 | `tool_call` `calculate_payroll` (`ok`) | Cálculo en `Decimal`: base 80 h × $ 5.000 = $ 400.000 con base, regla, vigencia y fuente por línea | Software |
| 4 | `llm_call` → `propose_arca_summary` | El modelo propone aprobar los valores | LLM |
| 5 | `hitl_proposed` (`approve_values_for_arca`, `complete: true`) | La acción queda **PAUSADA**; el agente no puede aprobarla | Software |
| 6 | `tool_call` `propose_arca_summary` (`pending_human_approval`) | El modelo recibe «propuesta creada y pausada» | Software |
| 7 | `llm_call` (sin herramientas) | Respuesta final: «revisá el resumen y decidí» | LLM |
| 8 | `hitl_decision` (`APROBADA`) | La **persona** aprueba en la interfaz; la aprobación queda atada al hash de caso, datos y normativa | Humano |

## Rastro textual (sin importes ni texto de la persona)

```json
{"event": "llm_call", "provider": "fake", "tool_calls": ["calculate_payroll"], "error": null}
{"event": "research", "outcome": "searched", "period": "2026-11", "status": "VERIFICADO", "search_performed": true, "sources": 1, "official_sources": 1, "facts": 6, "rejected": 1}
{"event": "tool_call", "tool": "calculate_payroll", "arg_keys": ["context", "inputs"], "status": "ok"}
{"event": "llm_call", "provider": "fake", "tool_calls": ["propose_arca_summary"], "error": null}
{"event": "hitl_proposed", "action": "approve_values_for_arca", "complete": true}
{"event": "tool_call", "tool": "propose_arca_summary", "arg_keys": [], "status": "pending_human_approval"}
{"event": "llm_call", "provider": "fake", "tool_calls": [], "error": null}
{"event": "hitl_decision", "decision": "APROBADA"}
```

Se omitieron `ts`, `session` y las latencias (todas < 1 ms en offline).

## Qué demuestra

- **Decisión dinámica de herramientas** (1 y 4) con validación previa de argumentos.
- **Evidencia antes que afirmación** (2): sin búsqueda real no hay normativa «verificada»; un hecho fuera de vigencia se descarta.
- **El LLM no calcula** (3): lo hace `calculator.py`.
- **HITL real** (5 y 8): el agente propone, una persona decide.
- **Rastro sin valores**: no figura ningún importe, solo claves de argumentos, estados y conteos.

## Reproducirla

```bash
python -m evals.run_evals --mode offline        # genera evals/resultados/offline-<fecha>.json
LLM_PROVIDER=demo streamlit run app.py          # mismo flujo en la interfaz, sin claves (rastro en la barra lateral)
```
