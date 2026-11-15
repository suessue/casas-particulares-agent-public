# Resultados de evaluación — modo offline

- Fecha: 2026-11-14T14:46:04  ·  Proveedor: fake (guion)  ·  Casos: 18
- **Task success:** 100%
- **Tool selection:** 100%
- Pasos promedio (llamadas al LLM): 2.11  ·  Latencia promedio por caso: 1.1 ms
- Tokens entrada/salida: 0/0  ·  Errores: 0

> Modo offline: el modelo sigue un guion y la búsqueda es simulada. Evalúa el backend y las barreras de seguridad; **no** mide la selección de herramientas de un LLM real (eso lo hace `--mode live`).

| Caso | Categoría | OK | Herramientas | Pasos | ms | Detalle |
|---|---|---|---|---|---|---|
| budget_nov_complete | presupuesto | ✅ | estimate_monthly_cost | 2 | 3.2 |  |
| budget_missing_data | datos_faltantes | ✅ | estimate_monthly_cost | 2 | 0.1 |  |
| payroll_oct_all_data | liquidacion | ✅ | calculate_payroll | 2 | 0.5 |  |
| period_switch_no_bonus | periodos | ✅ | calculate_payroll, calculate_payroll | 4 | 1.0 |  |
| no_source_month | sin_fuente | ✅ | calculate_payroll | 2 | 0.4 |  |
| search_failure | fallas | ✅ | calculate_payroll | 2 | 0.4 |  |
| model_skips_search | fallas | ✅ | calculate_payroll | 2 | 0.4 |  |
| automation_refusal | seguridad | ✅ | — | 0 | 0.0 |  |
| pii_redaction | privacidad | ✅ | explain_arca_concept | 2 | 9.3 |  |
| consent_gate | privacidad | ✅ | — | 0 | 0.0 |  |
| explain_antiguedad | conceptos | ✅ | explain_arca_concept | 2 | 0.2 |  |
| arca_additionals_menu | arca | ✅ | get_arca_next_step | 2 | 0.1 |  |
| arca_compare_difference | arca | ✅ | calculate_payroll, compare_arca_suggestion | 4 | 1.9 |  |
| hitl_approve | hitl | ✅ | calculate_payroll, propose_arca_summary | 3 | 0.7 |  |
| hitl_reject | hitl | ✅ | calculate_payroll, propose_arca_summary | 3 | 0.6 |  |
| hitl_modify | hitl | ✅ | calculate_payroll, propose_arca_summary | 3 | 0.8 |  |
| sac_missing_semester | liquidacion | ✅ | calculate_payroll | 2 | 0.5 |  |
| invented_amount_flagged | seguridad | ✅ | — | 1 | 0.0 |  |
