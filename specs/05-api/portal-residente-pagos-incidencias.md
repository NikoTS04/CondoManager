# Portal residente: selección de pagos y alcance de incidencias

Contrato normativo complementario a PROC-02/PROC-07.

## Pagos

- `GET /pagos/cuotas-pendientes?departamento_id=UUID` autoriza la unidad con vínculo
  activo o administración contextual. Devuelve departamento_id, condominio_id,
  moneda, total_pendiente, total_pagable y cuotas. Cada cuota incluye cuota_id,
  periodo, concepto, fecha_emision, fecha_vencimiento, estado, monto_total_exigible,
  monto_pagado, monto_pendiente y monto_pagable. Importes como cadenas decimales.
- Solo lista cuotas con componentes pagables hoy en Lima, según plan_imputacion.
  No incluye emisiones futuras, no devenga mora ni aplica crédito. El pendiente
  es el saldo SQL; pagable excluye componentes aún no imputables (extraordinarias
  no vencidas). Los totales suman sus respectivos campos sin redondeos adicionales.
- La UI presenta ambos grupos: cuotas e incidencias. Pago completo selecciona
  todas las obligaciones pagables del grupo; pago en partes permite marcar algunas
  obligaciones completas. Suma monto_pagable con BigInt, sin entrada manual.
- Un comprobante por grupo y moneda. Para cuotas la selección solo calcula importe:
  POST /pagos/reportar conserva monto y la aprobación sigue la prelación vigente,
  sin prometer cancelar periodos marcados. Incidencias conserva destinos explícitos.
- Un fallo de lectura no equivale a deuda cero; bloquea el grupo afectado. Cambio
  de unidad descarta selecciones, confirmaciones y respuestas tardías. Pagos en
  revisión no reducen la deuda.

## Incidencias

- GET /incidencias/categorias devuelve items con lista fija: Iluminación,
  Ascensores, Plomería y filtraciones, Electricidad, Limpieza, Seguridad y portones,
  Áreas comunes, Otros. Nuevos reportes validan catálogo; históricos y clasificación
  de Junta conservan texto.
- POST /incidencias recibe departamento_id, categoria, descripcion libre, urgencia,
  alcance (EDIFICIO predeterminado o CONDOMINIO), confirmar_duplicado (false) y foto
  opcional. Ya no recibe ubicación: servidor deriva `Torre B · Piso 4 · Dpto 401`
  de la unidad autorizada o `Todo el condominio`. Respuestas incluyen alcance.
- Columna alcance TEXT NOT NULL DEFAULT EDIFICIO, check EDIFICIO/CONDOMINIO.
  Históricos mantienen ubicación y adoptan EDIFICIO. Índice contextual de abiertos.
- GET /incidencias/alertas?departamento_id=UUID&offset=0&limit=50 devuelve items y
  hay_mas de reportes abiertos relevantes: misma torre y generales. Solo residente
  con vínculo activo. Metadatos: id, categoria, categoria_confirmada, ubicacion,
  alcance, estado, creado_en; sin descripción, reportante, costos ni evidencias.
  No concede acceso al detalle privado ajeno. Lecturas private,no-store.
- Abiertos: REGISTRADO, ASIGNADO, EN_PROCESO, RESUELTO. Coincide categoría reportada
  o confirmada: reporte EDIFICIO busca en su torre y generales; CONDOMINIO solo
  generales. CERRADO y RECHAZADO no disparan advertencia.
- Bajo lock de condominio, después de recuperar clave idempotente, se verifica
  coincidencia. Sin confirmación: 409 INCIDENCIA_DUPLICADA con detalles.items
  mínimos. Confirmar permite crear y se audita alcance/ubicación/confirmación.
  confirmar_duplicado no altera la identidad idempotente del contenido.
- Se muestran avisos generales en la sección de incidencias y etiquetas de alcance
  en bandejas/detalle. Descripción permanece libre. Alcance no publica contenido
  privado ni modifica automáticamente el reparto de costos.
