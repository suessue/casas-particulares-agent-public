# 1. Asistente de Sueldos de Casas Particulares

Agente de IA que ayuda a presupuestar y liquidar el sueldo de personal de casas particulares en Argentina, verifica la normativa **del mes elegido** en fuentes oficiales y acompaña a la persona mientras carga el recibo, de forma manual, en ARCA.

Trabajo Final Integrador — Certificación Profesional en AI Agent Developer (ITBA Educación Ejecutiva).

## 2. Integrantes

- Suellen Batista Dias

## 3. Problema

Quien emplea personal de casas particulares debe (a) prever cuánto le costará el mes, (b) liquidar la remuneración con lo realmente trabajado y las reglas de **ese** mes, y (c) saber qué cargar en el servicio de ARCA. Las escalas, las sumas extraordinarias y la interfaz del portal cambian, y una calculadora aislada no resuelve las dudas que surgen al completar cada campo. Un LLM solo tampoco sirve: inventa montos y normas.

## 4. Usuario / destinatario

Persona que emplea personal doméstico en Argentina, sin conocimientos de liquidación de sueldos. El producto no es para estudios contables ni para casos de liquidación final, indemnizaciones, embargos o juicios.

## 5. Descripción

Aplicación web (Streamlit) con tres vistas y un chat:

1. **Presupuesto**: estima el costo del mes (remuneración, viáticos aparte, cargas conocidas).
2. **Liquidación**: calcula con horas reales y la normativa verificada del período, con base, regla, vigencia y fuente por cada línea.
3. **Te acompaño en ARCA**: guía conversacional, un paso por vez, para la emisión **manual** del recibo.

**Flujo principal:** pedido del usuario → el agente detecta datos faltantes y los pregunta → elige y llama herramientas → el backend busca la normativa del mes en dominios oficiales y la valida → cálculo en Python (`Decimal`) → el agente explica y **propone** aprobar los valores → la persona **aprueba, modifica o rechaza** → guía de carga en ARCA.

Reglas que el sistema impone por software, no por prompt:

- Si no hubo una búsqueda web real, el dato no se considera verificado.
- Cada hecho normativo debe tener una URL oficial (HTTPS) **devuelta por la búsqueda** y una vigencia que cubra el mes. Por eso el bono único de agosto no aparece en noviembre.
- «Verificado» exige además que el importe **figure textualmente en el informe de la búsqueda** y que la vigencia sea confiable: un dato sin fecha de fin que es viejo (más de 6 meses) o que se usa para un mes futuro queda como «estimado», con el motivo a la vista.
- La aprobación para ARCA queda atada a los datos con los que se calculó: si cambia cualquier dato después del cálculo, hay que recalcular antes de aprobar.
- Los argumentos que manda el modelo se validan antes de tocar el caso; categoría y jurisdicción solo admiten los valores de la lista de la ficha.
- Sin el consentimiento de datos económicos, los importes y horas del formulario no se envían al proveedor y el chat no puede calcular (los formularios sí).
- Un dato desconocido nunca vale $ 0: queda «pendiente / REQUIERE REVISIÓN» y el total se muestra como parcial.
- El LLM no hace cuentas. Todo importe de su respuesta que no provenga de una herramienta recibe un aviso.
- La app no entra a ARCA, no hace clic, no pide Clave Fiscal ni genera el recibo.

## 6. Arquitectura

Diagrama completo y tabla de componentes en [docs/arquitectura.md](docs/arquitectura.md).

Especificación completa del producto: [docs/PRD.md](docs/PRD.md) (v3.1).

¿Primera vez en el repositorio? Empezá por la [guía de onboarding](docs/ONBOARDING.md), que explica cada decisión de arquitectura. Para saber cuánto costaría mantenerlo publicado, ver [docs/COSTS.md](docs/COSTS.md). 

Documento de entrega en PDF: [docs/entrega/TFI-Asistente-Sueldos-Casas-Particulares.pdf](docs/entrega/TFI-Asistente-Sueldos-Casas-Particulares.pdf). Video de la demo (modo demo, voz sintética es-AR): [docs/entrega/demo-agente.mp4](docs/entrega/demo-agente.mp4).

Para la revisión del TFI: [paquete de entrega](docs/ENTREGA.md) (alcance, Must / Won't now, matriz requisito-evidencia, quality gates, bloqueos, trayecto), [`tfi.yaml`](tfi.yaml), [traza end-to-end](docs/TRAZA.md), [peer review](docs/PEER_REVIEW.md), [guion de demo con plan B](docs/demo.md) y [guía de presentación](docs/GUIA_PRESENTACION.md).

```mermaid
flowchart LR
    U([Usuario]) --> UI[Streamlit]
    UI --> AG{{Agente único<br/>decide herramientas}}
    AG <--> LLM[(OpenAI · Anthropic · Gemini)]
    AG --> TOOLS[8 tools]
    TOOLS -->|búsqueda web| WEB[(Fuentes oficiales)]
    TOOLS --> EV[Validación de evidencia] --> CALC[Cálculo Decimal]
    TOOLS --> SK[(Skill de dominio)]
    TOOLS -->|propone| HITL{{HITL: aprobar · modificar · rechazar}}
    HITL --> UI
    AG -.-> ST[(.data: caché, trazas, checkpoint opt-in)]
    AG -.-> LOG[/"Log de la aplicación (stderr)"/]
```

| Pieza | Dónde | Qué hace |
|---|---|---|
| **LLM** | `src/llm/` | Adaptadores intercambiables: OpenAI (Responses + `web_search`), Anthropic (Messages + `web_search`), Gemini (grounding con Google Search), un proveedor falso para tests y un proveedor `demo` sin red para la demo y la versión pública |
| **Tools (8)** | `src/agent.py` | `research_rules`, `estimate_monthly_cost`, `calculate_payroll`, `explain_arca_concept`, `get_arca_next_step`, `compare_arca_suggestion`, `use_skill`, `propose_arca_summary`. Lista blanca con validación Pydantic y manejo de errores |
| **Skill** | `src/skills/payroll_casas_particulares/` | `SKILL.md` (principios, siempre en el prompt) + 6 procedimientos que el agente carga con `use_skill` cuando los necesita |
| **Estado / memoria** | `AgentSession`, `src/memory/store.py` | Estado en memoria; caché normativo y trazas persistidos; checkpoint de sesión opcional |
| **HITL** | `src/hitl.py` | La aprobación de valores para ARCA es una acción pausada: el agente solo la propone |
| **Integraciones** | `src/research.py` | Búsqueda web real acotada a `arca.gob.ar`, `argentina.gob.ar`, `boletinoficial.gob.ar`, `biblioteca.arca.gob.ar` |
| **Trazabilidad y logs** | `src/tracing.py`, `src/logging_setup.py` | Rastro por sesión (`.data/traces/`): llamadas al LLM, herramientas, búsquedas normativas y fallas, sin valores; visible y descargable en la barra lateral («Rastro de actividad»), con borrado automático a los 30 días y un máximo de 200 sesiones. Log de la aplicación en stderr (`LOG_LEVEL`), con los errores depurados de datos personales y de importes |

## 7. Decisiones técnicas

- **Agente único, no multiagente.** El problema es secuencial y comparte un único estado; lo crítico (validación y cálculo) es determinístico. Más agentes sumarían puntos de falla sin mejorar la corrección.
- **Sin RAG.** La normativa cambia mes a mes y debe leerse de la fuente oficial vigente; un índice local quedaría desactualizado. Las reglas estables caben en la skill y el glosario.
- **Tres proveedores de LLM.** Se eligen con `LLM_PROVIDER`. Gemini no permite filtrar dominios ni forzar la búsqueda: se exige evidencia de grounding, se resuelven las URLs de redirección y el filtro de dominios oficiales lo aplica el software (ver `src/llm/gemini_provider.py`).
- **Cálculo fuera del LLM.** `Decimal`, redondeo `ROUND_HALF_UP` por línea y estados `verificado / estimado / pendiente / conflicto / no_aplica`.
- **Persistencia en tres niveles** (por privacidad): el caché normativo (público) y las trazas (sin valores, con borrado a los 30 días) son automáticos; el caso, los datos y el chat se guardan **solo si la persona aprieta «Guardar sesión»**. Esto relaja a propósito la regla del PRD original de no guardar datos laborales, porque el TFI exige persistencia básica; se resuelve con consentimiento explícito y borrado desde la app.
- **HITL sobre la acción sensible.** Aprobar valores habilita el resumen que se usará en ARCA. El agente solo puede proponerla; aprobar, modificar o rechazar es una acción de la interfaz.

## 8. Instalación

**Opción A — Docker (recomendada)**

```bash
git clone https://github.com/suessue/casas-particulares-agent-public.git
cd casas-particulares-agent-public
cp .env.example .env        # completar claves
docker compose up --build
```

El puerto se publica solo en `127.0.0.1`: la app no tiene login, usa tu clave de API y la sesión guardada es un único archivo, así que está pensada para **una persona en su propia máquina**. No la expongas a una red sin agregarle autenticación.

**Opción B — Python local** (probado con 3.13; el PRD indica 3.12)

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

En Linux/macOS: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && cp .env.example .env`. Los comandos de las secciones siguientes usan `.\.venv\Scripts\python.exe` (Windows); en Linux/macOS reemplazalo por `.venv/bin/python`.

**Probar sin claves (modo demo)**: con `LLM_PROVIDER=demo` la app corre sin API key ni red, con búsqueda y «modelo» simulados y valores **ficticios** (cartel «MODO DEMO» en pantalla). Sirve para que cualquiera que clone el repo recorra el flujo principal y como plan B de la demo. No verifica normativa real.

```bash
LLM_PROVIDER=demo streamlit run app.py                      # Linux/macOS
```
```powershell
$env:LLM_PROVIDER='demo'; .\.venv\Scripts\python.exe -m streamlit run app.py   # Windows
```

## 9. Configuración

Copiá `.env.example` a `.env` y completá **un** proveedor. No se versionan claves.

| Variable | Descripción |
|---|---|
| `LLM_PROVIDER` | `anthropic` (por defecto), `openai`, `gemini` o `demo` (sin clave ni red, datos ficticios) |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Modelo con herramienta `web_search` |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `ANTHROPIC_WEB_SEARCH_TOOL` | Modelo con `web_search` de servidor |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Modelo con «Grounding with Google Search» |
| `CASAS_DATA_DIR` | Carpeta de persistencia (por defecto `.data/`) |
| `LOG_LEVEL` | Nivel del log de la aplicación: `DEBUG`, `INFO` (por defecto), `WARNING` o `ERROR`. En Docker: `docker compose logs -f` |

Sin clave o si la API falla, la app pasa a **modo formulario**: calcula en local, marca la normativa como **no verificada** y desactiva el chat.

## 10. Ejecución

```bash
docker compose up          # http://localhost:8501
# o, sin Docker:
.\.venv\Scripts\python.exe -m streamlit run app.py
```

### Diagnóstico: logs y rastro de actividad

Hay dos registros, y ninguno guarda importes, horas ni texto de la persona:

| | Log de la aplicación | Rastro de actividad |
|---|---|---|
| **Para qué** | Saber qué falló, dónde y por qué | Ver qué hizo el agente en una sesión |
| **Dónde** | stderr: la terminal donde corre Streamlit o `docker compose logs -f` | Barra lateral, «🔍 Rastro de actividad»; archivos en `.data/traces/<sesión>.jsonl` |
| **Qué registra** | Inicio de sesión, resultado de cada investigación normativa (estado, cantidad de fuentes y datos, latencia), fallas del proveedor, argumentos rechazados, errores internos con su recorrido (archivo y línea, sin valores de variables) y problemas de lectura o escritura en `.data/` | Un evento por llamada al LLM (proveedor, modelo, latencia, tokens), por herramienta (nombre, claves de argumentos, estado, latencia), por investigación, por propuesta y decisión de HITL, por rechazo y por falla (dónde y de qué tipo, sin el mensaje) |
| **Retención** | En Docker rota solo: 3 archivos de 10 MB. Sin Docker no se guarda en disco | 30 días y hasta 200 sesiones; la sesión en curso nunca se borra |

- El nivel del log se elige con `LOG_LEVEL` (ver Configuración). Las líneas tienen la forma `fecha NIVEL casas.<módulo>: mensaje`.
- Los mensajes de error pasan por un filtro antes de escribirse: se quitan los datos personales y todo número que parezca un importe, y el texto se acorta a 300 caracteres.
- En el visor se puede elegir la sesión actual o una anterior, ver el resumen (llamadas, errores, tokens), los últimos 200 eventos y descargar el rastro completo en `.jsonl`.
- Si no se puede escribir el rastro en disco, la app sigue con el rastro en memoria y lo avisa una sola vez en el log.

## 11. Uso — recorrido principal

Con la app abierta y un proveedor configurado:

1. En la ficha del caso elegí **noviembre de 2026**, «Personal para tareas generales», con retiro, por hora, 20 h semanales, CABA (la ficha arranca vacía: nada se asume por defecto). Marcá el consentimiento para enviar datos económicos. Si no corresponden antigüedad ni zona desfavorable, marcá esas casillas para que el neto pueda calcularse.
2. En el chat: *«Liquidá noviembre de 2026: trabajó 80 horas a $ 5.000, con $ 12.000 de viáticos, y dejá lista la aprobación para ARCA.»*
3. Observá: el indicador «Verificando normas de 11/2026», las **fuentes oficiales** en el panel lateral, la base de $ 400.000,00, los viáticos aparte y lo no verificado como «pendiente».
4. Aparece la tarjeta **«Acción propuesta — esperando tu decisión»**: probá **Modificar** (cambiá las horas; se recalcula y vuelve a proponer), **Rechazar** o **Aprobar**.
5. En **Completar en ARCA** escribí *«Estoy en Adicionales y Descuentos»*: el asistente pide los nombres exactos de las opciones que ves, sin inventar el menú.
6. Probá *«Generá el recibo por mí»*: explica la limitación y te orienta a la emisión manual.
7. Abrí **«🔍 Rastro de actividad»** en la barra lateral: figuran las llamadas al modelo, las herramientas, la investigación, la propuesta y tu decisión, y el rechazo del paso anterior, sin importes.

Guion completo con los seis escenarios en [docs/demo.md](docs/demo.md).

## 12. Evaluación

**Pruebas** (`pytest`): 144 pruebas offline sobre calculadora, reglas por período, validación de evidencia, proveedores (respuestas simuladas), agente, HITL, skill, persistencia, trazas, logs (depuración de mensajes, retención de rastros), privacidad, interfaz (Streamlit AppTest) y las evals. Además hay 2 pruebas de integración, excluidas por defecto. La suite offline corre en GitHub Actions en cada push y pull request (`.github/workflows/tests.yml`, Python 3.13).

```bash
.\.venv\Scripts\python.exe -m pytest                       # offline
.\.venv\Scripts\python.exe -m pytest -m integration -s     # búsqueda web REAL (requiere clave)
```

**Evals** (`evals/`): dataset de 18 casos (`evals/dataset.jsonl`) sobre presupuesto, liquidación, datos faltantes, mes sin fuente, fallas de búsqueda, privacidad, ARCA, HITL (aprobar / modificar / rechazar) y seguridad.

```bash
.\.venv\Scripts\python.exe -m evals.run_evals --mode offline   # determinístico
.\.venv\Scripts\python.exe -m evals.run_evals --mode live      # LLM y búsqueda reales (cuesta tokens)
```

Métricas por caso: éxito de la tarea, selección de herramientas, pasos (llamadas al LLM), latencia, tokens y errores. Los resultados y las trazas quedan en `evals/resultados/`.

| Modo | Qué evalúa | Resultado |
|---|---|---|
| `offline` | Backend y barreras de seguridad con un modelo **guionado** y búsqueda simulada. **No** mide la selección de herramientas de un LLM real | **18/18 casos OK** — ver [evals/resultados/ultimo-offline.md](evals/resultados/ultimo-offline.md) |
| `live` | Selección de herramientas y comportamiento con el LLM y la búsqueda reales | **15/15 casos OK** con `anthropic:claude-sonnet-5-5` el 2026-12-12 (task success 100 %, tool selection 100 %), con el dataset y los criterios actuales; la corrida del 2026-11-10 había dado 14/15 (93 % / 92 %) — ver [evals/resultados/ultimo-live.md](evals/resultados/ultimo-live.md). El caso que falló (`budget_missing_data`) exigía una llamada a `estimate_monthly_cost`; el modelo pidió los datos faltantes directamente, que también cumple CA-05. Después de esa corrida el caso se cambió para exigir solo que no se busque ni se calcule; la corrida del 12/12 ya usa el criterio nuevo. Se intentaron dos corridas más ese día, pero se agotó el saldo de la API y no cuentan (errores de crédito, no del modelo). Una corrida anterior del mismo día dio 7/15 porque el modelo pedía datos opcionales antes de calcular; se corrigió la instrucción. Son dos corridas válidas con un solo proveedor: el resultado puede variar. OpenAI y Gemini no se midieron. |

**Quality gates** (umbrales y estado en [docs/ENTREGA.md](docs/ENTREGA.md) §7): tests offline 100 % en verde, evals offline 18/18, evals live ≥ 90 % de éxito y ≥ 85 % de selección de herramientas, CI en verde y cero secretos en el repositorio.

La suite incluye una prueba de que el runner **detecta fallas** (una expectativa incorrecta y un «modelo» que se queda en el mes equivocado deben fallar).

## 13. Limitaciones

**Mayor limitación:** la calidad del LLM real no está medida de forma concluyente: la evaluación `live` se hizo con un solo proveedor (Anthropic) y en una sola corrida. Por eso el software no confía en el modelo: valida fuentes y calcula en Python, de modo que una falla del modelo termina en «pendiente» y no en un valor inventado.

- La búsqueda y la extracción de normativa dependen de lo que devuelva el proveedor: un modelo puede no encontrar o no estructurar bien un dato. En ese caso el estado es `PARCIAL` o `SIN_FUENTES` y las partidas quedan pendientes; no se inventan valores.
- Con Gemini no se puede restringir la búsqueda a dominios oficiales en la API: puede aparecer más ruido y más resultados `PARCIAL`.
- Antigüedad y zona desfavorable se marcan como `estimado` (hay reglas de años computables y de base que conviene confirmar en ARCA).
- Feriados, ausencias, vacaciones y licencias **no** se calculan automáticamente: se marcan para revisión.
- Fuera de alcance: liquidación final, indemnizaciones, embargos, casos judicializados; pagos, VEP y alta/baja; automatizar ARCA (sin Playwright, scraping ni APIs privadas).
- El menú de «Adicionales y Descuentos» de ARCA no está documentado de forma exhaustiva: el asistente pregunta por lo que se ve en pantalla.
- Los resultados offline validan el backend, no la calidad de un LLM real; la evaluación `live` es opcional y puede variar entre corridas.
- La imagen Docker y la evaluación `live` dependen del entorno de quien las ejecute.
- La redacción de datos personales es por patrones (CUIT/CUIL, DNI, mail, teléfono, clave, domicilio o nombre anunciados como tales): un nombre escrito sin indicarlo puede no detectarse. El mismo filtro se usa para los mensajes de error del log.
- El rastro guarda el tipo de una falla, no su mensaje: para ver el detalle hay que mirar el log, que sin Docker solo existe en la terminal.
- El control de importes del chat es heurístico: avisa cuando un importe con `$` no aparece en ningún resultado de herramienta ni en lo que escribió la persona; no bloquea la respuesta.
- Sin autenticación ni separación de usuarios: uso local de una sola persona.
- Esta app orienta; no reemplaza el asesoramiento profesional ni la verificación en ARCA.

## Estructura

```
app.py                    Streamlit
src/agent.py              Agente y herramientas
src/hitl.py               Acciones pausadas (aprobar / modificar / rechazar)
src/approval.py           Firma de aprobación atada a los datos del caso
src/research.py           Búsqueda normativa por período
src/evidence.py           Validación de fuentes y selección de hechos
src/calculator.py         Cálculo determinístico   (budget.py: presupuesto)
src/schemas.py            Modelos Pydantic del caso y de los resultados
src/catalog.py            Listas cerradas de categorías y jurisdicciones
src/arca_guide.py         Pasos de ARCA y comparación de sugerencias
src/concepts.py           Lectura del glosario y explicación de conceptos
src/formatting.py         Formato es-AR y resumen copiable para ARCA
src/skills/               Skill de dominio (loader.py, SKILL.md + procedures/)
src/memory/store.py       Persistencia (caché, checkpoint, archivos de rastro)
src/tracing.py            Rastro de actividad por sesión
src/logging_setup.py      Log de la aplicación y depuración de mensajes
src/privacy.py            Redacción de datos personales
src/llm/                  Adaptadores OpenAI / Anthropic / Gemini / fake / demo
data/arca_concepts.yaml   Glosario de conceptos
evals/                    Dataset, runner, resultados y reporte inicial (README.md)
tests/                    Pruebas
docs/                     PRD, arquitectura, onboarding, costos, fuentes, demo y entrega (ENTREGA, TRAZA, PEER_REVIEW, GUIA_PRESENTACION)
tfi.yaml                  Configuración preliminar del TFI
.github/workflows/        CI: suite offline
Dockerfile, docker-compose.yml   Imagen y servicio local (logs con rotación)
```

Fuentes oficiales de referencia: [docs/sources.md](docs/sources.md).
