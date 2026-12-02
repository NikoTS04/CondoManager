# Catálogo de eventos — Contrato del Sprint 2 / CON-72

Fondos 0020: `FondosMorasActualizadosEvent`, schema_version 1,
[`fondos-moras.v1.schema.json`](schemas/fondos-moras.v1.schema.json). Outbox propio
para COBRO (incluye compensación firmada), RESERVA, LIBERACION y CONFIRMACION
(importe cero, no vuelve a descontar). Relay de pagos conserva event_id al
reintentar. Notificaciones reconoce/deduplica el evento interno sin enviar datos
de tesorería a residentes ni ejecutar finanzas. Desplegar migración y consumidor
compatible antes de activar los nuevos productores.

Motor diario 0019: `MoraAplicadaEvent` / `MoraAjustadaEvent` con `schema_version: 2`,
[`mora-diaria.v2.schema.json`](schemas/mora-diaria.v2.schema.json), producidos en
`eventos_mora_outbox`. El ID del cargo es estable por cuota/fecha; compensaciones
tienen ID nuevo y referencian el devengo. Consumidor notificaciones compatible,
sin reinterpretar el esquema histórico `mora-aplicada.schema.json`. Desplegar
migración y consumidor antes de habilitar el worker/productor diario.

Prorrateo detallado: `CuotasEmitidasEvent` con `schema_version: 2` y método
`JERARQUICA`, validado por
[`cuotas-prorrateo-emitidas.v2.schema.json`](schemas/cuotas-prorrateo-emitidas.v2.schema.json).
El productor legacy conserva su payload y esquema originales. Notificaciones
acepta ambos y deduplica el mismo event_id; instalar consumidor compatible antes
de habilitar productor detallado. No se reescriben envelopes persistidos.

Extensión financiera objetivo (no implementada): [eventos y transacciones](../../05-api/prorrateo-mora-reportes.md#5-eventos-y-transacciones).
Devengo diario se identifica por cuota/fecha local. Fondos, ajustes y versiones
de reporte mantienen auditoría y outbox; payloads nuevos requieren versionado
coordinado, sin reescribir los mensajes ni esquemas históricos de este catálogo.

Base acordada el 20/10/2026. Los contratos HTTP y las reglas asociadas están en [sprint-2-contratos.md](../../05-api/sprint-2-contratos.md). Este catálogo define mensajes para implementar en las historias de origen; no acredita que todos sus productores y consumidores ya estén integrados.

## Productores, consumidores y esquemas

### Incidencias CON-53 — cola SQL transaccional

El alta de un ticket inserta `NOTIF_INCIDENCIA_REGISTRADA` en la cola SQL de
correo dentro de la transacción del reporte. `evento_id` y `operacion_id`
usan el ID de la incidencia. Cada cuenta activa de Junta del mismo condominio
recibe un aviso con el ID y un enlace privado al reporte.

### Avisos del Sprint 4 (CON-47 / CON-53 / CON-55) — contrato

Contrato de avisos de correo sobre la cola SQL existente (`notificaciones_logs`).
Son avisos persistidos en la misma transacción del hecho, como CON-53; no son
envelopes del Stream. Las claves se calculan con
`src.modules.notificaciones.avisos_contrato`. La unicidad lógica de la cola es
`(evento_id, operacion_id, usuario_destinatario_id, canal)` para destinatarios
internos y `(evento_id, operacion_id, destinatario_externo_id, canal)` para
contactos externos. Todos usan canal
EMAIL, nunca se encolan antes del commit del hecho, y un dato obligatorio ausente
produce `PlantillaIncompletaError` (no se crea el aviso ni se inventa el dato).

| Evento | Productor | Plantilla | `evento_id` | `operacion_id` | Destinatarios | Estado |
|---|---|---|---|---|---|---|
| `ReservaAfectadaPorBloqueoEvent` | CON-47 (reservas, al confirmar bloqueo y cancelaciones) | `NOTIF_RESERVA_AFECTADA_BLOQUEO` | ID del bloqueo | ID de la reserva | Titular de la reserva (`reservas.usuario_id`); uno por reserva | Contrato; productor pendiente |
| `IncidenciaRegistradaEvent` | CON-53 (incidencias) | `NOTIF_INCIDENCIA_REGISTRADA` | ID de la incidencia | ID de la incidencia | Cada cuenta activa de Junta del condominio | Implementado |
| `IncidenciaAsignadaEvent` | CON-55 (incidencias, al confirmar la asignación) | `NOTIF_INCIDENCIA_ASIGNADA_RESIDENTE` | ID de la asignación | derivado de (asignación, `RESIDENTE`) | Reportante de la incidencia | Implementado |
| `IncidenciaAsignadaEvent` | CON-55 | `NOTIF_INCIDENCIA_ASIGNADA_PROVEEDOR` | ID de la asignación | derivado de (asignación, `PROVEEDOR`) | Contacto de correo del proveedor externo | Implementado (migración `20261127_0027`) |

**Payloads lógicos** (cuerpo del hecho; el aviso solo usa lo listado, resuelto
desde registros autorizados y sin datos sensibles):

- `ReservaAfectadaPorBloqueoEvent`: `condominio_id`, `bloqueo_id`, `reserva_id`,
  `departamento_id`, `usuario_id` (titular), `area_nombre`, `fecha_reserva`,
  `hora_inicio`, `hora_fin`, `zona_horaria`, `motivo` (del bloqueo), `occurred_at`.
  Variables de plantilla: `nombre`, `dpto`, `area`, `fecha`, `horario`, `motivo`,
  `enlace` (pantalla de reservas del portal). Sin tarifa ni ajuste económico: esos
  datos pertenecen a la cancelación y no se prometen en este aviso.
- `IncidenciaRegistradaEvent`: `incidencia_id`, `condominio_id`; variables
  `incidencia_id`, `enlace` (ya vigente).
- `IncidenciaAsignadaEvent`: `condominio_id`, `incidencia_id`, `asignacion_id`,
  `proveedor_id`, `plazo`, `occurred_at`. Plantilla al residente: `nombre`, `dpto`,
  `codigo_ticket`, `estado`, `enlace`. Plantilla al proveedor: `proveedor`,
  `codigo_ticket`, `condominio`, `ubicacion`, `categoria`, `prioridad`,
  `descripcion`, `plazo`. El aviso al proveedor no incluye nombre, unidad ni
  contacto del residente. `codigo_ticket` es el ID de la incidencia mientras no
  exista otro código visible.

**Deduplicación**

- Repetir el mismo bloqueo, la misma cancelación o la misma confirmación de
  asignación reutiliza las mismas claves y no crea avisos nuevos; reentregar permite
  completar los que falten (regla 4 de Publicación y consumo).
- Reasignar crea otra asignación y, por tanto, otros avisos. Corregir un dato sin
  crear asignación no reenvía.
- La clave del proveedor incluye el rol, de modo que residente y proveedor de una
  misma asignación no se bloquean entre sí.

**Visibilidad para Junta.** El resultado se consulta desde `notificaciones_logs`
(estados vigentes `EN_COLA`, `ENVIADO`, `ENTREGADO`, `REINTENTANDO`,
`FALLIDO_PERMANENTE`, `OMITIDO`; `ENVIADO` no acredita entrega) y las alertas de
[delivery-policy](../../02-domains/03-notificaciones/delivery-policy.md). Un contacto
ausente no genera fila en la cola: la vista lo deriva y lo informa como
`CONTACTO_FALTANTE`. Contrato de lectura en
[api-contracts](../../05-api/api-contracts.md#avisos-de-bloqueos-e-incidencias-contrato-del-sprint-4).

**Restricciones de esquema resueltas en CON-55.** La migración
`20261127_0027` hace nullable `notificaciones_logs.usuario_destinatario_id`,
añade `destinatario_externo_id` con unicidad parcial por `NULL` y exige exactamente
uno de los dos destinatarios. El contacto externo se valida al confirmar la
asignación y se revalida al reenviar. `CONTACTO_FALTANTE` sigue derivándose en la
lectura: un proveedor sin correo no genera fila en la cola ni alerta persistida.

### Alertas de contrato CON-50 — registro SQL, sin envelope

`AvisoContratoGeneradoEvent` y `AvisoContratoOmitidoEvent` son hechos internos persistidos en
`avisos_contrato` y auditados como `ALERTA_VENCIMIENTO_CONTRATO` en la misma transacción de la
revisión diaria. No se publican en el Stream ni tienen consumidor externo todavía. Clave lógica:
(`contrato_id`, `vigencia`, `umbral_dias`). Contrato: [alertas de contratos](../../02-domains/06-egresos-proveedores/alertas-contratos.md).
Al generar un aviso se encola un correo `NOTIF_CONTRATO_POR_VENCER` por integrante activo de la
Junta, con finalidad `ADMINISTRATIVA` y sin departamento.

### Identidad CON-76/7 — cola SQL transaccional

`UsuarioInvitadoEvent` y `AccesoUsuarioCambiadoEvent` identifican avisos internos
persistidos directamente en `notificaciones_logs` en el commit de identidad. No
son nuevos envelopes del Stream ni requieren un segundo relay. Para invitación,
`evento_id = operacion_id = invitaciones_usuario.id`; para cambio de acceso,
ambos identifican `auditoria_logs.id`. La unicidad lógica existente evita duplicados.

Finalidades INVITACION y SEGURIDAD pueden carecer de departamento. Su productor
es `usuarios`; el worker valida su origen confirmado y aplica elegibilidad de
identidad, sin relajar la de OPERATIVA. El cuerpo público no contiene enlaces de
activación; material de entrega cifrado con clave externa y accesible solo al
transporte. Contrato completo: [invitación y relevo](../../02-domains/05-usuarios-rbac/invitacion-y-relevo.md).
CON-78 integra su proveedor con `procesar_uno(..., transport=proveedor)`; el
simulador predeterminado nunca marca identidad como enviada. Un proveedor real
debe conservar la política de aceptación incierta/reconciliación de CON-78.

### Eventos operativos existentes

| Evento | Productor | Consumidor y efecto | Esquema canónico | Estado del productor |
|---|---|---|---|---|
| `CuotasEmitidasEvent` | CON-11, cuotas | CON-32 genera avisos por cuota y destinatario desde el lote persistido. | [cuotas-emitidas.schema.json](schemas/cuotas-emitidas.schema.json) | Existente con outbox; conservar compatibilidad. |
| `PagoReportadoEvent` | Anderson, CON-22/70; Brandon integra CON-23 | CON-34 confirma recepción sin aplicar saldos; también por subsanación real de un observado. | [pago-reportado.v1.schema.json](schemas/pago-reportado.v1.schema.json) | Productor y consumidor canónicos integrados por CON-74. |
| `PagoConciliadoEvent` | Anderson, resultado aprobado de CON-70 | CON-34 comunica el resultado; los demás consumidores refrescan vistas sin aplicar otra vez el pago. | [pago-conciliado.v1.schema.json](schemas/pago-conciliado.v1.schema.json) | Productor y consumidor canónicos integrados por CON-74. |
| `PagoRevisadoEvent` | Anderson, revisión observada/rechazada de CON-70 | CON-34 comunica motivo e instrucciones. No modifica saldos. | [pago-revisado.v1.schema.json](schemas/pago-revisado.v1.schema.json) | Integrado; reemplaza los nombres históricos solo para nuevos hechos. |
| `ReservaConfirmadaEvent` | Brandon, CON-41 | CON-36 comunica área, fecha, horario, costo y moneda; normas opcionales si existe una fuente acordada. | [reserva-confirmada.v1.schema.json](schemas/reserva-confirmada.v1.schema.json) | Persistido y consumido en CON-73/74. |
| `ReservaCanceladaEvent` | Gerardo, CON-46 | CON-36 comunica cancelación y estado real del ajuste económico. | [reserva-cancelada.v1.schema.json](schemas/reserva-cancelada.v1.schema.json) | Persistido y consumido en CON-73/74. |

Alejandro implementa consumo, plantillas y reintentos. Nicolás implementa persistencia de notificaciones y eventos pendientes en CON-73 y coordina la integración. No hay evento de invitación requerido para cerrar CON-04: la habilitación es administrativa y manual.

### Adaptador integrado CON-73

`src.modules.notificaciones.worker` publica el outbox de reservas y consume el
Stream mediante el grupo `notificaciones-v1`. Adopta los productores reales de
cuotas y pagos conservando sus formatos históricos; reservas usa los esquemas
`.v1`. Verifica cada payload contra su outbox SQL confirmado antes de generar
avisos. Confirma Redis solo después del commit de consumo o de una incidencia.
`XAUTOCLAIM` recupera mensajes pendientes de consumidores caídos; duplicados se
resuelven con unicidad SQL, no con memoria del worker. El transporte actual es
SIMULADO y solo genera ENVIADO. No acredita un proveedor real ni ENTREGADO.

La recuperación también recorre outboxes SQL sin marcador de consumo: perder
el Stream o interrumpir Redis no pierde una operación confirmada. Una copia SQL
inválida conserva su incidencia y un marcador `notificaciones-descartado-v1`,
distinto del consumo exitoso, para no bloquear la cola indefinidamente.

## Envelope objetivo propio, versión 1

El contrato objetivo para mensajes nuevos utiliza [event-envelope.v1.schema.json](schemas/event-envelope.v1.schema.json). Es un formato propio de CondoManager; no se declara conformidad con CloudEvents.

```json
{
  "event_id": "04452ad0-e363-4a77-b55f-b336e50d5e9a",
  "event_type": "PagoReportadoEvent",
  "schema_version": 1,
  "producer": "service.pagos",
  "occurred_at": "2026-10-20T18:00:00Z",
  "correlation_id": "6ef0c55d-bf52-48ea-aa7c-2519587d8628",
  "causation_id": null,
  "data": {
    "condominio_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "departamento_id": "6c78c3b5-1efb-4d0b-a5f8-78fc17364083",
    "comprobante_id": "75e9efb4-b726-4bc0-a8d6-170fbbbcf614",
    "estado": "EN_REVISION",
    "monto": "150.00",
    "fecha_operacion": "2026-10-20"
  }
}
```

- `event_id` identifica una operación confirmada y se conserva al republicar. Otra operación sobre el mismo recurso tiene otro identificador.
- `schema_version` versiona el payload, independientemente de OpenAPI y de la Release.
- `occurred_at` representa el hecho confirmado en UTC, no la hora del último reintento. El evento no cambia al retransmitirse.
- `correlation_id` enlaza el recorrido; el productor lo genera si el origen no aporta uno válido. `causation_id` referencia otro evento cuando lo hay, o es nulo.
- `data.condominio_id` y los UUID de la operación delimitan el contexto. Destinatarios se resuelven desde registros autorizados; no incluir contraseñas, tokens, documento de identidad ni contenido del voucher.
- Importes como cadenas de dos decimales; las confirmaciones conservan la moneda del costo. Horas de nuevas reservas en `America/Lima`; cancelaciones históricas conservan la interpretación UTC previa cuando corresponda. Instantes de auditoría/eventos en UTC. CON-39 no incorpora un campo de normas: no exigir ni inventar ese contenido para publicar una confirmación.

## Publicación y consumo

1. Guardar operación, auditoría y evento pendiente en una transacción. Una reversión no deja eventos de éxito publicables. Nunca notificar antes del commit.
2. El relay publica el campo `event` con el JSON en Redis Stream `condomanager:domain-events`; marca publicado tras `XADD` exitoso. La entrega es al menos una vez.
3. Registrar procesamiento con unicidad `(consumidor, event_id)`. Los avisos usan además unicidad lógica `(evento_id, operacion_id, destinatario_id, canal)`: `operacion_id` es la cuota de un lote, el comprobante o la reserva.
4. Insertar avisos y registrar procesamiento conjuntamente. Reentregar un lote permite completar lo que falte sin duplicar avisos existentes.
5. Los reintentos de transporte actualizan el mismo aviso; no reaplican pagos ni ajustes. Consultar solvencia desde deuda persistida, sin activar un permiso global por un evento atrasado.
6. Conservar versiones desconocidas o payloads inválidos como incidencias identificables, sin tratarlos como éxito ni reintentarlos indefinidamente sin registro.

## Compatibilidad y esquemas históricos

`CuotasEmitidasEvent` ya está implementado y conserva exactamente su esquema y relay actuales: `event_id`, `event_type`, `producer`, `occurred_at` y `data`. No se le agregan los campos del nuevo envelope. El consumidor reconoce este formato histórico sin `schema_version` como versión 1 únicamente para este evento; puede usar su `event_id` para la trazabilidad interna sin alterar el mensaje persistido.

Los archivos sin sufijo `.v1` de [pago conciliado](schemas/pago-conciliado.schema.json), [reserva confirmada](schemas/reserva-confirmada.schema.json), [mora aplicada](schemas/mora-aplicada.schema.json) y [cuota emitida](schemas/cuota-emitida.schema.json) se conservan como contratos históricos. Nuevos hechos de pagos y reservas usan los esquemas `.v1`. El consumidor conserva compatibilidad con el envelope histórico CON-70 descrito abajo, sin reescribir el outbox.

Si hay un consumidor de mensajes planos, su adaptación se entrega junto con el productor: preservar `event_id`, resolver contexto desde registros autorizados y transformar campos explícitamente. `monto_conciliado` y `saldo_restante_departamento` históricos requieren comprobar su significado frente al resultado financiero real. No inventar UUID o importes ausentes.

`CuotaEmitidaEvent` histórico describe un agregado y no se usa para volver a notificar un lote de `CuotasEmitidasEvent`. `MoraAplicadaEvent` queda fuera de los nuevos productores de este sprint; conserva su versión histórica hasta una evolución explícita.


## Integración histórica de pagos de CON-70 (solo lectura compatible)

El productor real es `src.modules.pagos.persistencia.PagosPersistentesService`.
El relay `python -m src.modules.pagos.worker` publica en el mismo Stream que CON-11 y un envelope histórico propio, con `version: 1` y `event_id` estable. No cambia el relay de cuotas.

| Evento | Origen confirmado | Consumidor |
|---|---|---|
| PagoReportadoEvent | Comprobante nuevo EN_REVISION | CON-34 / notificaciones |
| PagoConciliadoEvent | Aprobación e imputaciones confirmadas | CON-34 / notificaciones |
| PagoObservadoEvent | Observación con motivo, sin imputaciones | CON-34 / notificaciones |
| PagoRechazadoEvent | Rechazo con motivo, sin imputaciones | CON-34 / notificaciones |

`data` incluye comprobante_id, departamento_id, condominio_id, estado, monto y
motivo; en revisiones añade revision_id y resultado financiero persistido.
Los importes son strings decimales. Los consumidores deduplican por event_id;
confirmar publicación en SQL después de Redis permite reentrega, no pérdida.
El envelope versionado se valida contra `schemas/pago-sprint-2.schema.json`.
`PagoConciliadoEvent` informa un resultado ya confirmado: ningún consumidor debe volver a imputar pagos, modificar saldos ni conceder reservas por el booleano histórico. La solvencia se consulta desde deuda persistida por unidad.

PagoConciliadoEvent también conserva los campos planos del contrato histórico
(`monto_conciliado`, `saldo_restante_departamento`, `desbloqueo_reservas_habilitado`
y UUID de comprobante/unidad), tanto en la raíz como en `data`, sin modificar el
esquema histórico ni exigir una migración inmediata a los consumidores.

### Transición implementada al contrato CON-72

El productor emite `schema_version: 1`, `correlation_id` igual al UUID del comprobante
y `causation_id: null` para operaciones HTTP. Observación/rechazo producen
`PagoRevisadoEvent`; recepción/subsanación producen distintos PagoReportadoEvent.
No hay doble publicación ni campos planos en nuevos mensajes. El lector identifica
el envelope por schema_version frente a version y mantiene los mensajes CON-70
persistidos, sus importes y deduplicación por event_id. Las pruebas validan cada
nuevo payload contra su esquema .v1 y reentregan históricos sin modificarlos.
Consumidores externos deben adoptar el formato canónico antes del despliegue.

## Alertas de fallos definitivos (CON-84)

La generación de una alerta de fallo definitivo (correo o job) no publica un evento de dominio
nuevo: es un registro persistente en `notificaciones_alertas`, idempotente por
`(origen_tipo, origen_id, ciclo, tipo)`, que consultan CON-66/68. Los eventos existentes no
cambian de payload. La referencia de correlación (CON-82) es opcional y no forma parte de
ningún evento todavía.
