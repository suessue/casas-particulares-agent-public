# Fuentes de referencia

Son puntos de partida y **no** reemplazan la búsqueda por período. La app vuelve a buscar en cada consulta y solo acepta URLs que la búsqueda haya devuelto realmente.

| # | Fuente | URL | Uso en la app |
|---|---|---|---|
| 1 | ARCA, Casas Particulares | https://www.arca.gob.ar/casasparticulares/ | Botón «Abrir portal oficial» |
| 2 | ARCA, Categorías y remuneraciones / Recibo asistido | https://www.arca.gob.ar/casasparticulares/categorias-y-remuneraciones/requisitos.asp | Glosario (remuneración, zona, SAC) |
| 3 | ARCA, Guía «¿Cómo genero el recibo de sueldo?» | https://serviciosweb.arca.gob.ar/genericos/guiasPasoPaso/VerGuia.aspx?id=255 | Pasos confirmados en `arca_guide.py` |
| 4 | RG ARCA 5912/2026 (art. 14) | https://biblioteca.arca.gob.ar/search/query/norma.aspx?p=t%3ARAG%7Cn%3A5912%7Co%3A9%7Ca%3A2026%7Cf%3A13%2F10%2F2026 | Campos del recibo: período, modalidad, remuneración, horas |
| 5 | CNTCP, Resolución 6/2026 | https://www.argentina.gob.ar/normativa/nacional/norma-429627/texto | Ejemplo de prueba: bono único de agosto 2026 |
| 6 | CNTCP, Resolución 7/2026 (rectificatoria) | https://www.argentina.gob.ar/normativa/nacional/430250/texto | Manejo de rectificaciones |
| 7 | ARCA, Antigüedad | https://www.arca.gob.ar/casasparticulares/categorias-y-remuneraciones/antiguedad.asp | Glosario |
| 8 | ARCA, Pago, plazos y horas extra | https://arca.gob.ar/casasparticulares/categorias-y-remuneraciones/lugar-y-plazo.asp | Glosario (horas extra) |
| 9 | ARCA, novedad Recibo Asistido (14/10/2026) | https://servicioscf.arca.gob.ar/publico/sitio/contenido/novedad/ver.aspx?id=5978 | Sugerencias de ARCA (antigüedad, zona, SAC) |
| 10 | OpenAI, Web search (Responses API) | https://developers.openai.com/api/docs/guides/tools-web-search | Adaptador OpenAI |

Las URLs y los campos marcados `ui_presence_verified: true` en `data/arca_concepts.yaml` se tomaron del PRD (09/11/2026). Volvé a verificarlos cuando cambie el portal. Si un enlace deja de funcionar, la app busca la fuente oficial equivalente; no da por vigente contenido viejo.
