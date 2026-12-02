# PROC-02 / PROC-04 — Pasarela simulada y pagos de reservas

Fecha: 02/12/2026. Rama: `feat/PROC-02-pasarela-simulada-y-pagos-reservas`.
Especificaciones, criterios BDD y contratos se actualizaron antes del código.

## Flujo entregado

- Pagos permite elegir reporte manual (voucher real) o pasarela simulada
  (plantilla privada generada en servidor, con datos del pago y marca SIMULADO).
- Yape, Plin, BCP, Interbank, BBVA y Scotiabank reutilizan los canales canónicos.
- Tres destinos: cuotas de mantenimiento, conceptos de incidencias y reservas.
  No se mezclan grupos/monedas en un comprobante. El importe es la suma exacta
  de la selección; reservas usan la tarifa histórica, no la tarifa actual del área.
- Ambas modalidades generan EN_REVISION; solo la aprobación Junta aplica dinero.
  SIM-UUID y payload se conservan al reintentar una simulación sin respuesta.
- Al aprobar reservas se crean cobros transaccionales, una vez por reserva,
  con auditoría de siete campos y outbox. No generan crédito ni pausan mora.
- El historial de reservas identifica PAGADO/PENDIENTE/NO_APLICA. Cancelar una
  pagada reutiliza la solicitud de ajuste PENDIENTE e idempotente; no ejecuta
  transferencias o reembolsos externos. No se añade deuda de reservas a solvencia.

## Persistencia

`20261208_0038` añade origen y destinos de reservas a comprobantes. Históricos
conservan REPORTE_MANUAL y []; no se recalculan saldos ni se reescriben hechos.
CobroReserva mantiene PK reserva_id y permite varios destinos por comprobante.
Antes de migrar el ambiente configurado se detuvieron API/portal/workers y se
guardó un dump privado de public con pg_dump 17, catálogo verificado, fuera del
repositorio: `/tmp/opencode/condomanager-pre-0038-20261202.dump`.
Ese dump no incluye Supabase Auth/Storage ni constituye respaldo de todo Supabase.

## Verificación ejecutada

- PostgreSQL de pruebas aislado (16), sin fixtures sobre la base compartida.
- `pytest -q`: **1161 passed**. Se corrigieron dos fechas fijas vencidas de pruebas
  de catálogo para seguir comprobando acceso/área inactiva con una fecha futura.
- BDD real: dos reservas → reporte/reintento → mismo archivo/comprobante →
  aprobación repetida → dos cobros → cancelación repetida → ajuste original.
- Integración: privacidad, auditor sin escritura, suma exacta, mezcla/duplicados,
  cancelación antes de aprobar, dos aprobaciones concurrentes, upload manual,
  rechazo/observación y exclusión del motor diario/estado de cuenta de cuotas.
- Ruff y formato de archivos Python modificados: aprobados. Ruff global mantiene
  deuda preexistente en archivos ajenos al incremento.
- Verificador SDD: aprobado. Spectral: cero errores, warnings previos de documentación.
- Alembic: upgrade a 0038 → downgrade a 0037 → upgrade a 0038, en base vacía
  aislada. Downgrade con simulaciones/destinos persistidos se protege explícitamente.
- Frontend: lint, TypeScript y build aprobados; **63 pruebas Node** aprobadas.
- Chromium a 1440 y 390 px contra build real: dos métodos, tres destinos,
  plantilla, reintento con la misma operación, upload manual y cambio de unidad.
  Las respuestas API se interceptan en estas pruebas de UI, sin crear pagos
  en la base compartida; la escritura SQL se valida en las suites aisladas.
- Docker: backend, frontend y tres workers reconstruidos; readiness 200 con
  revisión `20261208_0038`. Generación de PNG validada también dentro de la imagen.

## Referencias

- [Contrato API](../../specs/05-api/pasarela-simulada-y-reservas.md).
- [BDD](../../specs/04-acceptance-criteria/pasarela-simulada-y-reservas.feature.md).
- `src/tests/bdd/test_pasarela_simulada_bdd.py`.
- `src/tests/integration/test_pasarela_reservas_db.py`.
- `frontend/e2e/residente_pagos_incidencias.py`.
