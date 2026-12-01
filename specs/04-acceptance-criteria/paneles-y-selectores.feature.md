# Paneles y selección de personas

- **Dado** un usuario que no figura en la primera página, **cuando** Junta busca un relevo,
  **entonces** puede elegir por nombre y unidad entre los candidatos del condominio activo,
  sin escribir un UUID ni confundir dos departamentos de igual número en distintas torres.
- **Dada** una cuenta existente de otro condominio, **cuando** SuperAdmin asigna acceso,
  **entonces** puede encontrarla por nombre o correo y seleccionarla sin conocer su UUID;
  sus unidades ajenas no se muestran. Junta no puede consultar ese directorio global.
- **Dadas** más de cinco personas o comprobantes, **cuando** se consulta el listado,
  **entonces** el panel muestra aproximadamente cinco filas y permite llegar al último registro
  de la página con rueda, teclado o gesto táctil; filtros y paginación quedan fuera del scroll.
  Las demás listas de registros administrativas, de auditoría y de residentes también se delimitan.
- **Dado** un cambio de condominio, **cuando** se abre el presupuesto, **entonces** se ve el
  nombre actual, sin UUID ni nombre del anterior. Los conceptos se editan horizontalmente
   en escritorio y se adaptan a la pantalla móvil sin alargar la página con cada registro.
- **Dado** un presupuesto detallado con gastos exclusivos de Torre piloto y Torre B,
  **cuando** Junta elige una torre, **entonces** editor, fondo, reporte y exportación
  usan esa torre; los gastos exclusivos de la otra no se muestran, y los comunes
  o explícitos que la incluyen se identifican como compartidos.
- **Dados** cambios pendientes en una torre, **cuando** Junta cambia a otra y guarda,
  **entonces** se conservan los ítems de ambas; cambiar la selección no recarga ni
  reemplaza el borrador. Guardar y aprobar afectan al presupuesto completo.
- **Dada** una torre seleccionada, **cuando** Junta agrega un ítem, **entonces** nace
  como `DIRECTO_EDIFICIO` dirigido a esa torre. Sin torre seleccionada se conserva
  la asignación común por pisos. Los importes permanecen como cadenas decimales.
- **Dada** una torre sin departamentos activos, **cuando** se selecciona,
  **entonces** se advierte que debe completar su padrón antes de repartir gastos;
  la validación no se elude ni se inventan participantes.
- **Dado** un cambio de condominio, **cuando** se consultan sus torres,
  **entonces** se limpia la selección anterior y se ignoran respuestas tardías
  del contexto previo. Un fallo de consulta no se presenta como padrón vacío.

## Cuotas reales y emisión única

- **Dado** un periodo emitido con una cuota de `139.65`, **cuando** Junta abre
  Distribución y emisión, **entonces** ve `139.65` desde PostgreSQL, no `138.45`
  recalculado; se diferencian importe exigible, pagado y pendiente, y no se ofrece
  el botón de emitir. La misma lectura está disponible para Auditor.
- **Dado** un departamento desactivado después de emitir, **cuando** se consulta
  ese periodo, **entonces** su cuota persistida sigue visible.
- **Dado** un periodo aún no emitido, **cuando** la consulta termina correctamente,
  **entonces** se ofrece emitir solo con presupuesto aprobado y rol autorizado;
  la proyección detallada procede del snapshot aprobado. Una estimación legacy
  normaliza pesos activos y se identifica como informativa.
- **Dada** una consulta pendiente o fallida, **cuando** Junta abre el panel,
  **entonces** no se simula un periodo sin emitir ni se habilita la emisión.
- **Dada** una emisión confirmada, **cuando** responde la API, **entonces** se
  recargan las cuotas y el paso se marca completado; desaparece la acción de emitir.
- **Dada** una emisión concurrente por otra sesión o worker, **cuando** el POST
  responde `409 LOTE_YA_EMITIDO`, **entonces** se consulta el estado vigente y se
  muestra que el periodo ya fue emitido, sin repetir el POST automáticamente.
- **Dado** un cambio de condominio o periodo durante una consulta, **cuando** llega
  la respuesta antigua, **entonces** no reemplaza los importes ni habilita acciones
  del contexto nuevo. Tras un fallo de red al emitir se consulta antes de reintentar.
