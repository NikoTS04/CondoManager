# Pasarela simulada y pago de reservas — PROC-02 / PROC-04

## Métodos y canales

`POST /pagos/reportar` conserva multipart y archivo obligatorio. Añade
`reserva_ids` opcional (campos repetidos UUID, máximo 100, únicos). No admite
operaciones con prefijo SIM-. `cargos_incidencia_ids` y `reserva_ids` son
mutuamente excluyentes; ambos vacíos conservan la prelación de cuotas.

`POST /pagos/pasarela-simulada` recibe JSON, sin archivo ni origen del cliente:

```json
{
  "departamento_id": "00000000-0000-0000-0000-000000000402",
  "banco": "YAPE",
  "numero_operacion": "SIM-4057fa75-43fa-481e-9c82-b773b72d3604",
  "fecha_operacion": "2026-12-02",
  "monto": "25.00",
  "reserva_ids": ["4057fa75-43fa-481e-9c82-b773b72d3605"]
}
```

El cliente conserva la operación SIM-UUID y payload en reintentos de red. El
servidor valida fecha no futura en Lima y genera una plantilla PNG común con
canal, operación, fecha, monto y estado PAGO CONFIRMADO. Usa almacenamiento privado y
descarga autenticada existentes. Canales normalizados: YAPE, PLIN, BCP,
INTERBANK, BBVA, SCOTIABANK. No realiza solicitudes a bancos ni billeteras.

`POST /pagos/reportar` (manual) devuelve `ComprobanteRecibido` con 202 nuevo `EN_REVISION`
o 200 reintento equivalente, y requiere aprobación manual de Junta/SuperAdmin.
`POST /pagos/pasarela-simulada` y `POST /pagos/en-linea` (origen `PASARELA_SIMULADA`)
ejecutan la conciliación automática atómica en la misma transacción: devuelven 202 nuevo
`APROBADO` o 200 reintento equivalente (`PAGO_YA_REGISTRADO`), aplicando inmediatamente
la imputación de cuotas/incidencias/reservas, auditoría inmutable y eventos outbox sin
requerir revisión manual de Junta. Hash y campos históricos se conservan; cambiar unidad,
origen o destinos sobre una operación reportada devuelve 409.

## Reservas pagables y cobros

`GET /pagos/reservas-pendientes?departamento_id=<UUID>` devuelve lista con
`reserva_id`, `concepto`, `fecha_reserva`, `hora_inicio`, `hora_fin`, `moneda`
y `pendiente` (string con dos decimales). Incluye CONFIRMADA/COMPLETADA con
tarifa positiva y sin cobro, en moneda del condominio. Se consulta la unidad
activamente vinculada y el contexto; no es una lista de reservas de terceros.
Errores de lectura no se interpretan como deuda cero. Cache-Control private,
no-store; Vary Authorization.

La suma exacta de las reservas seleccionadas debe coincidir con `monto`.
Al aprobar se revalidan bajo locks estados, unidad, moneda y ausencia de cobro;
se crea `cobros_reserva` por tarifa íntegra, sin crédito o mora. Cualquier error
revierte la transacción completa. La cancelación posterior conserva su ajuste
PENDIENTE e idempotente, y no ejecuta reembolsos bancarios.

`Comprobante` añade `origen` (REPORTE_MANUAL/PASARELA_SIMULADA) y `reserva_ids`.
`GET /reservas` añade `estado_pago`: PAGADO si existe cobro aprobado conciliado,
PENDIENTE para tarifa positiva pagable, NO_APLICA para gratuita/cancelada sin cobro.
Históricos: origen REPORTE_MANUAL, destinos []. Estos campos aparecen en el
historial residente y en conciliación Junta. La solvencia y el estado de cuenta
de cuotas/incidencias mantienen sus fórmulas; reservas se muestran separadas.

## Errores

- 401/403: sesión, rol o unidad no autorizados.
- 409 `RESERVA_NO_PAGABLE`: cancelada, ya cobrada, gratuita o moneda incompatible.
- 409 `VOUCHER_DESTINOS_DISTINTOS`: reintento cambia origen o destinos.
- 422 `MONTO_RESERVAS_INVALIDO`: monto distinto de la suma histórica.
- 422: campos inválidos, mezcla de destinos, UUID duplicados o fecha futura.
- 503: SQL/almacenamiento no disponible; no confirma el pago.

## Persistencia y auditoría

Revisión 0038 sobre 0037: `comprobantes_pago.origen` TEXT con CHECK y default
REPORTE_MANUAL; `reserva_ids` JSONB array default []; CHECK de grupos excluyentes.
Se sustituye UNIQUE de `cobros_reserva.comprobante_id` por índice, manteniendo
PK reserva_id. El productor garantiza suma(cobros.monto)=comprobante.monto.
Downgrade se rechaza si existen nuevos cobros/destinos o simulaciones.
Auditoría de reporte/revisión incluye origen y destinos; cada cobro registra
PAGO_RESERVA_APROBADO con los siete campos. Los eventos v1 conservan su contrato.
