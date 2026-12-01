# Portal residente — pagos por selección y alcance de incidencias

## Entrega

Rama: `feat/PROC-01-selector-presupuesto-torre`.

- Resumen de cuotas y cargos de incidencias desde PostgreSQL. Importe automático
  por selección completa o algunas obligaciones, sin campo monetario editable.
- Un comprobante por grupo; cuotas conservan prelación contable y cargos de
  incidencias conservan destinos dirigidos. Pagos en revisión no cancelan deuda.
- `monto_pagable` distingue componentes imputables hoy del saldo SQL, evitando
  incluir extraordinarias no vencidas en una selección que genere crédito.
- Categorías fijas servidas por API. Ubicación generada por backend desde torre,
  piso y unidad; alcance alternativo Todo el condominio.
- Avisos paginados de abiertos relevantes; solo metadatos, sin acceso al detalle
  privado ajeno. Los reportes generales muestran etiqueta en residente/Junta.
- Posible duplicado validado bajo lock contextual, con confirmación explícita.
  Reintentos idempotentes se recuperan antes de comprobar nuevas coincidencias.
- Las respuestas tardías y selecciones anteriores no pasan a otra unidad. La
  confirmación de un comprobante mantiene bloqueado el formulario durante envío.

## Contratos

- `GET /pagos/cuotas-pendientes?departamento_id=UUID`.
- `GET /incidencias/categorias`.
- `GET /incidencias/alertas?departamento_id=UUID&offset=0&limit=50`.
- POST incidencias recibe alcance/confirmar_duplicado; ubicación es solo salida.
- Detalle normativo: `specs/05-api/portal-residente-pagos-incidencias.md`.

## Migración y datos

`20261206_0036_alcance_incidencias.py`, posterior a `20261205_0035`: columna
alcance con default EDIFICIO, check e índice parcial para abiertos. Históricos
conservan su ubicación. Upgrade, downgrade y upgrade completos comprobados en
PostgreSQL 16 temporal, más una prueba de adopción con un reporte existente.

Aplicada a Supabase después de respaldo custom de `public`, listado pg_restore
validado y SHA256. Evidencia privada en
`/tmp/opencode/condomanager-residente-i_dqplsj/` (`public.dump`, `before.json`,
`after.json`, `SHA256SUMS`), fuera del repositorio. Conteos y huellas antes/después
coinciden para cuotas_mantenimiento, comprobantes_pago, imputaciones_pago,
presupuestos_mensuales, lotes_cuotas e incidencias (excluyendo el campo nuevo).
No se registraron pagos/incidencias de prueba en la base compartida.

## Verificaciones

- Suite amplia: **572 passed** (unitarias, integración del portal y ciclo completo
  de incidencias/repartos, BDD del portal).
- Corrida final de portal/BDD: **5 passed**, incluida la nueva prueba de migración
  con historial y rechazo de alcance inválido. Total de casos distintos: 573.
- Frontend: **59 passed**, `npx tsc --noEmit`, `npm run lint`, build Next.js.
- Ruff de Python modificado, `git diff --check` y verificador SDD aprobados.
- Spectral: cero errores; advertencias generales preexistentes.
- Chromium `residente_pagos_incidencias.py`, 1440px y 390px: consulta fallida y
  reintento, pago completo/parcial, importes exactos, payload de ambos destinos,
  cambio de unidad y respuesta tardía, ubicación no editable, alcance general,
  confirmación local y conflicto tardío del servidor conservando descripción.
- Regresiones Chromium: `con77_aislamiento.py`, `presupuesto_torres.py`,
  `cuotas_emitidas.py`, `con14_estado_cuenta.py` aprobadas.
- Smoke ASGI de solo lectura a Supabase con actor inyectado: cuotas pendientes
  HTTP 200, cuatro importes idénticos a SQL y total pagable 610.58; catálogo y
  avisos HTTP 200. La autorización real se verifica con sesiones SQL en integración.
- Docker reconstruido y servicios saludables. Portal HTTP 200 y `/api/v1/ready`
  devuelve base de datos OK con revisión `20261206_0036`.

## Uso

Portal `http://localhost:3000/residente` → Pagos: elegir destino, Pago completo o
Pago en partes, marcar obligaciones, completar datos bancarios y adjuntar voucher.

Incidencias → revisar avisos → Reportar incidencia: categoría, alcance, descripción
y urgencia. La ubicación ya está informada; un posible duplicado permite revisar
el aviso y confirmar si corresponde un nuevo reporte.
