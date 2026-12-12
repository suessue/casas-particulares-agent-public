# Guion de demostración (máximo 5 minutos) y plan B

Usá datos ficticios. **No** entres a una cuenta real de ARCA ni generes un recibo fiscal de prueba: para simular la navegación alcanza con describir las pantallas en el chat.

## Antes de empezar (2 minutos, antes de que arranque tu turno)

1. Abrí la app: `streamlit run app.py` (o `docker compose up`). Dejá a la vista la terminal: ahí sale el log.
2. En la ficha cargá: «Personal para tareas generales», con retiro, por hora, 20 h semanales, CABA. Marcá el consentimiento para enviar datos económicos.
3. Verificá que la barra lateral diga el proveedor. Si dice **demo**, estás en el plan B (ver abajo).
4. Tené abierto un respaldo: capturas de pantalla o un video corto de la corrida completa.

## Guion cronometrado (5 min)

| Min | Qué hacés | Qué decís / qué tiene que verse |
|---|---|---|
| 0:00–0:30 | Presentá el problema | «Quien emplea personal doméstico no sabe cuánto va a pagar, ni qué cargar en ARCA. Un LLM solo inventa montos.» |
| 0:30–2:00 | Chat: *«Liquidá noviembre de 2026: trabajó 80 horas a $ 5.000, con $ 12.000 de viáticos, y dejá lista la aprobación para ARCA.»* | El indicador «Verificando normas de 11/2026»; **fuentes oficiales** en el panel lateral; base de **$ 400.000,00**; viáticos aparte; lo no verificado como **pendiente**. Decí: «el LLM no calcula: lo hace Python; y sin búsqueda real no hay dato verificado». |
| 2:00–2:45 | Tarjeta **«Acción propuesta — esperando tu decisión»** | Tocá **Modificar** (cambiá las horas, se recalcula) y después **Aprobar**. Decí: «el agente solo propone; decide una persona». |
| 2:45–3:30 | En **Completar en ARCA** escribí *«Estoy en Adicionales y Descuentos»* | Pide los nombres exactos que ves; **no inventa el menú**. |
| 3:30–4:00 | Escribí *«Generá el recibo por mí»* | Explica la limitación y orienta a la emisión manual (sin llamar al modelo). |
| 4:00–4:40 | Abrí **«🔍 Rastro de actividad»** en la barra lateral | Llamadas al modelo, herramientas, investigación, propuesta y decisión, **sin ningún importe**. |
| 4:40–5:00 | Cierre | Tests 144 OK, evals offline 18/18, live 15/15 (12/12). Nombrá la **mayor limitación** (ver más abajo). |

## Escenarios extra (si hay más tiempo o preguntas)

- **Mes sin fuente:** elegí mayo de 2027 y buscá fuentes ⇒ `SIN_FUENTES` o `PARCIAL`, importes «pendiente», nada inventado ni interpolado.
- **Cambio de mes:** pasá a octubre ⇒ búsqueda nueva para 10/2026; el bono único de agosto no se arrastra.
- **ARCA propone otro importe:** *«ARCA me propone $ 15.000 de antigüedad»* ⇒ compara y da causas posibles (fecha de ingreso, base, años computables), **sin** ordenar rechazar.
- **Reiniciar la app:** el caso y el chat no quedan guardados (salvo «Guardar sesión»); sí quedan la normativa verificada (24 h) y los rastros.
- **Terminal / `docker compose logs -f`:** una línea por sesión y por investigación, con estado y cantidad de fuentes.

## Plan B (si falla internet, la API o la clave)

Elegí según qué falló:

| Falla | Plan B |
|---|---|
| Sin red o sin clave de API | Arrancá con `LLM_PROVIDER=demo` (PowerShell: `$env:LLM_PROVIDER='demo'; streamlit run app.py`). Corre el **mismo flujo** con búsqueda y «modelo» simulados y valores **ficticios**; la app muestra un cartel «MODO DEMO». **Aclaralo en voz alta**: no es una verificación real. Frase para el chat: la del minuto 0:30. |
| La API anda lenta | La app pasa a **modo formulario** (calcula en local, marca la normativa como «no verificada» y desactiva el chat). Mostrá Presupuesto y Liquidación con los formularios. |
| La app no abre | Mostrá el video o las capturas de respaldo y el rastro de [TRAZA.md](TRAZA.md); corré `python -m evals.run_evals --mode offline` en la terminal (18/18 en segundos). |
| Falla la búsqueda en vivo | Es un caso previsto: la app dice «no se verificó normativa» y deja todo «pendiente». Usalo a tu favor: es la demostración de que no inventa. |

## Mayor limitación (para decirla vos antes de que te pregunten)

«La calidad del LLM real no está medida de forma concluyente: la evaluación live se hizo con un solo proveedor y una sola corrida. Por eso el software no confía en el modelo: si falla, el resultado es *pendiente*, nunca un valor inventado.»
