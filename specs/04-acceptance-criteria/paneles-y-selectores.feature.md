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
