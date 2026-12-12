# Arquitectura

Este documento es el resumen: diagrama, componentes y decisiones principales. La explicación larga de cada decisión está en la [guía de onboarding](ONBOARDING.md); la especificación del producto, en el [PRD](PRD.md).

## Diagrama

```mermaid
flowchart TD
    U([Persona usuaria]) -->|chat / formularios| UI[Streamlit app.py]
    UI --> AG

    subgraph AG[Agente único — src/agent.py]
        direction TB
        PRIV[privacy.py<br/>redacción local + consentimiento] --> LOOP
        LOOP{{Bucle LLM ↔ herramientas<br/>decide qué herramienta usar}}
        GUARD[Control numérico<br/>importes sin respaldo ⇒ aviso]
        LOOP --> GUARD
    end

    LOOP <-->|chat con tools| LLM[(Proveedor LLM<br/>OpenAI · Anthropic · Gemini · demo sin red)]

    LOOP --> T1[research_rules]
    LOOP --> T2[estimate_monthly_cost]
    LOOP --> T3[calculate_payroll]
    LOOP --> T4[explain_arca_concept]
    LOOP --> T5[get_arca_next_step]
    LOOP --> T6[compare_arca_suggestion]
    LOOP --> T7[use_skill]
    LOOP --> T8[propose_arca_summary]

    T1 -->|búsqueda web real,<br/>dominios oficiales| WEB[(ARCA · Boletín Oficial ·<br/>argentina.gob.ar)]
    T1 --> EV[evidence.py<br/>valida URL, dominio, vigencia]
    EV --> T2 & T3
    T2 & T3 --> CALC[calculator.py<br/>Decimal, sin LLM]
    T4 --> GLOS[(data/arca_concepts.yaml)]
    T5 & T6 --> GUIDE[arca_guide.py]
    T7 --> SKILL[(skills/payroll_casas_particulares<br/>SKILL.md + procedures/)]

    T8 -->|crea acción PAUSADA| HITL{{hitl.py<br/>Aprobar · Modificar · Rechazar}}
    HITL -->|decisión humana| UI
    HITL -->|nota de decisión| LOOP

    EV -.caché normativo.-> STORE[(.data/<br/>research_cache.json<br/>traces/*.jsonl<br/>checkpoint.json opt-in)]
    LOOP -.rastro sin valores.-> STORE
    STORE -.visor Rastro de actividad.-> UI
    AG -.diagnóstico depurado.-> LOG[/"Log de la aplicación<br/>stderr · docker compose logs"/]
```

## Componentes

| Componente | Archivo | Rol |
|---|---|---|
| Agente | `src/agent.py` | Bucle LLM ↔ herramientas con lista blanca, validación Pydantic, control numérico y trazas |
| Tools (8) | `src/agent.py` (`TOOLS`) | `research_rules`, `estimate_monthly_cost`, `calculate_payroll`, `explain_arca_concept`, `get_arca_next_step`, `compare_arca_suggestion`, `use_skill`, `propose_arca_summary` |
| Skill | `src/skills/payroll_casas_particulares/` | `SKILL.md` (siempre en el prompt) + 6 procedimientos que el agente pide con `use_skill` |
| Estado y memoria | `AgentSession`, `src/memory/store.py` | Estado en memoria; caché normativo y trazas persistidos; checkpoint de sesión opt-in |
| HITL | `src/hitl.py` + tarjeta en `app.py` | Acción pausada: el agente solo propone; la persona aprueba, modifica o rechaza |
| Integración externa | `src/research.py`, `src/llm/*` | Búsqueda web real en dominios oficiales (OpenAI `web_search`, Anthropic `web_search`, Gemini grounding). `LLM_PROVIDER=demo` (`demo_provider.py`) simula búsqueda y modelo con valores ficticios, sin clave ni red: es el plan B de la demo y la versión pública |
| Interfaz | `app.py` | Streamlit: presupuesto, liquidación, acompañamiento ARCA, chat, panel de fuentes y visor «Rastro de actividad» |
| Rastro de actividad | `src/tracing.py`, `src/memory/store.py` | Un archivo JSONL por sesión con un evento por llamada al LLM, herramienta, investigación, propuesta y decisión de HITL, rechazo y falla. Sin valores. Se ve y se descarga desde la barra lateral |
| Log de la aplicación | `src/logging_setup.py` | Mensajes de diagnóstico en stderr, con nivel `LOG_LEVEL`. Los errores pasan por `scrub` (sin datos personales ni importes) y el recorrido del error se imprime sin valores de variables |
| Evaluación | `evals/`, `tests/`, `.github/workflows/tests.yml` | Dataset de 18 casos, runner offline/live, métricas y trazas; la suite offline corre en GitHub Actions en cada push y pull request |

## Flujo principal (demo)

1. La persona pide liquidar un mes.
2. El agente detecta qué datos faltan y los pregunta (decisión: no calcula sin ellos).
3. Con los datos completos, el agente llama a `calculate_payroll`. El backend ejecuta `research_rules`: búsqueda web forzada en dominios oficiales para **ese** mes.
4. `evidence.py` descarta todo hecho sin URL oficial devuelta por la búsqueda o con vigencia que no cubre el mes. `calculator.py` calcula con `Decimal`.
5. El agente explica el desglose; lo no verificado queda como **pendiente**.
6. El agente **propone** aprobar los valores (`propose_arca_summary`). La acción queda pausada.
7. La persona aprueba, modifica (se recalcula) o rechaza. El agente recibe la decisión.
8. En «Te acompaño en ARCA», el agente guía paso a paso la carga manual en el portal.

## Por qué un agente único (y no multiagente)

- **El problema es secuencial y con un solo contexto**: datos del caso → normativa del período → cálculo → aprobación → guía. Todos los pasos comparten el mismo estado; dividirlos en agentes obligaría a pasarse ese estado y no aporta paralelismo.
- **Lo crítico es determinístico y se resuelve fuera del LLM**: validación de fuentes y cálculo viven en Python. Agregar agentes no mejora la corrección.
- **Más superficie de error**: cada delegación podría perder datos del caso o introducir importes sin respaldo. Con un solo agente, el control numérico y la lista blanca de herramientas se aplican en un único punto.
- **Criterio del TFI**: no suma agregar agentes solo para aparentar complejidad.

## Por qué no RAG

Las normas cambian por mes y deben consultarse en la fuente oficial vigente; un índice local de documentos quedaría desactualizado y daría una falsa sensación de vigencia. La recuperación dinámica se resuelve con búsqueda web acotada a dominios oficiales, y las reglas de dominio estables (glosario, procedimientos) son pocas y caben en la skill.

## Decisiones de persistencia y privacidad

| Dato | Persistencia | Motivo |
|---|---|---|
| Normativa verificada (pública) | Automática, `.data/research_cache.json`, vence a las 24 h, clave por período + contexto | No hay datos personales; ahorra búsquedas. Solo se guardan resultados `VERIFICADO`/`PARCIAL`. |
| Rastro de actividad (trazas) | Automática, `.data/traces/<sesión>.jsonl`. Se borra a los 30 días y nunca quedan más de 200 sesiones; la sesión en curso no se toca | Solo herramienta, claves de argumentos, estado, latencia, tokens y tipo de falla: **nunca** importes, texto ni el mensaje del error. |
| Log de la aplicación | No se guarda en `.data/`: sale por stderr. En Docker lo conserva el motor, con rotación (3 archivos de 10 MB) | Sirve para investigar una falla. Los mensajes de error se depuran antes de escribirse y se acortan a 300 caracteres. |
| Caso, datos y chat | **Solo si la persona aprieta «Guardar sesión»** (`.data/checkpoint.json`, un único archivo) | El PRD original prohíbe guardar datos laborales; el TFI exige persistencia básica. Se resuelve con consentimiento explícito y borrado desde la app. |

## Rastro y log: por qué son dos

- El **rastro** responde «¿qué hizo el agente?». Es estructurado, se guarda por sesión y de él salen las métricas de las evaluaciones. La persona lo puede ver en la barra lateral.
- El **log** responde «¿por qué falló?». Es texto para quien mantiene el sistema y lleva el recorrido del error (archivo y línea).
- Una falla interna deja un evento `error` en el rastro (dónde ocurrió y de qué tipo) y el detalle depurado en el log. Una falla del proveedor queda en el evento `llm_call` y como advertencia en el log, sin un segundo evento de error.
- Si no se puede escribir el rastro en disco, la app sigue con el rastro en memoria y lo avisa una sola vez en el log.
