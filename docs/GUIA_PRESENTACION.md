# Guía para la presentación (clínica / defensa)

Para: Suellen (única integrante). Duración de la demo: **5 minutos como máximo**, más preguntas.

## 1. Qué tenés que llevar listo

| Artefacto | Dónde está |
|---|---|
| Repositorio accesible | GitHub `suessue/casas-particulares-agent` (dale acceso a docentes; hoy es privado) |
| `tfi.yaml` | [tfi.yaml](../tfi.yaml) |
| Diagrama de arquitectura | [arquitectura.md](arquitectura.md) |
| Happy path ejecutable | Demo de [demo.md](demo.md) (con clave, o `LLM_PROVIDER=demo`) |
| Traza completa | [TRAZA.md](TRAZA.md) |
| Dataset y reporte | [evals/README.md](../evals/README.md) |
| Lista de bloqueos | [ENTREGA.md](ENTREGA.md) §8 |
| README | [README.md](../README.md) |
| Decisión de trayecto | [ENTREGA.md](ENTREGA.md) §9 |
| Peer review (auto-revisión con rúbrica) | [PEER_REVIEW.md](PEER_REVIEW.md) |

## 2. Checklist previo (el día anterior y 30 minutos antes)

- [ ] `python -m pytest` en verde y `python -m evals.run_evals --mode offline` en 18/18.
- [ ] Probá clonar el repo en una carpeta nueva y arrancar con `LLM_PROVIDER=demo` (así sabés que otra persona puede hacerlo).
- [ ] Clave de API cargada en `.env` y una consulta de prueba hecha (verificá saldo y red).
- [ ] Capturas o video de respaldo de la corrida completa.
- [ ] Terminal visible con el log; navegador con la app abierta; ficha del caso cargada y consentimiento marcado.
- [ ] Cerrá otras pestañas y notificaciones. **No muestres el archivo `.env`** ni tu clave en pantalla.
- [ ] Rotá las claves si compartiste la carpeta alguna vez.
- [ ] Repasá la mayor limitación y las preguntas de la sección 4.

## 3. Estructura de la presentación (5 min + preguntas)

1. **Problema y usuario** (30 s): sueldo de casas particulares; el LLM solo inventa montos; las normas cambian por mes.
2. **Demo del flujo principal** (3 min 30 s): según el guion de [demo.md](demo.md): normativa verificada del mes → cálculo → HITL → guía en ARCA → rastro.
3. **Arquitectura y decisiones** (30 s, con el diagrama): agente único, sin RAG, 8 tools, skill, HITL, cálculo fuera del LLM.
4. **Calidad y limitación** (30 s): tests 143 OK, CI, evals offline 18/18 y live 14/15 (una corrida), peer review con P0/P1/P2; mayor limitación.

Con un solo integrante, ensayá la demo en voz alta con cronómetro, al menos dos veces.

## 4. Preguntas probables en la defensa

| Pregunta | Respuesta corta |
|---|---|
| ¿Cuál es la mayor limitación? | La calidad del LLM real no está medida de forma concluyente (un proveedor, una corrida). El software no confía en el modelo: si falla, queda «pendiente». |
| ¿Por qué un solo agente? | Problema secuencial, estado único, lo crítico es determinístico. Más agentes = más puntos de falla sin mejorar la corrección. |
| ¿Por qué no RAG? | La normativa cambia por mes; un índice local quedaría desactualizado. Se busca en la fuente oficial vigente. |
| ¿Cómo evitás que el LLM invente montos? | No calcula (lo hace Python con `Decimal`); exige URL oficial devuelta por la búsqueda, vigencia que cubra el mes y que el importe figure en el informe; avisa de todo importe sin respaldo. |
| ¿Dónde está el HITL? | `propose_arca_summary` crea una acción pausada; aprobar, modificar o rechazar es una acción de la interfaz. Si cambia un dato, la aprobación queda sin efecto. |
| ¿Qué pasa si falla la búsqueda o la API? | Error explícito, importes «pendiente» y modo formulario; no se simula una llamada exitosa. |
| ¿Cómo sé que anda? | 143 tests offline, CI en GitHub Actions, 18 evals offline, 15 live, traza end-to-end. |
| ¿Qué guardás de la persona? | Nada por defecto. Caché normativo (público) y trazas sin valores; el caso solo si aprieta «Guardar sesión». |
| ¿Podría correrlo otra persona? | Sí: README, `.env.example`, `requirements.txt`, Docker y modo `demo` sin claves. |
| ¿Cómo hiciste la peer review si trabajaste sola? | Auto-revisión estructurada con la rúbrica del curso, más una auditoría asistida por un LLM como capa extra (sin tomarla como veredicto). Hallazgos P0/P1/P2 con responsable y fecha; reconozco que tiene puntos ciegos y dejé lugar para una lectura externa. |
| ¿Qué falta? | Ver bloqueos: Gemini y OpenAI sin medir, imagen Docker sin verificar, repetir evals live. |

## 5. Si algo sale mal

Seguí el **plan B** de [demo.md](demo.md). Regla de oro: decí qué falló y qué estás mostrando en su lugar; nunca presentes la salida del modo `demo` como una verificación real.

## 6. Evaluable vs. público

- **Para docentes**: todo el repositorio, con los resultados completos de las evals.
- **Versión pública / portfolio**: usá el modo `demo` (datos ficticios, sin claves). Antes de hacer público el repo, rotá las claves locales, revisá `evals/resultados/` y el historial de git, y confirmá que no haya datos personales, endpoints internos ni logs sin anonimizar.
- Fecha y plataforma de entrega: no figuran en el material; estate atenta al anuncio oficial.
