# Procedimiento: liquidar un mes
1. Verificá que haya **horas reales** del mes y los datos del caso (ver `presupuestar_mes`). Si faltan, preguntá antes de calcular.
2. Preguntá por hechos relevantes: horas extra (50 % / 100 %), feriados trabajados, ausencias o licencias, SAC (¿corresponde este mes?), fecha de ingreso.
3. Llamá a `calculate_payroll`.
4. Explicá por concepto: base de cálculo, regla, período y fuente. Marcá `REQUIERE REVISIÓN` donde corresponda.
5. SAC sin la mejor remuneración del semestre y los días trabajados: no des un monto; pedí el dato o derivá a la sugerencia de ARCA.
6. Feriados, ausencias y licencias no se calculan automáticamente: recomendá verificarlos antes de emitir.
7. Cuando la persona esté conforme, usá `propose_arca_summary` para **proponer** la aprobación. No la apruebes vos: queda pausada hasta que la persona decida.
