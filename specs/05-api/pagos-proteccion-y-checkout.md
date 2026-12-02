# PROC-02/04 — Checkout, cobertura pendiente y reinicio de formularios

## Reglas confirmadas (02/12/2026)

Dos métodos visibles: **Reportar pago** y **Pagar en línea**. El segundo abre un
diálogo accesible con resumen, canal, plantilla común, confirmación y resultado.
El método manual queda `EN_REVISION` (esperando aprobación de Junta); el método en línea
(`PASARELA_SIMULADA`) se confirma automáticamente (`APROBADO`) en la misma transacción
atómica, aplicando el pago sin requerir revisión manual. Los archivos históricos son inmutables.

Confirmar reserva limpia área, fecha y horas; no hay selección automática.
Confirmar un reporte limpia canal, operación, fecha, archivo y selección. La
unidad permanece seleccionada y el resultado se presenta separado del borrador.
Un error conserva el borrador. Un resultado incierto conserva la clave de
idempotencia y actualiza cobertura/historial antes de intentar otra operación.

## Cobertura y estados

- EN_REVISION bloquea nuevo reporte sobre lo cubierto, en todos los canales/métodos.
- OBSERVADO conserva bloqueo y se subsana el mismo comprobante.
- RECHAZADO libera cobertura; APROBADO la libera después de aplicar el dinero.
- PAGADO se determina por saldo/cobro aprobado, nunca por enviar el reporte.
- Cuotas: un solo comprobante activo por unidad, respetando la prelación existente.
- Incidencias/reservas: bloqueo individual por cargo/reserva, permitiendo otros.
- No se bloquea por igualdad de monto. Dos obligaciones distintas de igual tarifa
  pueden pagarse, y después de un parcial aprobado puede pagarse el saldo restante.
- Nuevos reportes de cuotas sin deuda pagable se rechazan; el reporte con excedente
  conserva el contrato contable si todavía existe una obligación pagable.

Reporte/subsanación/aprobación adquieren condominio y departamento antes de
evaluar cobertura. Se revalida en servidor, incluso con UI obsoleta. Repetición
equivalente se resuelve antes del bloqueo y devuelve el mismo comprobante.
Solicitudes simultáneas para una misma cobertura solo admiten una operación.
Auditor no escribe; residentes solo su unidad activamente vinculada.

## Contratos

- `GET /pagos/canales`: catálogo autorizado; por canal expone codigo, nombre,
  longitudes, patron y ayuda. El catálogo del backend es la fuente de validación.
- `GET /pagos/coberturas?departamento_id=UUID`: `{departamento_id,coberturas}`;
  cada cobertura tiene tipo CUOTAS/INCIDENCIAS/RESERVAS, obligacion_id,
  comprobante_id, estado EN_REVISION/OBSERVADO y conflicto booleano.
  Respuesta privada no-store; un fallo no significa ausencia de bloqueos.
- `POST /pagos/en-linea`: JSON con departamento_id, banco, fecha_operacion,
  monto decimal string, cargos_incidencia_ids/reserva_ids opcionales excluyentes.
  Header `Idempotency-Key` UUID obligatorio. No acepta operación ni archivo.
  Servidor genera operación numérica con el formato del canal y plantilla privada.
  202 nueva / 200 repetición equivalente. Reutilizar clave con otro payload da 409.
  Respuesta ComprobanteRecibido añade numero_operacion.
- `/pagos/reportar` conserva multipart; nuevos números se validan según catálogo
  conservando ceros iniciales. Los hashes existentes mantienen su normalización
  histórica; no se reescriben números ni hashes de comprobantes previos.
- La ruta técnica `/pagos/pasarela-simulada` se conserva para clientes anteriores
  y aplica las mismas guardas de cobertura. El portal nuevo usa `/pagos/en-linea`.
- 409 PAGO_PENDIENTE_REVISION incluye detalles con comprobante_id/estado propios;
  409 COBERTURA_EN_CONFLICTO impide aprobar históricos superpuestos hasta que Junta
  los resuelva; observar/rechazar sigue permitido. No se rechazan ni aprueban solos.
- 409 OPERACION_YA_REPORTADA impide reutilizar banco/número/fecha con otro monto.
- 409 OBLIGACION_YA_PAGADA para cuota sin deuda pagable.
- 422 para número, fecha, monto, mezcla o clave inválidos; 503 ante fallo operativo.

## Longitudes de operación

| Canal | Dígitos por defecto | Naturaleza |
|---|---:|---|
| YAPE | 8 | Requisito del usuario |
| PLIN | 8 | Requisito del usuario |
| BCP | 6 | Default de proyecto autorizado por el usuario |
| INTERBANK | 7 | Default de proyecto autorizado por el usuario |
| BBVA | 6 | Default de proyecto autorizado por el usuario |
| SCOTIABANK | 10 | Default de proyecto autorizado por el usuario |

No se presentan como estándares universales oficiales. Investigación: BCP
https://www.viabcp.com/canales/banca-por-internet y BBVA
https://www.bbva.pe/personas/servicios-digitales/banca-por-internet.html devolvieron
403. https://interbank.pe/canales-digitales/banca-por-internet y
https://www.scotiabank.com.pe/personas/Canales-digitales/canales/banca-por-internet
describen operaciones, sin establecer longitud universal. Los manuales PDF
enlazados contienen capturas, no una especificación normativa de longitudes.
El usuario autorizó expresamente valores por defecto después de esta consulta.

`PAGO_LONGITUDES_OPERACION` permite listas por banco (1–50 dígitos); YAPE/PLIN
permanecen en [8]. Solo ASCII 0–9, sin conversión a entero ni eliminación de ceros.
Frontend usa teclado numérico, patrón, longitud y ayuda recibidos por API.

## Migración 0039 y recuperación

`bloqueos_pago` registra cobertura por comprobante, unidad y cargo/reserva con
FKs, CHECK de tipo/destino y unicidad parcial mientras activo. Liberar no borra
el registro. `operaciones_pago` identifica banco/número normalizado/fecha/contexto
independientemente del monto. `solicitudes_pago_en_linea` registra UUID de intento,
actor, unidad, huella y comprobante para reintentos durables.
La migración adopta coberturas activas existentes y operaciones no ambiguas;
superposiciones conservan todos los comprobantes y se detectan también desde sus
estados/destinos originales. No toca saldos ni decide sobre reportes históricos.
Downgrade con solicitudes nuevas se protege para evitar perder idempotencia.

Reporte/revisión mantienen auditoría inmutable de siete campos y outbox atómicos.
Monto usa Decimal/NUMERIC(12,2); la cobertura no descuenta deuda ni modifica mora.
La UI refresca lecturas al regresar a la pestaña y cada 20 segundos mientras hay
coberturas activas y el documento está visible, sin borrar un borrador en edición.
