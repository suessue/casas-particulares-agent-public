# Cuánto cuesta mantener el agente disponible en la nube

Este documento explica **a dónde se va la plata** si este proyecto deja de correr en tu propia computadora y se publica en internet. Está escrito para alguien que no trabaja con infraestructura y no sabe cómo se facturan los modelos de IA.

**La versión corta**

- Hay dos facturas separadas: la **infraestructura** (mantener un servidor prendido) y el **modelo de IA** (se paga por uso).
- Con pocos usuarios, casi todo el gasto es el servidor: unos pocos dólares fijos por mes.
- Con muchos usuarios, casi todo el gasto es el modelo: crece con cada mensaje y cada búsqueda.
- La operación más cara es la **búsqueda de normativa**. Hoy también es la única que no se mide.
- Antes de publicar, algunos costos son trabajo y no plata: la app no tiene login, y cualquiera que la abra gasta tu clave.

> **Sobre los números.** El consumo de tokens del chat está **medido** en este proyecto (evaluación del 2026-11-10, 15 casos, `claude-sonnet-5-5`). Los precios del modelo son precios de lista a esa fecha. Los precios de infraestructura, y todo lo marcado como *estimado*, son órdenes de magnitud para razonar, no presupuestos: revisá las páginas oficiales enlazadas al final antes de decidir. Todos los montos están en dólares estadounidenses.

**Contenido**

1. [El mapa: dónde aparece cada costo](#1-el-mapa-dónde-aparece-cada-costo)
2. [Cómo se factura un modelo de IA](#2-cómo-se-factura-un-modelo-de-ia)
3. [Cuánto cuesta cada cosa que hace el agente](#3-cuánto-cuesta-cada-cosa-que-hace-el-agente)
4. [La búsqueda de normativa: la más cara y la menos medida](#4-la-búsqueda-de-normativa-la-más-cara-y-la-menos-medida)
5. [Infraestructura: cómputo, almacenamiento y red](#5-infraestructura-cómputo-almacenamiento-y-red)
6. [La factura mensual en tres escenarios](#6-la-factura-mensual-en-tres-escenarios)
7. [Qué hay que construir antes de publicar](#7-qué-hay-que-construir-antes-de-publicar)
8. [Cómo gastar menos](#8-cómo-gastar-menos)
9. [Cómo evitar una sorpresa](#9-cómo-evitar-una-sorpresa)
10. [Una planilla para tu propia estimación](#10-una-planilla-para-tu-propia-estimación)

---

## 1. El mapa: dónde aparece cada costo

Cada caja de este diagrama es un lugar donde alguien te cobra. El color muestra el tipo de costo.

```mermaid
flowchart TB
    P(["Usuario<br/>en su navegador"])

    subgraph NUBE["Tu cuenta en un proveedor de nube"]
        direction TB
        DOM["① Dominio y certificado<br/>FIJO, chico"]
        AUTH["② Login<br/>FIJO, o gratis con pocos usuarios"]
        APP["③ Servidor que corre la app<br/>FIJO: se paga por hora encendido"]
        DISK["④ Disco: caché, rastros, sesión<br/>FIJO, centavos"]
        LOGS["⑤ Logs y monitoreo<br/>gratis al principio"]
    end

    subgraph IA["Tu cuenta en el proveedor de IA"]
        direction TB
        CHAT["⑥ Chat: tokens de entrada y salida<br/>VARIABLE: por mensaje"]
        SEARCH["⑦ Búsqueda de normativa<br/>VARIABLE: por búsqueda + tokens<br/>LA MÁS CARA"]
    end

    DEV["⑧ Desarrollo: tests y evaluaciones<br/>VARIABLE: solo cuando se corren"]

    P --> DOM --> AUTH --> APP
    APP --- DISK
    APP --- LOGS
    APP -->|cada mensaje| CHAT
    APP -->|cada mes y caso nuevo| SEARCH
    DEV -.-> CHAT
    DEV -.-> SEARCH

    classDef fijo fill:#dbeafe,stroke:#1d4ed8,color:#1f2933
    classDef variable fill:#ffedd5,stroke:#b45309,color:#1f2933
    classDef caro fill:#fecaca,stroke:#b91c1c,color:#1f2933
    class DOM,AUTH,APP,DISK,LOGS fijo
    class CHAT,DEV variable
    class SEARCH caro
```

| # | Punto de costo | Tipo | Qué lo hace crecer |
|---|---|---|---|
| ① | Dominio y certificado | Fijo | Nada: es anual |
| ② | Login | Fijo | Cantidad de usuarios, según el servicio |
| ③ | Servidor | Fijo | Horas encendido y tamaño (memoria, procesador) |
| ④ | Disco | Fijo | Casi nada: los archivos son chicos |
| ⑤ | Logs y monitoreo | Fijo | Volumen de logs, si supera el plan gratuito |
| ⑥ | Chat | **Variable** | Mensajes, largo de la conversación, tamaño del prompt |
| ⑦ | Búsqueda de normativa | **Variable** | Combinaciones distintas de mes y caso por día |
| ⑧ | Desarrollo | Variable | Cada evaluación con el modelo real |

**Fijo** significa que pagás aunque nadie use la app. **Variable** significa que pagás por uso: si nadie entra, es cero.

---

## 2. Cómo se factura un modelo de IA

### Tokens

Los proveedores no cobran por mensaje ni por minuto: cobran por **token**, que es un pedazo de palabra. Como referencia, mil tokens son unas 500 a 700 palabras en español.

Se facturan dos cosas, a precios distintos:

| Qué | Qué es | Precio de lista para `claude-sonnet-5-5` |
|---|---|---|
| **Tokens de entrada** | Todo lo que se le envía al modelo | $2 por millón |
| **Tokens de salida** | Todo lo que escribe el modelo, **incluido su razonamiento interno** | $10 por millón |
| Búsqueda web | Cada búsqueda que ejecuta el modelo | $10 por mil ($0.01 por búsqueda) |

La salida cuesta cinco veces más que la entrada, pero este proyecto envía mucho más de lo que recibe (unas 20 veces más), así que **el gasto principal es la entrada**.

### La trampa que nadie espera: el modelo no tiene memoria

Cada llamada al modelo es independiente. Para que "recuerde" la conversación, hay que **volver a enviar todo, cada vez**: las instrucciones, la descripción de las herramientas, el estado del caso y los mensajes anteriores.

![Lo que pagás en cada llamada al modelo](img/anatomia-llamada.svg)

En una llamada medida, de los 5,725 tokens de entrada, solo unos 150 eran la pregunta de la persona. El resto es la "parte fija" que viaja siempre.

### Una pregunta no es una llamada

Cuando el agente usa una herramienta, hay al menos **dos** llamadas: una donde el modelo pide la herramienta, y otra donde lee el resultado y responde. Y cada una vuelve a enviar todo lo anterior, que no para de crecer.

```mermaid
sequenceDiagram
    autonumber
    participant AG as Agente
    participant LLM as Modelo de IA

    Note over AG,LLM: Turno: "Liquidá noviembre y proponé la aprobación"
    AG->>LLM: Llamada 1 · parte fija + pregunta ≈ 5,700 tokens
    LLM-->>AG: "Quiero leer el procedimiento" (use_skill)
    AG->>LLM: Llamada 2 · todo lo anterior + procedimiento ≈ 6,900
    LLM-->>AG: "Quiero calcular" (calculate_payroll)
    AG->>LLM: Llamada 3 · todo lo anterior + resultado del cálculo ≈ 8,300
    LLM-->>AG: "Quiero proponer la aprobación"
    AG->>LLM: Llamada 4 · todo lo anterior + propuesta ≈ 9,400
    LLM-->>AG: Respuesta final para la persona
    Note over AG,LLM: Total medido: 30,339 tokens de entrada y 1,140 de salida<br/>por UN mensaje de la persona
```

El tamaño de cada llamada es aproximado; el total es el medido para ese caso. Lo que importa es la forma: el costo de un turno crece con la **cantidad de pasos**, y cada paso cuesta más que el anterior.

---

## 3. Cuánto cuesta cada cosa que hace el agente

Consumo medido del **chat** (sin contar la búsqueda de normativa, que se trata aparte en la sección 4), a precio de lista:

| Qué pide la persona | Llamadas al modelo | Tokens de entrada | Tokens de salida | Costo del chat |
|---|---:|---:|---:|---:|
| Le pide a la app que inicie sesión en ARCA (se rechaza sin llamar al modelo) | 0 | 0 | 0 | **$0** |
| Escribe montos sin dar consentimiento (se frena de antemano) | 0 | 0 | 0 | **$0** |
| Pregunta qué es el adicional por antigüedad | 2 | 11,929 | 425 | **$0.03** |
| Pregunta por un paso en ARCA | 2 | 12,509 | 360 | **$0.03** |
| Presupuesto del mes | 2 | 14,297 | 961 | **$0.04** |
| Liquidación del mes | 3 | 23,723 | 1,052 | **$0.06** |
| Liquidación + propuesta de aprobación | 4 | 30,339 | 1,140 | **$0.07** |
| Liquidación + comparación con lo que sugiere ARCA | 4 | 33,006 | 1,594 | **$0.08** |

Cómo leer una fila, usando la de liquidación: 23,723 × $2 ÷ 1,000,000 = $0.047 de entrada, más 1,052 × $10 ÷ 1,000,000 = $0.011 de salida. Total: $0.058.

Tres observaciones:

- **Las salvaguardas son gratis.** Rechazar un pedido de automatización, o frenar un mensaje enviado sin consentimiento, se resuelve en Python sin llamar al modelo.
- **Los formularios no cuestan nada en tokens de chat.** Calcular con el botón "Calcular" no pasa por el modelo; solo dispara la búsqueda de normativa si el resultado no está en la caché.
- **Ningún turno cuesta lo mismo dos veces.** Estas cifras son de conversaciones recién empezadas. En una sesión larga, cada turno arrastra el historial (hasta 40 mensajes) y cuesta más.

### El techo de un turno

El código fija dos límites: como máximo 6 rondas de llamadas a herramientas por turno, y 16,000 tokens de salida por llamada. En el peor caso teórico (seis llamadas que agotan la salida, con un historial completo), un solo turno costaría del orden de **$1.30**. Eso no es lo normal, pero es el número a tener presente cuando se piensa en abuso.

---

## 4. La búsqueda de normativa: la más cara y la menos medida

### Qué pasa en una búsqueda

```mermaid
flowchart LR
    Q["Caso nuevo:<br/>mes + categoría + con/sin retiro +<br/>modalidad de pago + jurisdicción"] --> C{"¿Está en la caché<br/>de las últimas 24 h?"}
    C -- "sí" --> G["Gratis<br/>e instantáneo"]
    C -- "no" --> S["Llamada 1: búsqueda web<br/>hasta 8 búsquedas<br/>≈ 90 segundos"]
    S --> E["Llamada 2: extraer los datos<br/>del informe a un formato fijo"]
    E --> V["Validación por software<br/>gratis"]
    V --> K["Se guarda 24 h<br/>para todas las sesiones"]

    classDef gratis fill:#dcfce7,stroke:#15803d,color:#1f2933
    classDef caro fill:#fecaca,stroke:#b91c1c,color:#1f2933
    class G,V,K gratis
    class S,E caro
```

Una búsqueda que no está en la caché paga tres cosas:

1. **Las búsquedas en sí**: hasta 8 por pedido, a $0.01 cada una. Como máximo $0.08.
2. **Los tokens de los resultados**: cada página que devuelve la búsqueda entra como tokens de entrada. Esto suele ser, por lejos, la parte más grande.
3. **La extracción**: una segunda llamada que recibe todo el informe y devuelve los datos en forma ordenada.

### Qué no se sabe

El rastro del proyecto registra los tokens del chat, pero **no los de estas dos llamadas**. No hay un número medido.

*Estimación*, sin respaldo de una medición: entre 20,000 y 100,000 tokens de entrada según cuántas páginas lea, lo que da entre **$0.10 y $0.35 por búsqueda** en total. Podría ser más. Antes de publicar, este es el primer número que hay que medir (cómo hacerlo está en la sección 9).

### Por qué la caché cambia las cuentas

El resultado se guarda 24 horas y se comparte entre todas las sesiones. La clave de la caché es la combinación de **mes, categoría, con o sin retiro, modalidad de pago y jurisdicción**.

La consecuencia: el costo de la búsqueda **no crece con la cantidad de personas, sino con la cantidad de combinaciones distintas por día**. Cien personas en la Ciudad de Buenos Aires que liquidan noviembre para "tareas generales, sin retiro, por hora" pagan una sola búsqueda entre todas. Cien personas con cien combinaciones distintas pagan cien.

---

## 5. Infraestructura: cómputo, almacenamiento y red

### Cómputo: el servidor

**Qué es.** Una computadora alquilada donde corre el contenedor de la app.

**Por qué esta app necesita un servidor siempre encendido.** Muchas aplicaciones web pueden "apagarse" cuando nadie las usa y pagar solo por pedido. Esta no puede, por cómo funciona Streamlit:

- Mantiene una **conexión abierta** con cada navegador mientras la pestaña esté abierta.
- Mantiene el **estado de cada sesión en la memoria del servidor**. Si el servidor se apaga o se reinicia, la conversación se pierde.
- Una búsqueda tarda unos 90 segundos; las plataformas que cortan los pedidos largos pueden interrumpirla.

**Qué tamaño.** Para unas pocas personas alcanza con la máquina más chica que se ofrece: 1 procesador virtual y 1 GB de memoria. El trabajo pesado lo hace el proveedor de IA; el servidor se pasa casi todo el tiempo esperando respuestas.

| Opción | Qué es | Costo mensual *estimado* | A quién le sirve |
|---|---|---|---|
| Tu propia computadora | Lo que existe hoy (`docker compose up`) | $0 | Uso personal |
| Máquina virtual chica | Un servidor alquilado donde instalás Docker | $5 a $10 | Unas pocas personas; tenés que administrarlo |
| Contenedor administrado, siempre encendido | La nube corre el contenedor por vos | $10 a $30 | Unas pocas personas; menos mantenimiento |
| Varias instancias detrás de un balanceador de carga | Más de un servidor repartiéndose la carga | $40 o más | Cientos de personas; **requiere cambios en el código** (sección 7) |

### Almacenamiento: el disco

La app guarda todo en la carpeta `.data/`. En la nube eso tiene que ser un **disco persistente**; si no, se borra en cada reinicio.

| Qué guarda | Tamaño | Límite que el código ya aplica |
|---|---|---|
| Caché de normativa | Decenas de KB por combinación | Vence a las 24 h |
| Rastros de actividad | Unos pocos KB por sesión | 30 días y 200 archivos como máximo |
| Sesión guardada | Unos pocos KB | Un solo archivo |
| Logs del contenedor | Hasta 30 MB | Rotación: 3 archivos de 10 MB |
| Imagen del contenedor (en un registro) | Cientos de MB | — |

Todo entra cómodamente en 1 GB. A los precios típicos de disco en la nube, eso son **centavos por mes**. El almacenamiento no es un costo relevante en este proyecto, y los límites del código garantizan que no crezca solo.

### Red

El tráfico es texto: mensajes de chat y páginas chicas. Los proveedores de nube cobran por gigabyte de datos salientes y suelen incluir una cuota gratuita que este uso no alcanza. **Costo esperado: cero.**

### Todo lo demás

| Qué | Para qué | Costo *estimado* |
|---|---|---|
| Dominio | Una dirección propia en lugar de la del proveedor | $10 a $15 por año |
| Certificado HTTPS | Cifrado; obligatorio para una app que maneja datos laborales | Gratis con los servicios habituales |
| Gestor de secretos | Mantener la clave de la API fuera del código | Gratis, o centavos |
| Integración continua | Correr los tests en cada cambio (ya configurada en GitHub Actions) | Gratis para repositorios públicos |

---

## 6. La factura mensual en tres escenarios

### Supuesto: qué hace una persona en un mes

Para sumar, hay que suponer un patrón de uso. Este es un mes típico *estimado* para una persona que hace una liquidación:

| Actividad | Veces | Costo unitario del chat | Subtotal |
|---|---:|---:|---:|
| Presupuesto | 1 | $0.04 | $0.04 |
| Liquidación con propuesta de aprobación | 1 | $0.07 | $0.07 |
| Consultas y pasos de ARCA | 6 | $0.03 | $0.18 |
| Comparar una sugerencia de ARCA | 1 | $0.08 | $0.08 |
| **Chat** | | | **$0.37** |
| Búsquedas de normativa fuera de la caché (*estimado*) | 1 a 2 | $0.10 a $0.35 | $0.10 a $0.70 |
| **Total por persona por mes** | | | **$0.50 a $1.10** |

Los escenarios usan el punto medio: **$0.75 por persona por mes**.

### Los tres escenarios

![Cómo se reparte la factura mensual según la cantidad de usuarios](img/factura-por-escala.svg)

| | Solo vos, en tu máquina | 1 persona, en la nube | 50 personas | 500 personas |
|---|---:|---:|---:|---:|
| Servidor | $0 | $7 | $7 | $35 |
| Disco, dominio, extras | $0 | $1 | $1 | $5 |
| Modelo de IA | $1 | $1 | $40 | $375 |
| **Total mensual estimado** | **$1** | **$9** | **$48** | **$415** |
| Costo por persona | $1 | $9 | $0.96 | $0.83 |

```mermaid
pie showData title Escenario de 50 personas — $48 por mes (estimado)
    "Chat (tokens)" : 18.5
    "Búsqueda de normativa" : 21.75
    "Servidor" : 7
    "Disco, dominio y extras" : 1
```

**Lo que esto muestra.**

- Publicar la app para una sola persona cuesta nueve veces más que usarla en tu propia máquina, y casi todo eso es el servidor. Para uso personal, la nube no vale la pena.
- Desde unas pocas decenas de personas en adelante, el modelo de IA es más del 80% de la factura.
- Entonces, a escala, **optimizar el servidor casi no mueve la aguja**; optimizar tokens y búsquedas sí.

El escenario de 500 personas supone que se hicieron los cambios de la próxima sección. Con el código tal como está hoy, no se puede llegar ahí.

---

## 7. Qué hay que construir antes de publicar

Estos no son costos que aparezcan en una factura sino costos en **trabajo**, y definen si publicar es viable. El proyecto fue diseñado para una persona en su propia computadora.

```mermaid
flowchart TB
    subgraph HOY["Hoy: una persona, en su máquina"]
        direction TB
        H1["Sin login"]
        H2["Una sola clave de API para todo"]
        H3["Una sola sesión guardada, visible para cualquiera"]
        H4["Archivos en un disco local"]
        H5["Sin límite de uso por persona"]
    end
    subgraph NUBE["Publicado: varias personas"]
        direction TB
        N1["Login delante de la app"]
        N2["Tope de gasto en el proveedor de IA"]
        N3["Una sesión guardada por persona"]
        N4["Almacenamiento compartido<br/>si hay más de un servidor"]
        N5["Límite de mensajes y búsquedas por persona"]
    end
    H1 --> N1
    H2 --> N2
    H3 --> N3
    H4 --> N4
    H5 --> N5
```

| Qué falta | Por qué importa para el costo | Esfuerzo |
|---|---|---|
| **Login** | Sin él, cualquiera que encuentre la dirección usa tu clave. Es el mayor riesgo de costo | Bajo si se coloca un servicio de acceso delante de la app, sin tocar el código |
| **Tope de gasto** | Un límite mensual fijado en la consola del proveedor de IA frena el gasto aunque todo lo demás falle | Minutos; no hace falta código |
| **Límite por persona** | Una persona (o un programa) puede mandar mensajes sin parar; cada turno puede costar hasta ≈ $1.30 | Medio |
| **Sesión guardada por persona** | Hoy es un solo archivo: en la nube, una persona vería y pisaría la sesión de otra. Es un problema de privacidad antes que de costo | Medio |
| **Almacenamiento compartido** | Con más de un servidor, cada uno tendría su propia caché: se repetirían búsquedas caras | Medio; solo hace falta al pasar de un servidor |
| **Medir la búsqueda** | Sin ese número, cada estimación de este documento tiene un margen amplio | Bajo |

---

## 8. Cómo gastar menos

Ordenado por cuánto ahorra cada cosa en relación con el trabajo que lleva. Ninguna de estas mejoras está implementada todavía.

### 1. Caché de prompt (gran ahorro, poco trabajo)

La "parte fija" de cada llamada (instrucciones, skill y herramientas) es siempre idéntica. Los proveedores permiten marcarla para que, al reenviarla, se facture a una fracción del precio: en `claude-sonnet-5-5`, $0.10 por millón en lugar de $2.

En la evaluación medida hubo 36 llamadas, y aproximadamente tres cuartas partes de todos los tokens de entrada eran esa parte fija. Con caché, el costo de entrada del chat bajaría a menos de la mitad. Detalles a tener en cuenta: la primera escritura en la caché cuesta un poco más que la entrada normal, y la caché vence tras unos minutos sin uso.

### 2. Aprovechar más la caché de normativa (gran ahorro con muchos usuarios)

- Hoy vence a las 24 horas. La escala de un mes que ya cerró no cambia: para meses pasados, la caché podría durar semanas.
- Hoy la clave incluye la jurisdicción, aunque la mayoría de los datos son nacionales. Separar los datos nacionales de los provinciales reduciría mucho la cantidad de combinaciones.

### 3. Achicar la parte fija (ahorro medio)

Más de la mitad de la parte fija es la descripción de las ocho herramientas. Descripciones más cortas, o no enviar las herramientas de ARCA cuando la persona está en la vista de presupuesto, reducen cada llamada.

### 4. Un modelo más chico para cosas simples (ahorro medio, con riesgo)

Explicar un concepto no necesita el mismo modelo que decidir una liquidación. Los proveedores ofrecen modelos más baratos. El riesgo es que eligen peor las herramientas: **cualquier cambio de modelo hay que validarlo con la evaluación en vivo** antes de aceptarlo. Para eso existe.

### 5. Limitar el razonamiento en turnos simples (ahorro chico)

El razonamiento interno del modelo se factura como salida. En las preguntas de glosario aporta poco.

### Lo que no hay que tocar

Bajar el máximo de búsquedas por pedido, o saltear la extracción, ahorraría plata pero debilitaría lo único que promete el producto: que los montos verificados provienen de una fuente oficial para ese mes.

---

## 9. Cómo evitar una sorpresa

```mermaid
flowchart LR
    A["1. Tope de gasto mensual<br/>en la consola del proveedor de IA"] --> B["2. Alertas al 50%<br/>y al 80%"]
    B --> C["3. Mirar el consumo real<br/>durante la primera semana"]
    C --> D["4. Rehacer la planilla<br/>con tus propios números"]
```

1. **Fijá un tope de gasto antes de publicar.** Las consolas de los proveedores de IA permiten configurar un límite mensual. Es la única protección que funciona aunque el código tenga un bug.
2. **Activá alertas de consumo**, tanto en el proveedor de IA como en el de nube.
3. **Usá lo que el proyecto ya mide.** La sección "Rastro de actividad" de la barra lateral muestra llamadas, tokens y errores por sesión, y los archivos de `.data/traces/` te permiten sumar el consumo de todas las sesiones.
4. **Medí la búsqueda.** Las respuestas del proveedor informan cuántos tokens y cuántas búsquedas se usaron; hoy el adaptador descarta esa información en las llamadas de búsqueda y extracción. Registrarla en el rastro cierra la principal laguna de este documento.
5. **Contá el desarrollo.** Cada evaluación en vivo cuesta plata: la última usó 269,500 tokens de entrada y 13,449 de salida solo en el chat ($0.67), más unas diez búsquedas de normativa sin medir. Corrida cinco veces por semana, es una línea más en la factura.

---

## 10. Una planilla para tu propia estimación

Reemplazá los valores por los tuyos. Los de la columna "Ejemplo" son los supuestos de este documento.

| Variable | Qué es | Ejemplo |
|---|---|---:|
| `P` | Personas activas por mes | 50 |
| `T` | Costo de chat por persona por mes | $0.37 |
| `B` | Búsquedas de normativa fuera de la caché por mes, en total | 75 |
| `Cb` | Costo de una búsqueda fuera de la caché (*estimado*, dentro del rango de la sección 4) | $0.29 |
| `S` | Servidor por mes | $7 |
| `F` | Otros costos fijos: disco, dominio, extras | $1 |

```
Monthly bill  =  (P × T)  +  (B × Cb)  +  S  +  F
Example       =  (50 × 0.37) + (75 × 0.29) + 7 + 1
              =  18.50 + 21.75 + 7 + 1
              ≈  $48
```

Dos valores dominan, y son los que hay que medir primero: **`Cb`**, porque no está medido, y **`B`**, porque depende de cuántas combinaciones distintas de mes y caso aparezcan y de hasta dónde llegue la caché.

---

## Dónde verificar los precios

Los precios cambian. Antes de tomar una decisión, confirmalos en la fuente:

- Modelos de Anthropic: https://www.anthropic.com/pricing
- Máquinas virtuales chicas: https://aws.amazon.com/lightsail/pricing/
- Contenedores administrados: https://cloud.google.com/run/pricing y https://azure.microsoft.com/pricing/details/container-apps/

Fuente de los datos medidos: [evals/resultados/ultimo-live.md](../evals/resultados/ultimo-live.md) y el archivo JSON de la misma corrida. Arquitectura y decisiones: [ONBOARDING.md](ONBOARDING.md).
