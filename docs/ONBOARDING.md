# Guía de onboarding

Esta guía es para quien abre el repositorio por primera vez. Explica qué hace el proyecto, cómo está armado y, sobre todo, **por qué** está armado así. No hace falta saber nada de liquidación de sueldos ni haber construido un agente antes.

Tiempo estimado: 45 minutos de lectura y 15 para ponerlo a andar.

> La aplicación, los comentarios del código y el resto de la documentación están en español, porque el producto es para gente en Argentina. Esta guía cita los nombres en español del código y de la interfaz tal como aparecen.

**Contenido**

1. [Qué es esto, en dos minutos](#1-qué-es-esto-en-dos-minutos)
2. [La idea central: quién hace qué](#2-la-idea-central-quién-hace-qué)
3. [Ponerlo a andar](#3-ponerlo-a-andar)
4. [Qué pasa cuando alguien escribe "liquidá noviembre"](#4-qué-pasa-cuando-alguien-escribe-liquidá-noviembre)
5. [Mapa del repositorio y orden de lectura](#5-mapa-del-repositorio-y-orden-de-lectura)
6. [Las decisiones de arquitectura, una por una](#6-las-decisiones-de-arquitectura-una-por-una)
7. [Cómo hacer los cambios más comunes](#7-cómo-hacer-los-cambios-más-comunes)
8. [Cómo se prueba](#8-cómo-se-prueba)
9. [Qué falta resolver](#9-qué-falta-resolver)
10. [Glosario](#10-glosario)

Documentos relacionados: [README](../README.md) (resumen y cómo correrlo), [arquitectura.md](arquitectura.md) (diagrama de componentes), [PRD.md](PRD.md) (especificación del producto), [COSTS.md](COSTS.md) (cuánto cuesta mantenerlo andando en la nube).

---

## 1. Qué es esto, en dos minutos

En Argentina, quien emplea a una persona en su casa (limpieza, cuidado de personas, etc.) tiene que pagarle según una escala salarial oficial que cambia casi todos los meses, y después cargar el recibo a mano en el portal de ARCA, el organismo recaudador. Es fácil equivocarse: el mínimo de noviembre no es el de agosto, hay adicionales por antigüedad y por zona, y el portal pide datos con nombres poco claros.

Este proyecto es un **asistente** que hace tres cosas:

| Vista | La pregunta que responde |
|---|---|
| **Presupuesto** | "¿Cuánto me va a costar este mes?" |
| **Liquidación** | "¿Cuánto tengo que pagar exactamente, con las horas reales y las reglas de este mes?" |
| **Te acompaño en ARCA** | "¿Qué cargo en cada pantalla del portal?" |

También tiene un chat, para que la persona pueda pedir todo esto en lenguaje natural.

Lo que el asistente deliberadamente **no** hace: no se loguea en ARCA, no pide la clave fiscal (Clave Fiscal) y no emite el recibo. Solo calcula, explica y guía.

---

## 2. La idea central: quién hace qué

Si te llevás una sola cosa de esta guía, que sea esta:

> **El modelo de IA lleva la conversación y decide qué herramienta usar. Las cuentas, la verificación de fuentes y las aprobaciones las hace código Python común y corriente, que no puede inventar cosas.**

Un modelo de lenguaje es muy bueno entendiendo "liquidá noviembre, trabajó 80 horas" y muy malo garantizando que 4.400 × 80 dé siempre 352.000, o que una norma realmente exista. Por eso el sistema se divide en tres capas, y a cada capa le está prohibido hacer el trabajo de otra.

```mermaid
flowchart TB
    subgraph C1["Capa 1 — Interfaz (app.py)"]
        UI["Formularios, chat y botones<br/>La decisión humana vive acá: Aprobar, Modificar, Rechazar"]
    end
    subgraph C2["Capa 2 — Agente (src/agent.py)"]
        AG["El modelo de IA entiende el pedido,<br/>pregunta lo que falta y elige herramientas"]
    end
    subgraph C3["Capa 3 — Núcleo determinístico (resto de src/)"]
        direction LR
        EV["Evidencia<br/>¿la fuente es oficial y vigente?"]
        CALC["Calculadora<br/>sumas con Decimal"]
        HITL["Aprobación<br/>firma de los datos"]
        PRIV["Privacidad<br/>redacción y consentimiento"]
    end
    UI --> AG
    AG -->|"solo a través de 8 herramientas"| C3
    C3 -->|"resultados con un estado: verificado, estimado, pendiente…"| AG
    AG --> UI
    UI -->|"los formularios también pueden calcular sin pasar por el modelo"| C3
```

"Determinístico" significa que las mismas entradas siempre dan la misma salida. La capa 3 nunca llama al modelo para decidir nada, salvo en un punto controlado (la búsqueda de normativa), y aun ahí el software valida lo que el modelo trajo.

---

## 3. Ponerlo a andar

### Requisitos

- Python 3.13 (o Docker Desktop, si preferís no instalar Python).
- Una API key de Anthropic para usar el chat y la búsqueda. Sin key la app igual abre en "modo formulario": calcula, pero marca la normativa como no verificada.

### Pasos

```powershell
git clone https://github.com/suessue/casas-particulares-agent.git
cd casas-particulares-agent
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env          # then fill in ANTHROPIC_API_KEY
```

Corré primero los tests. No usan red ni key, y tardan unos segundos; si pasan, tu entorno está bien:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Después la aplicación:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

O con Docker: `docker compose up --build`, y después abrí http://localhost:8501.

### Qué deberías ver

1. Un formulario de caso **vacío**: categoría, con retiro o sin retiro, modalidad de pago, horas y jurisdicción, todo sin seleccionar. Es a propósito (mirá la [decisión 6.5](#65-un-valor-desconocido-nunca-es-cero)).
2. Después de completar el formulario y apretar "Calcular", la barra lateral muestra "Fuentes consultadas" con enlaces a sitios oficiales. La primera búsqueda de un mes dado tarda alrededor de un minuto y medio.
3. En la barra lateral, "Rastro de actividad": la lista de lo que hizo el agente en tu sesión.

> **Ojo con el costo.** Cada mensaje del chat y cada búsqueda gasta crédito de tu key. Para experimentar sin gastar, usá los tests y la evaluación offline (sección 8). Los números están en [COSTS.md](COSTS.md).

---

## 4. Qué pasa cuando alguien escribe "liquidá noviembre"

("Liquidá noviembre" quiere decir "hacé la liquidación de noviembre".) Seguir un pedido de punta a punta es la forma más rápida de entender el código. Cada paso nombra el archivo donde ocurre.

```mermaid
sequenceDiagram
    autonumber
    actor P as Persona
    participant UI as app.py
    participant AG as Agente (agent.py)
    participant LLM as Modelo de IA
    participant R as research.py + evidence.py
    participant C as calculator.py
    participant H as hitl.py

    P->>UI: "Liquidá noviembre, 80 horas a ARS 5.000"
    UI->>AG: handle(text)
    Note over AG: privacy.py oculta CUIT, nombres, etc.<br/>¿Hay montos pero no hay consentimiento? Frena acá.
    AG->>LLM: instrucciones + estado del caso + historial + 8 herramientas
    LLM-->>AG: "Quiero llamar a calculate_payroll con estos datos"
    Note over AG: Valida los argumentos sobre una copia.<br/>Solo si son válidos se guardan en el caso.
    AG->>R: ¿qué reglas aplican en 2026-11 para este caso?
    R->>LLM: búsqueda web, solo dominios oficiales
    LLM-->>R: informe + URLs citadas
    Note over R: Descarta cualquier dato sin URL oficial citada,<br/>fuera de su período de vigencia o ausente del informe.
    R-->>AG: hechos normativos, cada uno con un estado
    AG->>C: calcular con Decimal
    C-->>AG: líneas del recibo, cada una con su estado
    AG->>LLM: resultado de la herramienta
    LLM-->>AG: explicación en lenguaje simple
    Note over AG: Guarda numérica: ¿algún monto del texto<br/>no viene de una herramienta? Se agrega una advertencia.
    AG-->>UI: respuesta + advertencias
    P->>UI: "Dale, aprobalo"
    AG->>H: propose_arca_summary → acción PAUSADA
    P->>UI: Botón Aprobar / Modificar / Rechazar
    UI->>H: decisión humana (el modelo no puede tomarla)
```

Tres cosas para notar:

- **Pasos 3 y 4**: el modelo nunca ejecuta nada. Solo *pide* una herramienta; Python la ejecuta, después de validar.
- **Pasos 5 a 8**: la única vez que se le pide al modelo un dato del mundo (la normativa), el resultado pasa por un filtro de software antes de usarse.
- **Pasos 16 y 17**: aprobar es un botón de la interfaz. No hay ninguna frase que el modelo pueda escribir que marque un recibo como aprobado.

---

## 5. Mapa del repositorio y orden de lectura

```
app.py                      Interfaz Streamlit (una sola página)
src/
  schemas.py                Los tipos de datos de todo el sistema  ← empezá acá
  catalog.py                Listas cerradas: categorías y jurisdicciones
  calculator.py, budget.py  Las cuentas (liquidación y presupuesto)
  evidence.py               Reglas para aceptar o rechazar un dato normativo
  research.py               Búsqueda de la normativa del mes + extracción
  agent.py                  El agente: herramientas, bucle de conversación, guardas
  hitl.py, approval.py      Aprobación humana y firma de los datos
  privacy.py                Redacción de datos personales y detección de montos
  arca_guide.py             Pasos del portal y comparación con lo que sugiere ARCA
  concepts.py               Glosario (lee data/arca_concepts.yaml)
  skills/                   Conocimiento del dominio como texto (SKILL.md + procedimientos)
  llm/                      Adaptadores de proveedores: Anthropic, OpenAI, Gemini y uno falso
  memory/store.py           Archivos en .data/: caché, rastros, sesión guardada
  tracing.py                Rastro de actividad por sesión
  logging_setup.py          Log de la aplicación
data/arca_concepts.yaml     Glosario de conceptos (sin montos)
evals/                      Casos de evaluación del agente y su ejecutor
tests/                      Tests automáticos
docs/                       Documentación
```

**Orden de lectura sugerido** (de simple a complejo):

| Orden | Archivo | Qué vas a entender |
|---|---|---|
| 1 | `src/schemas.py` | El vocabulario: `CaseContext` (el caso), `Inputs` (horas y montos), `RuleFact` (un dato normativo), `PayrollLine` (una línea del recibo) y los estados |
| 2 | `src/calculator.py` | Cómo se arma un recibo línea por línea, y qué pasa cuando falta un valor |
| 3 | `src/evidence.py` | Cuándo un dato de internet se acepta como "verificado" |
| 4 | `src/research.py` | Cómo se busca la normativa de un mes |
| 5 | `src/agent.py` | El bucle del agente. Es el archivo más largo; leelo con el diagrama de la sección 4 al lado |
| 6 | `src/hitl.py` | La aprobación humana |
| 7 | `app.py` | Cómo la interfaz usa todo lo anterior |

Los tests son buena documentación: cada `tests/test_X.py` muestra, con ejemplos cortos, qué se espera de `src/X.py`.

---

## 6. Las decisiones de arquitectura, una por una

Cada decisión tiene el mismo formato: **qué se decidió**, **por qué**, **qué se descartó**, **qué cuesta** y **dónde verlo**.

### 6.1 Un agente, no varios

**Qué.** Hay un único agente con ocho herramientas. No hay un "agente investigador" que le pasa trabajo a un "agente calculador".

**Por qué.** El trabajo es una secuencia sobre un estado compartido: datos del caso → normativa del mes → cálculo → aprobación → guía. Varios agentes tendrían que pasarse ese estado entre ellos, y cada traspaso es una oportunidad de perder un valor o de dejar pasar un monto sin respaldo. Además, las partes difíciles (validar fuentes, calcular) las resuelve Python, no un modelo, así que sumar agentes no las mejora.

**Descartado.** Una arquitectura multiagente. Rinde cuando hay tareas independientes que pueden correr en paralelo o que necesitan contextos separados; ninguna de las dos cosas pasa acá.

**Costo.** Todo el conocimiento va en un solo prompt, que se envía en cada llamada (mirá [COSTS.md](COSTS.md)).

**Dónde.** `src/agent.py`: la clase `Agent` y la lista `TOOLS`.

### 6.2 El modelo no hace aritmética

**Qué.** Todo monto sale de `src/calculator.py`, que usa el tipo `Decimal` de Python y redondea cada línea con una regla fija (`ROUND_HALF_UP`, el redondeo que se enseña en la escuela).

**Por qué.** Dos razones separadas:

- *Los modelos se equivocan en la aritmética*, y peor, se equivocan con seguridad. En un recibo, un error de 100 pesos es un problema legal.
- *Los números de punto flotante no son exactos*: en casi todos los lenguajes `0.1 + 0.2` no da `0.3`. `Decimal` hace las cuentas como las harías en papel.

**Refuerzo.** Como el modelo igual *escribe* la respuesta, hay una **guarda numérica**: después de cada respuesta, el código verifica que cada monto del texto venga de una herramienta o lo haya dicho la persona. Si no, se agrega una advertencia visible.

**Costo.** Cada regla de cálculo nueva hay que programarla y testearla; "explicárselo" al modelo no alcanza.

**Dónde.** `src/calculator.py` (`calculate_payroll`), `src/agent.py` (`numeric_guard`).

### 6.3 Una búsqueda web del mes, no un índice de documentos (RAG)

**Qué.** Para saber qué reglas aplican en un mes dado, el sistema hace una búsqueda web real restringida a cuatro dominios oficiales. No hay un índice local de documentos.

**Por qué.** La escala cambia casi todos los meses. Un índice local se desactualiza sin avisar, y da la falsa tranquilidad de "haber consultado la normativa". La pregunta correcta siempre es "¿qué dice hoy la fuente oficial sobre *este* mes?".

**Descartado.** RAG (indexar normativa y recuperarla por similitud). Es la opción natural para conocimiento estable; acá el conocimiento estable es poco (glosario y procedimientos) y entra en el skill.

**Costo.** La búsqueda es lenta (unos 90 segundos) y es la operación más cara del sistema. Por eso su resultado se guarda 24 horas (decisión 6.11).

**Dónde.** `src/research.py` (`research_rules`), `src/evidence.py` (`ALLOWED_DOMAINS`).

### 6.4 "Verificado" lo decide el software, no el modelo

**Qué.** Un dato normativo se muestra como **verificado** solo si pasa cuatro controles hechos por código:

```mermaid
flowchart LR
    D["Dato que trajo el modelo<br/>p. ej. mínimo ARS 4.400 por hora"] --> A{"¿Hubo una búsqueda<br/>web real?"}
    A -- no --> X["SIN FUENTES<br/>no se usa"]
    A -- sí --> B{"¿La URL está en un dominio<br/>oficial y la citó<br/>la búsqueda?"}
    B -- no --> Y["Descartado"]
    B -- sí --> C{"¿Su período de vigencia<br/>cubre el mes pedido?"}
    C -- no --> Y
    C -- sí --> E{"¿El monto aparece<br/>textualmente en el informe, y<br/>la vigencia es confiable?"}
    E -- no --> Z["ESTIMADO<br/>con el motivo a la vista"]
    E -- sí --> V["VERIFICADO"]
```

**Por qué.** Es la promesa central del producto. Un modelo puede traer una URL real y asociarle un número mal leído o inventado; pedirle "no inventes" en el prompt no lo evita. Cada control cierra una falla concreta:

| Control | Falla que evita |
|---|---|
| Búsqueda real | Que el modelo responda de memoria con datos viejos |
| Dominio oficial y URL citada | Blogs, noticias, o una URL oficial que la búsqueda nunca devolvió |
| La vigencia cubre el mes | Usar en noviembre el bono único de agosto |
| Monto textual en el informe | Un número mal leído asociado a una fuente real |
| Vigencia confiable | Que una escala vieja "sin fecha de fin" se use para un mes futuro |

**Costo.** Es estricto: a veces un dato correcto termina como "estimado" porque el informe lo escribió en otro formato. Se eligió ese error antes que el contrario.

**Dónde.** `src/evidence.py` (`is_official_url`, `validate_facts`, `staleness_reason`), `src/research.py` (`flag_unsupported`).

### 6.5 Un valor desconocido nunca es cero

**Qué.** Cada línea del recibo tiene un estado: `verificado`, `estimado`, `pendiente`, `conflicto` o `no_aplica`. Si falta un valor necesario para una línea, la línea queda **pendiente** y el total se muestra como **parcial**. El formulario del caso arranca vacío, sin valores por defecto.

**Por qué.** En una planilla común, lo que no se sabe queda en 0 y el total parece completo. Acá eso significaría pagar de menos sin darse cuenta. Lo mismo pasa con los valores por defecto: si la categoría viniera preseleccionada, mucha gente calcularía con una categoría que no es la suya.

**Matiz.** "No sé" y "no aplica" son cosas distintas. Por eso la persona puede tildar "no corresponde antigüedad" o "no corresponde adicional por zona desfavorable": eso *sí* es un dato, y permite cerrar el total.

**Dónde.** `src/schemas.py` (`LineStatus`), `src/calculator.py` (`seniority_line`, `zone_line`, `summarize`).

### 6.6 Las herramientas son una lista cerrada, y sus argumentos se validan antes de guardarse

**Qué.** El modelo solo puede pedir las ocho herramientas de `TOOLS`. Lo que envía se valida **sobre una copia** del caso; solo si es válido se guarda ("validar, después confirmar"). Categoría y jurisdicción aceptan solo valores de una lista.

**Por qué.** Lo que escribe un modelo es texto no confiable, igual que lo que un usuario tipea en un formulario web. Sin esta regla pasó lo siguiente: el modelo mandó `period="noviembre 2026"`, la herramienta lo rechazó, pero el valor inválido ya había quedado guardado y rompió la pantalla siguiente. Y un `null` del modelo borró un valor que la persona había cargado.

**Dónde.** `src/agent.py` (`_merge`, `execute_tool`), `src/catalog.py`.

### 6.7 La aprobación es humana y está atada a los datos

**Qué.** El agente puede *proponer* aprobar los valores para ARCA; aprobar, modificar o rechazar es un botón. Además, cada cálculo guarda una **firma** (un resumen criptográfico de los datos y de las reglas usadas). Si después cambia cualquier valor, la firma ya no coincide y hay que recalcular antes de aprobar.

**Por qué.** Aprobar es la única acción con consecuencia en el mundo real: esos números se cargan en un organismo del Estado. Dos riesgos concretos:

- Que el modelo "se apruebe solo" porque alguien insistió. Solución: el estado de aprobación vive en la sesión y solo lo cambia la interfaz.
- Aprobar un cálculo desactualizado. El caso real detrás de la firma: se calcula con 80 horas, se edita a 120 y se aprueba; el resumen decía 120 horas con el monto de 80.

Este patrón se llama *human-in-the-loop* (HITL): una persona dentro del circuito de decisión.

**Dónde.** `src/hitl.py`, `src/approval.py` (`approval_signature`), `AgentSession.result_is_current` en `src/agent.py`.

### 6.8 Privacidad por diseño

**Qué.** Tres mecanismos independientes:

| Mecanismo | Qué hace | Dónde |
|---|---|---|
| Redacción local | Antes de enviar un mensaje al proveedor de IA, se ocultan CUIT/CUIL y DNI, e-mails, teléfonos, domicilios, nombres y la clave fiscal | `src/privacy.py` (`redact`) |
| Consentimiento para datos económicos | Si no se tilda la casilla, los montos y las horas no viajan al proveedor y el chat no calcula (los formularios sí, porque no usan el modelo) | `src/agent.py` (`_state_note`, `_calc`) |
| Rastros y logs sin valores | Lo que se guarda para diagnóstico nunca incluye montos ni el texto de la persona | `src/tracing.py`, `src/logging_setup.py` |

**Por qué.** Son datos laborales y personales de dos personas (el empleador y la trabajadora), y el proveedor de IA es un tercero.

**Límite honesto.** La redacción trabaja sobre patrones de texto. "María Pérez trabajó 80 horas", sin ninguna palabra que delate el nombre, pasa sin ocultarse. Es una red de seguridad, no una garantía.

### 6.9 El proveedor de IA es intercambiable

**Qué.** El agente no habla directamente con Anthropic, OpenAI ni Gemini. Habla con una interfaz de tres métodos (`chat`, `web_search`, `complete_json`), y cada proveedor tiene un adaptador que la implementa. Hay un cuarto adaptador, `FakeProvider`, que responde desde un guion fijo.

```mermaid
flowchart LR
    AG["Agente"] --> IF["Interfaz LLMProvider<br/>chat · web_search · complete_json"]
    IF --> A["AnthropicProvider"]
    IF --> O["OpenAIProvider"]
    IF --> G["GeminiProvider"]
    IF --> F["FakeProvider<br/>(tests, sin red)"]
```

**Por qué.**

- *Tests rápidos y gratis.* Con `FakeProvider`, los 144 tests corren en segundos, sin key y sin gastar.
- *Sin dependencia de un proveedor.* Cambiar de proveedor o de modelo es cambiar una variable de entorno.
- *Las rarezas quedan contenidas.* Cada API tiene las suyas (por ejemplo, los modelos actuales de Anthropic rechazan un pedido que fuerza el uso de una herramienta). Esas diferencias quedan dentro del adaptador y no ensucian al agente.

**Costo.** Tres adaptadores para mantener. Hoy solo el de Anthropic fue medido contra el servicio real (mirá la sección 9).

**Dónde.** `src/llm/base.py` (la interfaz), `src/llm/factory.py` (elige según `LLM_PROVIDER`).

### 6.10 El conocimiento del dominio vive en un "skill" que se carga por partes

**Qué.** Las reglas de negocio escritas como texto están en `src/skills/payroll_casas_particulares/`: un `SKILL.md` corto con principios, que va siempre en el prompt, y seis procedimientos detallados que el agente pide con la herramienta `use_skill` solo cuando los necesita.

**Por qué.** Todo lo que está en el prompt se paga en cada llamada y compite por la atención del modelo. Mandar los seis procedimientos cada vez sería caro y ruidoso; con esta "divulgación progresiva", una pregunta sobre antigüedad no carga el procedimiento de ARCA.

**Dónde.** `src/skills/loader.py` y la carpeta `procedures/`.

### 6.11 Persistencia en archivos, en tres niveles

**Qué.** No hay base de datos. Todo lo persistente vive en la carpeta `.data/`:

| Qué | Cuándo se guarda | Por qué así |
|---|---|---|
| Caché de normativa (`research_cache.json`) | Automáticamente. Vence a las 24 h | Son datos públicos; evita repetir la operación más cara |
| Rastros (`traces/*.jsonl`) | Automáticamente. Se borran a los 30 días | No contienen valores |
| Sesión (`checkpoint.json`) | **Solo si la persona aprieta "Guardar sesión"** | Contiene el caso y el chat: es decisión de la persona |

**Por qué archivos.** Es una app para una persona en su propia máquina. Una base de datos sumaría instalación, migraciones y backups sin resolver ningún problema actual. Las escrituras son atómicas (los datos van a un archivo temporal que después se renombra), así que una interrupción no deja un archivo a medio escribir.

**Costo.** No sirve para varias personas a la vez, ni para más de una instancia de servidor. Es lo primero que hay que cambiar si la app se publica (mirá [COSTS.md](COSTS.md)).

**Dónde.** `src/memory/store.py`.

### 6.12 Streamlit y una sola página

**Qué.** La interfaz es una app Streamlit: un solo archivo Python que dibuja la página y se vuelve a ejecutar de arriba abajo en cada interacción. El estado vive en `st.session_state`.

**Por qué.** Te da formularios, chat y tablas en Python, sin tener que escribir un front end aparte. Para un proyecto cuyo valor está en el agente y no en la interfaz, es el camino más corto.

**Lo que tenés que saber para no perderte en `app.py`.** Como el archivo se vuelve a ejecutar en cada clic, las funciones no "recuerdan" nada por sí solas: todo lo que tiene que sobrevivir está en `st.session_state`. `sync_widgets_from_agent` existe porque el chat puede cambiar datos del caso y los formularios tienen que reflejarlo en la ejecución siguiente.

**Costo.** Cada sesión abierta mantiene una conexión viva con el servidor, y no hay login ni noción de usuarios. Va bien para uso local; publicarla requiere agregar autenticación.

### 6.13 La conversación tiene un tope y se puede deshacer

**Qué.** Se envían al proveedor como máximo los últimos 40 mensajes. Un turno puede hacer como máximo 6 rondas de llamadas a herramientas. Si un turno falla a mitad de camino, el historial vuelve a como estaba.

**Por qué.**

- *Topes de mensajes y de rondas*: sin ellos, el costo y la demora crecen sin límite a lo largo de una sesión, y un modelo confundido podría entrar en un bucle.
- *Deshacer*: los proveedores rechazan de forma permanente un historial que contiene un pedido de herramienta sin su resultado. Antes de esta regla, un solo error dejaba el chat inutilizable hasta reiniciar.

**Dónde.** `src/agent.py` (`MAX_HISTORY_MESSAGES`, `MAX_TOOL_ROUNDS`, `handle`, `_window`).

### 6.14 Rastros y logs: dos cosas distintas

**Qué.**

- El **rastro** responde "¿qué hizo el agente?": cada llamada al modelo, cada herramienta, cada búsqueda y cada falla, con duración y tokens. Un archivo por sesión, visible en la barra lateral.
- El **log** responde "¿por qué falló?": mensajes de diagnóstico para quien mantiene el sistema, con el camino del error. Va a la terminal (o a `docker compose logs`).

**Por qué los dos.** El rastro es estructurado y sirve para medir (las métricas de evaluación y los números de [COSTS.md](COSTS.md) salen de ahí). El log es texto libre y sirve para investigar. Ninguno guarda montos ni el texto de la persona; los mensajes de error pasan por un filtro (`scrub`) antes de escribirse.

**Dónde.** `src/tracing.py`, `src/logging_setup.py`.

### 6.15 Dos tipos de test: del código y del comportamiento

**Qué.** Hay tests clásicos (`tests/`, con `pytest`) y evaluaciones del agente (`evals/`).

**Por qué.** Responden preguntas distintas:

| | Tests (`tests/`) | Evaluación offline | Evaluación live |
|---|---|---|---|
| Pregunta | ¿El código hace lo que debe? | ¿Las salvaguardas funcionan de punta a punta? | ¿El modelo real elige bien las herramientas? |
| Modelo | Falso (con guion) | Falso (con guion) | Real |
| Costo | Gratis | Gratis | Gasta crédito |
| Resultado | Siempre el mismo | Siempre el mismo | Varía entre corridas |

La evaluación live es la única que mide al modelo real. Un ejemplo de por qué importa: un cambio en las instrucciones bajó el resultado de 14/15 a 7/15 sin que fallara un solo test clásico, porque el modelo empezó a pedir datos opcionales antes de calcular.

**Dónde.** `evals/dataset.jsonl` (casos), `evals/run_evals.py` (ejecutor), `evals/resultados/` (últimos resultados).

### 6.16 Docker solo en tu propia máquina

**Qué.** `docker-compose.yml` publica el puerto solo en `127.0.0.1`. El contenedor corre con un usuario sin privilegios y la key se lee de `.env` al arrancar; no está incluida en la imagen.

**Por qué.** La app no tiene login y usa tu API key: cualquiera que pueda abrirla puede gastar tu crédito y ver la sesión guardada. Publicarla por accidente en la red local era el riesgo más barato de evitar.

---

## 7. Cómo hacer los cambios más comunes

### Agregar una herramienta al agente

1. En `src/agent.py`, agregá un `ToolSpec` a la lista `TOOLS`: nombre, descripción (el modelo decide cuándo usar la herramienta a partir de ese texto) y el esquema de sus argumentos.
2. En la clase `Agent`, escribí el método `tool_<name>(self, args)`. El despacho es automático por nombre. Devolvé un diccionario; si falta algo, usá `{"status": "missing_data", ...}` en vez de lanzar un error.
3. Si la herramienta cambia cómo debe comportarse el agente, agregá una línea a `SYSTEM_PROMPT` o a un procedimiento del skill.
4. Testeala en `tests/test_agent.py` con un `FakeProvider` que pida esa herramienta.
5. Agregá un caso a `evals/dataset.jsonl` y corré la evaluación offline.

Acordate de que cada herramienta agranda el prompt de todas las llamadas (mirá [COSTS.md](COSTS.md)).

### Cambiar o agregar una regla de cálculo

1. Si la regla depende de un valor oficial nuevo, agregalo al enum `Concept` en `src/schemas.py` y a las instrucciones de extracción en `src/research.py`.
2. Escribí la función de la línea en `src/calculator.py`, siguiendo el patrón de `seniority_line`: si falta el valor, devolvé la línea con estado `pendiente`, nunca con un monto de 0.
3. Sumala a `calculate_payroll` y cubrila en `tests/test_calculator.py`.

### Agregar un concepto al glosario

Agregá una entrada a `data/arca_concepts.yaml` con un nombre, alias y una explicación. **Sin montos**: los valores siempre salen de la búsqueda del mes.

### Agregar un proveedor de IA

1. Creá `src/llm/<name>_provider.py` con una clase que tenga `name`, `model` y los tres métodos de `LLMProvider` (`src/llm/base.py`).
2. Registralo en `src/llm/factory.py`.
3. Testeá la construcción de pedidos y el parseo de respuestas con objetos simulados, como en `tests/test_providers.py`.
4. Verificá contra el servicio real con `pytest -m integration` y con la evaluación live.

### Cambiar las instrucciones del agente

Editá `SYSTEM_PROMPT` en `src/agent.py` o los archivos del skill. Después **corré la evaluación live**: los tests clásicos no detectan que el modelo cambió su comportamiento.

---

## 8. Cómo se prueba

```powershell
# Offline tests: free, seconds. They also run in GitHub Actions on every push.
.\.venv\Scripts\python.exe -m pytest

# Evaluation of the agent with a scripted model: free.
.\.venv\Scripts\python.exe evals\run_evals.py --mode offline

# Evaluation with the real model: uses your key and spends credit.
.\.venv\Scripts\python.exe evals\run_evals.py --mode live
.\.venv\Scripts\python.exe evals\run_evals.py --mode live --only hitl_approve,consent_gate

# Two real-search tests against the configured provider: they spend credit.
.\.venv\Scripts\python.exe -m pytest -m integration -s
```

Regla práctica: `pytest` antes de cada cambio. Antes de aceptar un cambio en prompts, herramientas o adaptadores, una corrida live.

---

## 9. Qué falta resolver

Conviene saberlo antes de confiar demasiado:

- **Solo se midió Anthropic.** Los adaptadores de OpenAI y Gemini tienen tests con respuestas simuladas, pero nunca completaron una búsqueda real en este proyecto (la key de Gemini que se usó llegó a su cuota).
- **La evaluación live es una sola corrida** (14/15). Los resultados de un modelo real varían; un número confiable necesita varias corridas.
- **Los tokens de la búsqueda de normativa no se miden.** El rastro registra los tokens del chat, pero no los de la búsqueda web ni los de la extracción. Es la principal laguna al estimar costos.
- **Es para una sola persona.** Sin autenticación, una única sesión guardada, archivos locales. Publicarla requiere cambios (mirá [COSTS.md](COSTS.md)).
- **La redacción de datos personales se basa en patrones**, no es una garantía.
- **El visor de rastros** se probó con el arnés de test de Streamlit, no en un navegador real.

---

## 10. Glosario

| Término | Significado |
|---|---|
| **Agente** | Un programa en el que un modelo de IA decide, paso a paso, qué herramienta usar para cumplir un pedido |
| **Herramienta (tool)** | Una función de Python que el modelo puede pedir que se ejecute |
| **LLM** | Modelo de lenguaje grande: el "motor" de IA (acá, Claude de Anthropic por defecto) |
| **Token** | La unidad en la que el proveedor mide y factura el texto; una palabra en español equivale a más o menos 1,5 a 2 tokens |
| **Prompt** | Todo el texto que se envía al modelo en una llamada: instrucciones, herramientas, historial |
| **HITL** | *Human-in-the-loop*: una persona tiene que aprobar antes de que ocurra una acción sensible |
| **RAG** | Una técnica de buscar en tus propios documentos indexados para darle contexto al modelo. No se usa acá |
| **Skill** | Un paquete de instrucciones del dominio que el agente carga cuando las necesita |
| **Determinístico** | Que da la misma salida cada vez para las mismas entradas |
| **ARCA** | Agencia de Recaudación y Control Aduanero, el organismo recaudador de Argentina (antes AFIP) |
| **Casas particulares** | El régimen laboral argentino para el personal doméstico |
| **SAC** | Sueldo Anual Complementario: el aguinaldo legal, que se paga en dos mitades |
| **Con / sin retiro** | Con retiro: la trabajadora se va a su casa al terminar el día; sin retiro: vive en el lugar de trabajo |
| **Remunerativo / no remunerativo** | Si un monto cuenta o no para los aportes, el SAC y otros cálculos |
| **CUIL / CUIT** | Números argentinos de identificación laboral y tributaria |
| **Clave Fiscal** | La contraseña de los servicios en línea de ARCA |
