# Procedimiento: presupuestar un mes
1. Confirmá el **mes y año de la prestación** (no el de pago).
2. Reuní lo mínimo: categoría, con/sin retiro, modalidad (por hora / mensual), horas **semanales** pactadas,
   jurisdicción, valor hora o salario mensual, horas previstas y viáticos. Preguntá solo lo que falte, de a un dato.
3. Llamá a `estimate_monthly_cost` (ejecuta o reutiliza la búsqueda normativa del período).
4. Presentá: remuneración estimada, otros desembolsos (viáticos aparte), cargas patronales conocidas y costo total.
5. Si hay partidas pendientes, decí que es **costo parcial** y cuáles faltan. Nunca las cuentes como $ 0.
6. Si el valor pactado quedó por debajo del mínimo verificado, avisalo.
Ejemplo de cierre: «La base orientativa es la que muestra la tabla; faltan verificar X e Y. ¿Querés cambiar horas o tarifa y recalcular?»
