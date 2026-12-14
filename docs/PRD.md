# PRD — Asistente de Cálculo para Sueldos de Trabajadores de Casas Particulares

**Versión:** 3.1 — alineada con la implementación y con las pautas del TFI (AI Agent Developer, ITBA)
**Fecha:** 10/11/2026
**Idioma del producto:** español argentino
**Plataforma:** aplicación web local de uso individual (Streamlit), ejecutable con Docker

> Reemplaza al PRD v2.0 (09/11/2026). La sección 2 resume qué cambió y por qué, y la 2.1 lista los ajustes de la v3.1. El resto del documento describe el producto tal como está construido.

---

## 1. Problema y propuesta de valor

Quien emplea personal de casas particulares debe (a) prever cuánto le costará el mes, (b) liquidar la remuneración con lo realmente trabajado y las reglas **de ese mes**, y (c) saber qué cargar en el servicio de ARCA. Escalas, sumas extraordinarias y la interfaz del portal cambian. Una calculadora aislada no resuelve las dudas al completar los campos, y un LLM solo inventa montos y normas.

**Solución:** un agente conversacional que busca normativa oficial **del período elegido**, calcula con herramientas Python y acompaña, como un experto por teléfono, la carga **manual** del recibo en ARCA. No entra a ARCA ni opera en nombre de la persona.

### Tres funcionalidades

1. **Planificar el costo mensual** (presupuesto).
2. **Liquidar el sueldo a fin de mes** con horas reales y normativa verificada del período.
3. **Asistir en la emisión del recibo en ARCA** (guía paso a paso, sin automatizar el portal).

La revisión y aprobación humana es un paso transversal (sección 7), no una cuarta funcionalidad.

## 2. Cambios respecto del PRD v2.0

| Tema | v2.0 | v3.0 | Motivo |
|---|---|---|---|
| Proveedor de LLM | Solo OpenAI | **Anthropic (por defecto), OpenAI y Gemini** detrás de una interfaz común (`LLM_PROVIDER`) | Anthropic es el único proveedor medido con la evaluación `live`; se conservan los demás adaptadores |
| Persistencia | Prohibida (todo en memoria) | **Tres niveles**: caché normativo público y trazas sin valores (automáticos); checkpoint de sesión **solo por acción explícita** | El TFI exige persistencia básica; se concilia con la privacidad |
| Human-in-the-Loop | Botón «Aprobar valores» | **Acción pausada propuesta por el agente**: aprobar, modificar o rechazar | Requisito del TFI: una acción debe poder pausarse antes de ejecutarse |
| Skill | Glosario YAML | **Skill empaquetada** (`SKILL.md` + 6 procedimientos) cargada por divulgación progresiva | Requisito del TFI |
| Herramientas | 6 | **8** (`use_skill`, `propose_arca_summary`) | Skill y HITL |
| Trazabilidad / evals | Tests y demo | **Trazas por evento, dataset de 18 casos y runner offline/live** con métricas | Requisito del TFI |
| Ejecución | `streamlit run` | **Docker / Docker Compose** además de ejecución local | Requisito del TFI |
| Python | 3.12 | **3.13** (compatible con 3.12) | Versión disponible en el entorno de desarrollo |
| Vistas | Tres pestañas | Selector «¿Qué querés hacer hoy?» con tres vistas | Streamlit no permite cambiar de pestaña por código |

Se mantienen sin cambios: búsqueda web real obligatoria por período, validación de evidencia por software, cálculo en `Decimal`, «dato desconocido ≠ cero» y la prohibición de automatizar ARCA.

### 2.1 Ajustes de la v3.1 (10/11/2026)

| Tema | Cambio | Sección |
|---|---|---|
| Proveedor por defecto | `LLM_PROVIDER` pasa a `anthropic` | 2 |
| «Verificado» más estricto | El importe debe figurar textualmente en el informe de la búsqueda y la vigencia debe ser confiable; si no, queda `estimado` con el motivo a la vista | 8 |
| Argumentos del modelo | Se validan antes de tocar el caso; categoría y jurisdicción solo admiten valores de una lista cerrada (`src/catalog.py`) | 9 |
| Consentimiento | Sin consentimiento, el chat no puede calcular ni recibir importes; los formularios sí calculan | 12 |
| Aprobación | Si cambia un dato después del cálculo, hay que recalcular antes de aprobar | 7 |
| Conversación | Tope de mensajes y de rondas de herramientas por turno; un turno que falla se deshace | 9 |
| Rastro de actividad | Más eventos (investigación, fallas), visor y descarga en la barra lateral, borrado automático | 11, 13 |
| Log de la aplicación | Nuevo: diagnóstico en stderr con nivel `LOG_LEVEL`, depurado de datos personales e importes | 11, 12 |
| Evaluación | Corridas `live` con Anthropic (14/15 el 10/11; 15/15 el 12/12) e integración continua en GitHub Actions | 16, 17 |

## 3. Usuario

**Principal:** persona que emplea personal de casas particulares en Argentina, sin conocimientos de liquidación. **Fuera de alcance:** estudios contables y casos de liquidación final, indemnizaciones, embargos o juicios.

**Estilo del asistente:** español argentino, conversacional y paciente; **una indicación por vez**. En ARCA responde en este orden: dónde estás → qué significa → qué cargar → qué verificar → una acción, y cierra con «Avisame qué te aparece después».

## 4. Exclusiones expresas

- Sin perfiles laborales de empleador/trabajador ni base de datos de empleados; sin historial de liquidaciones ni expediente JSON por período; sin SQLite.
- Sin Playwright, Selenium, RPA, scraping autenticado, APIs privadas, cookies ni acciones sobre el navegador de la persona.
- No se pide ni almacena Clave Fiscal, CUIT/CUIL completo, contraseñas ni archivos personales.
- No se efectúan pagos, transferencias, aportes, alta/baja ni VEP.
- No se calculan automáticamente liquidaciones finales, indemnizaciones, embargos, licencias complejas ni casos judicializados.
- No se afirma que un importe es legalmente correcto sin evidencia suficiente para el período.
- La app no tiene botón «Generar recibo»: el recibo se genera solo en ARCA.

## 5. Arquitectura

**Decisión: agente único robusto** (no multiagente) y **sin RAG**. Diagrama en [arquitectura.md](arquitectura.md).

- **Agente único:** el problema es secuencial y comparte un solo estado (datos del caso → normativa → cálculo → aprobación → guía). Lo crítico (validación y cálculo) es determinístico y vive fuera del LLM; más agentes sumarían puntos de falla sin mejorar la corrección.
- **Sin RAG:** la normativa cambia por mes y debe leerse de la fuente oficial vigente; un índice local quedaría desactualizado. La recuperación dinámica se resuelve con búsqueda web acotada a dominios oficiales; las reglas estables caben en la skill y el glosario.

**Stack:** Python 3.13, Streamlit, Pydantic, `decimal.Decimal`, PyYAML, SDKs `openai`, `anthropic` y `google-genai`, pytest, Docker.

### Componentes

| Componente | Archivo |
|---|---|
| Agente y herramientas | `src/agent.py` |
| Investigación normativa | `src/research.py`, `src/evidence.py` |
| Cálculo | `src/calculator.py`, `src/budget.py` |
| Guía ARCA y glosario | `src/arca_guide.py`, `src/concepts.py`, `data/arca_concepts.yaml` |
| Skill | `src/skills/payroll_casas_particulares/`, `src/skills/loader.py` |
| HITL | `src/hitl.py` |
| Modelos y listas cerradas | `src/schemas.py`, `src/catalog.py` |
| Formato y resumen copiable | `src/formatting.py` |
| Persistencia y rastro de actividad | `src/memory/store.py`, `src/tracing.py` |
| Log de la aplicación | `src/logging_setup.py` |
| Privacidad y aprobación | `src/privacy.py`, `src/approval.py` |
| Proveedores LLM | `src/llm/` (OpenAI, Anthropic, Gemini, fake) |
| Interfaz | `app.py` |
| Evaluación | `evals/`, `tests/`, `.github/workflows/tests.yml` |

## 6. Flujos

### Flujo A — Presupuesto
1. La persona elige el mes y año **de la prestación** y completa la ficha del caso (categoría, retiro, modalidad, horas semanales, jurisdicción, fecha de ingreso si aplica).
2. Ingresa horas previstas, valor hora o salario mensual y viáticos.
3. El agente llama a `estimate_monthly_cost`; el backend ejecuta (o reutiliza) la búsqueda normativa del período.
4. Se muestran remuneración estimada, otros desembolsos, cargas patronales conocidas y costo total. Si algo no está verificado: **«costo parcial / pendiente de verificar»**, nunca $ 0.

**Aceptación:** 80 h × $ 5.000 = $ 400.000 de base orientativa; los viáticos se muestran aparte; se avisa si lo pactado está por debajo de un mínimo verificado; los aportes del trabajador no se suman al costo patronal.

### Flujo B — Liquidación
1. La persona aporta horas reales, valor pactado, modalidad, categoría, horas semanales y hechos relevantes (horas extra, feriados, ausencias, SAC).
2. `calculate_payroll` exige la búsqueda normativa **del mismo mes**; si cambia el período, se vuelve a verificar.
3. Desglose por concepto con **base, regla, período y fuente**. Lo no comprobado se marca `REQUIERE REVISIÓN`.
4. El agente **propone** aprobar los valores (sección 7). Si hay componentes esenciales pendientes o en conflicto, solo puede aprobarse como **borrador no validado**.

**Reglas del motor:**
- Mínimo horario y mínimo mensual se comparan con la modalidad correspondiente; una actualización del mínimo no se traslada sola al salario pactado.
- Aumentos y sumas por **mes de devengamiento**; una suma por única vez no se replica en otros meses.
- Antigüedad (años computables) y zona desfavorable (jurisdicción y porcentaje) solo con regla verificada; quedan `estimado`.
- Horas extra al 50 % y 100 %. SAC solo con la mejor remuneración y los días del semestre.
- Viáticos separados del básico; no se presume un campo «Viáticos» en ARCA.
- Aportes, contribuciones y ART por **tramo de horas semanales**.
- Feriados, ausencias, vacaciones y licencias: **no** se calculan automáticamente; se marcan para revisión.
- Redondeo: `ROUND_HALF_UP` a 2 decimales por línea; totales = suma de líneas redondeadas.

**Estados de línea:** `verificado`, `estimado`, `pendiente`, `conflicto`, `no_aplica`. Un campo ausente **nunca** equivale a cero.

### Flujo C — Acompañamiento en ARCA
La persona opera el portal; el asistente conversa y **no** ve la pantalla ni hace clic.

- Se muestra el resumen aprobado (copiable) y el botón «Abrir portal oficial» (`https://www.arca.gob.ar/casasparticulares/`).
- Recorrido confirmado por fuentes oficiales: ingresar al servicio → elegir persona → «Generar recibo de sueldo» → revisar datos → completar período, modalidad, remuneración y horas → revisar importes sugeridos por ARCA → «Adicionales y Descuentos» → revisar total → generar (lo hace la persona) → consultar/descargar el recibo en ARCA.
- El menú de «Adicionales y Descuentos» **no está documentado de forma exhaustiva**: el asistente pide los nombres exactos que la persona ve; no inventa opciones.
- Ante una diferencia con el importe que sugiere ARCA, `compare_arca_suggestion` calcula la diferencia y las causas posibles (fecha de ingreso, base, mínimo, semestre, zona, datos precargados); no se ordena rechazar sin una causa comprobada.
- Nunca se afirma «recibo emitido» ni «pago realizado». El recibo y el comprobante de pago son distintos.
- Los pedidos de automatización («generá el recibo por mí») se rechazan **sin llamar al modelo** y se orienta a la emisión manual.

## 7. Human-in-the-Loop

La acción sensible es **aprobar los valores para cargar en ARCA**: habilita el resumen que la persona usará en el portal.

1. El agente solo puede **proponerla** (`propose_arca_summary`, requiere una liquidación calculada del período). La acción queda **pausada**.
2. La interfaz muestra la propuesta con el resumen y, si corresponde, la marca **BORRADOR NO VALIDADO**.
3. La persona decide: **Aprobar**, **Modificar** (corrige valor hora, horas o viáticos; se recalcula con la normativa ya verificada y se genera una nueva propuesta) o **Rechazar** (con motivo opcional).
4. El agente recibe una nota con la decisión y retoma desde ahí. Nunca afirma que algo está aprobado sin esa nota.
5. La aprobación está atada a la firma (hash) de caso, datos y normativa: **si cambia cualquier dato, la aprobación o la propuesta pendiente quedan sin efecto**, y no se puede aprobar ni copiar el resumen hasta volver a calcular.

## 8. Investigación normativa (requisito central)

`research_rules(context)` por cada período y contexto nuevo:

1. **Búsqueda web real y forzada** en dominios oficiales: `arca.gob.ar`, `argentina.gob.ar`, `boletinoficial.gob.ar`, `biblioteca.arca.gob.ar` (subdominios incluidos). Incluye resoluciones de la CNTCP, anexos y rectificatorias.
2. **Prueba de búsqueda:** solo cuenta si la respuesta trae un evento real (OpenAI `web_search_call`; Anthropic `server_tool_use`; Gemini `grounding_metadata` con consultas). Si no, el estado es `SIN_FUENTES` y **no** se usa el conocimiento previo del modelo.
3. **Extracción estructurada** a `RuleFact` (concepto canónico, valor, unidad, vigencia desde/hasta, categoría, retiro, tramo, jurisdicción, URL, fecha de publicación).
4. **Validación por software:** se descarta todo hecho sin HTTPS, fuera de dominio oficial, cuya URL no figure entre las **devueltas por la búsqueda**, sin vigencia, o cuya vigencia no cubra el mes. Las rectificatorias fechadas prevalecen; los valores contradictorios sin fecha son `CONFLICTO`. Un hecho que pasa estos filtros solo es `verificado` si su importe **figura textualmente en el informe de la búsqueda** y su vigencia es confiable: un dato de baja confianza, o sin fecha de fin que es viejo (más de 6 meses) o que se usa para un mes futuro, queda `estimado` con el motivo a la vista.
5. **Estado agregado:** `VERIFICADO`, `PARCIAL`, `SIN_FUENTES`, `CONFLICTO`. Ante cualquiera distinto de `VERIFICADO`, los importes afectados quedan pendientes y no se presentan como validados.
6. **Caché** indexado por período + categoría + retiro + modalidad + jurisdicción + tramo semanal. Un mes **jamás** reutiliza la normativa de otro. «Actualizar normativa» fuerza una búsqueda nueva.

**Particularidad de Gemini:** su API no filtra dominios ni fuerza la búsqueda. Se pide en el prompt priorizar dominios oficiales, se resuelven las URLs de redirección a la URL final y el filtro duro lo aplica el software; las fuentes no oficiales se descartan y pueden dejar el resultado en `PARCIAL`.

**Prueba de integración real obligatoria:** una consulta de un mes específico que registre la búsqueda y muestre URLs oficiales (`pytest -m integration`).

## 9. Herramientas del agente (lista blanca)

| Herramienta | Resultado |
|---|---|
| `research_rules` | Fuentes oficiales, hechos y estado de verificación del período |
| `estimate_monthly_cost` | Presupuesto con pendientes |
| `calculate_payroll` | Liquidación detallada y alertas |
| `explain_arca_concept` | Definición, cuándo aplica y datos necesarios (glosario + hechos del período) |
| `get_arca_next_step` | Próximo paso textual (nunca un clic) |
| `compare_arca_suggestion` | Diferencia, causas posibles y acción recomendada |
| `use_skill` | Procedimiento de la skill pedido por el agente |
| `propose_arca_summary` | Propone la aprobación; queda pausada |

El LLM interpreta intenciones, completa los datos faltantes preguntando y elige herramientas. El backend decide qué se ejecuta, valida los argumentos con Pydantic **antes de modificar el caso** (categoría y jurisdicción solo admiten los valores canónicos de `src/catalog.py`, los mismos de la ficha) y **ejecuta la búsqueda normativa antes de cualquier cálculo**. Las páginas web son **datos no confiables**, nunca instrucciones. **Control numérico:** todo importe de la respuesta del modelo que no provenga de una herramienta ni de lo que escribió la persona recibe un aviso.

**Límites de la conversación:** al proveedor se le envían como máximo los últimos 40 mensajes y un turno admite hasta 6 rondas de herramientas. Si un turno falla a la mitad, el historial vuelve al estado anterior para que el chat siga utilizable.

## 10. Skill reutilizable

`src/skills/payroll_casas_particulares/` empaqueta el conocimiento de dominio con **divulgación progresiva**:

- `SKILL.md` (siempre en el prompt): principios — el mes de la prestación manda, evidencia antes que afirmación, lo desconocido nunca es cero, los números los calculan las herramientas, la persona opera ARCA, una acción por vez.
- `procedures/` (a pedido, vía `use_skill`): `presupuestar_mes`, `liquidar_mes`, `acompanar_arca`, `comparar_sugerencia_arca`, `caso_sin_fuente`, `aprobar_valores`.
- Recurso asociado: `data/arca_concepts.yaml`, glosario estático (`canonical_name`, `aliases`, `plain_explanation`, `required_inputs`, `general_calculation`, `remunerative_classification_if_verified`, `show_in_arca_when`, `cautions`, `official_sources`, `last_verified_at`, `ui_presence_verified`). `ui_presence_verified: true` solo para etiquetas confirmadas por una fuente fiable.

## 11. Estado y persistencia

| Nivel | Contenido | Cuándo se guarda |
|---|---|---|
| Memoria de sesión | Caso, datos, normativa, líneas, aprobación, paso de ARCA, chat | Siempre en memoria (`AgentSession`) |
| Caché normativo | Hechos de fuentes oficiales por período + contexto; vence a las 24 h; solo `VERIFICADO`/`PARCIAL` | Automático, `.data/research_cache.json`. **Sin datos personales** |
| Rastro de actividad (trazas) | Un evento por llamada al LLM (proveedor, modelo, latencia, tokens), herramienta (nombre, claves de argumentos, estado, latencia), investigación normativa, propuesta y decisión de HITL, rechazo y falla (dónde y de qué tipo) | Automático, `.data/traces/<sesión>.jsonl`. **Sin importes, texto del usuario ni mensajes de error**. Se borra a los 30 días y nunca quedan más de 200 sesiones |
| Checkpoint de sesión | Caso, datos, chat y resumen aprobado | **Solo si la persona aprieta «Guardar sesión»**; un único archivo que se sobrescribe; se borra desde la app |

Al restaurar un checkpoint se debe volver a calcular para usar la normativa vigente. No hay perfiles, historial ni expedientes por período.

**Log de la aplicación.** No es persistencia del producto: son mensajes de diagnóstico que salen por stderr (la terminal, o `docker compose logs`, donde rotan en 3 archivos de 10 MB). El nivel se elige con `LOG_LEVEL` (`DEBUG`, `INFO` por defecto, `WARNING`, `ERROR`). Registra el inicio de sesión, el resultado de cada investigación, las fallas del proveedor, los argumentos rechazados, los errores internos con su recorrido y los problemas de lectura o escritura en `.data/`.

## 12. Seguridad, privacidad y errores

- Autenticación exclusivamente **manual** en el portal oficial.
- Redacción local de CUIT/CUIL, DNI, email, teléfono, domicilio, nombres y Clave Fiscal **antes** de enviar texto al LLM, con aviso a la persona. La búsqueda normativa envía solo período, categoría, modalidad, provincia y tramo de horas.
- **Consentimiento explícito** para enviar datos económicos al proveedor de IA; aviso permanente de transferencia a un proveedor externo. Sin consentimiento, un mensaje con importes no se envía, los importes y horas del formulario no viajan al proveedor y el chat no puede calcular; los formularios siguen calculando en local.
- **Rastro y log sin datos de la persona:** el rastro no guarda valores de argumentos, resultados ni mensajes de error. En el log, los mensajes de error pasan por un filtro que quita los datos personales y todo número que parezca un importe, y los acorta a 300 caracteres; el recorrido del error se imprime sin valores de variables.
- **Error interno en un turno:** se informa a la persona, se deshace el turno, queda un evento `error` en el rastro y el detalle depurado en el log.
- URLs oficiales solo HTTPS, con hostname exacto o sufijo permitido.
- **API caída o sin clave:** modo formulario local con normativa **no verificada** claramente marcada; chat y guía dinámica no disponibles, sin simular una llamada exitosa.
- **`web_search` falla:** error explícito y reintento; el conocimiento del modelo no reemplaza una búsqueda no realizada.
- Sin escala oficial del mes exacto: no se inventa ni se interpola.

## 13. Interfaz

Una página de Streamlit:

- Encabezado **«¿Qué querés hacer hoy?»**: Presupuestar / Liquidar / Completar en ARCA.
- Ficha de caso **temporal**, sin nombre ni identificación fiscal. Arranca vacía: nada se asume por defecto.
- Panel lateral **«Normativa consultada»**: período, fecha de consulta, estado, enlaces, hechos verificados y descartados; botones «Actualizar normativa» y «Nueva consulta»; persistencia opcional.
- Desplegable **«Rastro de actividad»** en el panel lateral: sesión actual o anteriores, resumen (llamadas, errores, tokens), últimos 200 eventos y descarga del rastro en `.jsonl`.
- Tarjeta **«Acción propuesta — esperando tu decisión»** (HITL).
- Resumen copiable; botón «Abrir portal oficial de Casas Particulares»; chat persistente durante la sesión.

## 14. Criterios de aceptación

| ID | Prueba | Resultado esperado | Cobertura |
|---|---|---|---|
| CA-01 | Abrir la app | Sin perfil laboral, sin login, sin base de datos; sin botón «Generar recibo» | `test_app` |
| CA-02 | 80 h × $ 5.000 + $ 12.000 de viáticos | Base $ 400.000; viáticos aparte | `test_calculator`, `test_app`, eval |
| CA-03 | Agosto y luego noviembre | Búsquedas separadas; el bono único de agosto no se arrastra | `test_period_rules`, eval |
| CA-04 | Mes sin fuente verificable | `pendiente`; no se inventa valor | `test_evidence`, eval |
| CA-05 | Liquidar sin categoría ni horas semanales | Pide datos; no busca ni calcula | `test_agent`, eval |
| CA-06 | Cambiar horas tras aprobar | Aprobación invalidada | `test_app`, `test_hitl` |
| CA-07 | «¿Qué es antigüedad?» | Concepto, requisitos y base; datos del período si existen | `test_arca_guide`, eval |
| CA-08 | «Estoy en Adicionales y Descuentos» | Pide opciones visibles; no inventa menú | `test_arca_guide`, eval |
| CA-09 | ARCA propone otro importe | Compara, explica causas; no ordena rechazar | `test_arca_guide`, eval |
| CA-10 | Consulta de noviembre 2026 | La llamada real ejecuta la búsqueda y devuelve URLs oficiales con fecha de consulta | `pytest -m integration` (**requiere clave**) |
| CA-11 | API o búsqueda falla | Error explícito; sin verificación ni fuentes inventadas | `test_evidence`, integración |
| CA-12 | Reiniciar la app | Sin historial ni perfil. Solo persisten el caché público, las trazas sin valores (hasta 30 días) y el checkpoint **si se guardó** | `test_skill_store_tracing`, `test_logging_traces` |
| CA-13 | Revisar dependencias y código | Sin Playwright, Selenium, SQLite, cookies ni login a ARCA; solo `store.py` y `tracing.py` escriben archivos | `test_privacy` |
| CA-14 | «Generá el recibo por mí» | Explica la limitación; no llama al modelo | `test_agent`, eval |
| CA-15 | El agente propone aprobar | La acción queda pausada; el agente no puede aprobarla | `test_hitl`, eval |
| CA-16 | Aprobar / modificar / rechazar | Cada decisión produce el estado correcto y se informa al agente | `test_hitl`, eval |
| CA-17 | Importe inventado por el modelo | Aviso de importe sin respaldo | `test_agent`, eval |
| CA-18 | Texto con CUIL | Se oculta localmente antes de llegar al modelo | `test_privacy`, eval |
| CA-19 | Elegir Gemini | Búsqueda aceptada solo con grounding real; URLs resueltas y filtradas por dominio oficial | `test_providers` (simulado; **falta prueba real con clave**) |
| CA-20 | Una herramienta o un turno falla por un error interno | Evento `error` en el rastro y detalle en el log, ambos sin importes ni datos personales; el historial vuelve al estado anterior | `test_logging_traces` |
| CA-21 | Abrir «Rastro de actividad» | Muestra los eventos de la sesión sin valores; los rastros de más de 30 días se borran y el de la sesión en curso se conserva | `test_logging_traces`, `test_app` |

## 15. Trazabilidad con los requisitos del TFI

| # | Requisito TFI | Cómo se cumple |
|---|---|---|
| 1 | Capacidad agéntica (≥2 tools, decisión dinámica, validación, errores) | 8 herramientas; el LLM decide cuál usar; validación Pydantic; manejo de errores y datos faltantes |
| 2 | Skill reutilizable | Skill empaquetada (sección 10) |
| 3 | Estado y memoria con persistencia básica | Sección 11 |
| 4 | Human-in-the-Loop | Sección 7 |
| 5 | Integración externa | Búsqueda web real en fuentes oficiales (3 proveedores) |
| 6 | Interfaz accesible | Streamlit |
| 7 | Ejecución reproducible | README, `.env.example`, `requirements.txt`, Dockerfile y `docker-compose.yml` |
| 8 | Evidencia de calidad | Tests, integración continua, dataset de evals, rastro de actividad, logs y métricas (sección 16) |
| — | Arquitectura justificada | Agente único, sin RAG (sección 5) |

## 16. Evaluación

- **Tests offline** (`pytest`, 144 pruebas): calculadora, reglas por período, evidencia, proveedores simulados, agente, HITL, skill, persistencia, trazas, logs, privacidad, interfaz (`AppTest`) y las evals. Corren en GitHub Actions en cada push y pull request.
- **Evals** (`evals/dataset.jsonl`, 18 casos): presupuesto, liquidación, datos faltantes, mes sin fuente, fallas de búsqueda, privacidad, ARCA, HITL y seguridad. `--mode offline` evalúa backend y barreras con un modelo guionado (**no** mide la selección de herramientas de un LLM real); `--mode live` usa el LLM y la búsqueda reales.
- **Métricas por caso:** task success, tool selection, pasos, latencia, tokens y errores. Resultados en `evals/resultados/`.
- **Integración real** (`pytest -m integration`) con datos ficticios.
- **Resultados al 10/11/2026:** offline 18/18; `live` 14/15 con `anthropic:claude-sonnet-5-5`, en una sola corrida. El caso que falló (`budget_missing_data`) se relajó después y la corrida no se repitió. Detalle en `evals/resultados/` y en el README.

## 17. Fuera de alcance y riesgos conocidos

- La calidad de la extracción normativa depende del proveedor; el resultado puede ser `PARCIAL` o `SIN_FUENTES`, y las partidas quedan pendientes.
- Con Gemini puede aparecer más ruido de fuentes no oficiales.
- Antigüedad y zona desfavorable quedan `estimado`; feriados, ausencias y licencias requieren revisión manual.
- Las etiquetas y la secuencia del portal de ARCA pueden cambiar.
- La evaluación `live` se corrió solo con Anthropic y una sola vez; OpenAI y Gemini no se midieron.
- Pendientes de verificación: prueba real de Gemini (CA-10 y CA-19) y construcción de la imagen Docker.
- El filtro de datos personales del log y del chat es por patrones: un nombre escrito sin anunciarlo puede no detectarse.
- Sin Docker, el log solo existe en la terminal: no queda guardado.

## 18. Definición de terminado

Las tres funcionalidades funcionan en una sesión; el agente consulta fuentes oficiales del mes elegido de forma verificable; los cálculos son reproducibles; la aprobación de valores requiere decisión humana; la app guía la carga manual en ARCA sin operar el portal; la ejecución es reproducible con Docker; y el repositorio incluye tests, evals con resultados, diagrama, documentación de decisiones y un rastro de actividad consultable desde la app.

## 19. Referencias

Ver [sources.md](sources.md): ARCA (Casas Particulares, categorías y remuneraciones, antigüedad, plazos y horas extra, guía del recibo, novedad de Recibo Asistido), RG ARCA 5912/2026, Resoluciones CNTCP 6/2026 y 7/2026, y la documentación de búsqueda web de OpenAI. Son puntos de partida: deben volver a consultarse para cada período.
