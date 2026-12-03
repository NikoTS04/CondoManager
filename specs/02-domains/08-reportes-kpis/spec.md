# Dominio 08: Reportería Financiera, KPIs y Balances Mensuales

## 1. Ficha del Dominio
- **Identificador:** DOM-08 / PROC-08
- **Responsable:** **Junta Directiva / Tesorería**
- **Estado:** REP-01 a REP-05: consulta financiera, cierres y publicación
- **Versión:** 3.0
- **Módulos de Código:** `src/modules/reportes/`

---

## 2. Alcance

REP-03 y REP-04 implementan el **cierre mensual operativo** y el **balance PDF**
generado desde el snapshot cerrado. REP-01 (KPIs), REP-02 (morosidad detallada)
y REP-05 (publicación/descarga para propietarios) mantienen su alcance separado.

La ampliación de prorrateo (0018–0020) sigue siendo un reporte presupuestal
distinto del balance contable: [llenado, aprobación y exportación de prorrateo](../01-cuotas/prorrateo-y-mora-diaria.md#7-reporte-mensual-llenado-consulta-pdf-y-docx).
PDF y DOCX de prorrateo se generan desde la misma versión y no se mezclan con
`cierres_mensuales`.

---

## 3. Cierre mensual (REP-03)

### 3.1 Periodo y corte

- `periodo` usa `YYYY-MM` en `America/Lima`.
- Solo se cierra un mes ya terminado. El mes en curso o uno futuro responde
  `422 PERIODO_NO_CERRADO`.
- El corte comprende desde el primer día del mes hasta su último día calendario.
- El cierre es **manual**, ejecutado por Tesorería/Junta. El cierre automático por
  cron no forma parte de esta entrega.

### 3.2 Autorización

| Rol | Ejecutar/recalcular | Consultar/descargar |
|---|---|---|
| `ADMIN_JUNTA` | Sí, en su condominio | Sí |
| `SUPERADMIN` | Sí, en el condominio seleccionado | Sí |
| `AUDITOR` | No | Sí, solo lectura |
| `RESIDENTE` | No | No; queda para REP-05 |

Toda mutación deriva actor y condominio del JWT, valida pertenencia y registra
auditoría en la misma transacción.

### 3.3 Fuentes y reglas de cálculo

| Concepto | Regla |
|---|---|
| Ingresos | `comprobantes_pago.estado = APROBADO` con `fecha_operacion` dentro del periodo. Se usa la fecha bancaria validada. |
| Egresos | `movimientos_caja.tipo IN ('PAGO_EGRESO','REVERSO_PAGO')` con `fecha_operacion` dentro del periodo. Los reversos compensan el egreso. |
| Saldo de caja | Suma del ledger `movimientos_caja` con `fecha_operacion <= corte`, por cuenta y moneda del condominio. |
| Cuentas por cobrar | Cuotas emitidas hasta el corte con `monto_pendiente > 0`; antigüedad por fecha de vencimiento. |
| Recaudación emitida | Cuotas cuyo `periodo` es el periodo cerrado. |
| Recaudación cobrada | Total de ingresos conciliados del periodo. |
| Unidades al día/deudoras | Una unidad es deudora si tiene alguna cuota con saldo pendiente al corte. |

Las lecturas del cierre usan una transacción `REPEATABLE READ`, independiente de
la autenticación. Un cierre concurrente devuelve `409 CIERRE_CONCURRENTE` para
reintentar sin duplicar registros ni auditoría.
Las ejecuciones manuales se serializan sobre `cierres_mensuales` antes de tomar
el snapshot; las consultas y las operaciones de pagos no toman ese bloqueo.
Los egresos y la caja se consolidan solo en la moneda del condominio; una cuenta
con movimientos hasta el corte en otra moneda bloquea con `MONEDA_NO_COMPATIBLE`.
Los egresos netos pueden ser negativos cuando se revierten pagos de meses previos.
Para las cuotas se excluyen del exigible los devengos diarios posteriores al
corte (con sus ajustes), y se restituyen los abonos de fecha bancaria posterior
al corte, incluidos los del ledger diario. El crédito aplicado después del corte
se restituye por su fecha local de aplicación. Las amortizaciones y moras legacy
sin desglose temporal se conservan como base histórica, igual que en el estado
de cuenta; no se inventan fechas de movimientos ausentes.

El "saldo" es el ledger interno de caja. No se compara contra un extracto
bancario externo porque ese modelo no existe; esa conciliación queda fuera de esta
entrega.

### 3.4 Diferencias que impiden publicar

El periodo queda `EN_REVISION` y no genera PDF cuando existe al menos una de:

- Comprobante de pago en `EN_REVISION` u `OBSERVADO` con `fecha_operacion <= corte`.
  Incluye pendientes de periodos anteriores.
- Cuenta de caja con saldo negativo al corte.
- Pago de egreso `CONFIRMADO` con `fecha_pago <= corte` sin movimiento
  `PAGO_EGRESO` asociado hasta el corte.
- Cuenta con movimientos hasta el corte en otra moneda (`MONEDA_NO_COMPATIBLE`).

Las diferencias se guardan con código, mensaje y referencia para que Tesorería
pueda resolverlas. No existe cierre forzado ni reapertura de un periodo cerrado.

### 3.5 Máquina de estados

```
POST periodo sin cierre
  ├─ sin diferencias -> CERRADO
  └─ con diferencias -> EN_REVISION
POST periodo EN_REVISION -> recalcula; puede pasar a CERRADO
POST periodo CERRADO   -> 409 CIERRE_YA_CERRADO
```

Un cierre `CERRADO` es inmutable: la aplicación rechaza mutaciones y un trigger de
PostgreSQL bloquea `UPDATE`/`DELETE` sobre la fila. Una corrección posterior se
realiza en un periodo nuevo o mediante un ticket específico de reapertura.

### 3.6 Snapshot

`cierres_mensuales.contenido` guarda un JSON canónico con:

- `version`, condominio, periodo, fechas, moneda y fecha de generación.
- Resumen: ingresos, egresos, flujo neto, saldo de caja y cuentas por cobrar.
- Recaudación: emitido, cobrado, pendiente y detalle por unidad.
- Ingresos: total y detalle por comprobante/unidad, sin voucher.
- Egresos: total, detalle por proveedor/concepto y reversos.
- Caja: saldo por cuenta.
- Cuentas por cobrar: detalle por unidad, periodo y antigüedad.
- Diferencias.

Los importes dentro del JSON son cadenas decimales con dos posiciones. La tabla
guarda totales `NUMERIC(12,2)` y `hash_contenido` SHA-256 del JSON canónico. Nunca
se usa `float`.

---

## 4. Balance mensual PDF (REP-04)

- Solo se genera desde un cierre `CERRADO`.
- El documento identifica condominio, periodo, moneda, fecha de cierre y fecha de
  generación.
- Incluye resumen, ingresos, egresos, recaudación, caja y cuentas por cobrar.
- Se regenera bajo demanda desde el snapshot; no se lee de tablas vivas.
- Nombre de descarga: `Balance_Mensual_[Periodo].pdf`.
- Un fallo de exportación no modifica el cierre ni sus importes.

---

## 5. API

| Método y ruta | Permiso | Resultado |
|---|---|---|
| `GET /condominios/{cid}/reportes/cierres` | Junta/Auditor | Lista paginada de cierres. |
| `GET /condominios/{cid}/reportes/cierres/{periodo}` | Junta/Auditor | Detalle, diferencias y snapshot. |
| `POST /condominios/{cid}/reportes/cierres` | Junta escritura | Ejecuta o recalcula `EN_REVISION`; `200` con el cierre. |
| `GET /condominios/{cid}/reportes/cierres/{periodo}/balance.pdf` | Junta/Auditor | PDF de un cierre `CERRADO`; `409 CIERRE_EN_REVISION` si no está publicado. |

Contrato OpenAPI: [reportes.paths.yaml](../../03-contracts/openapi/reportes.paths.yaml)
y [reportes.schemas.yaml](../../03-contracts/openapi/reportes.schemas.yaml).

---

## 6. Auditoría

Cada ejecución registra en `auditoria_logs`, con los siete campos obligatorios y
cadena de hash:

- `CIERRE_MENSUAL_EN_REVISION` cuando hay diferencias.
- `CIERRE_MENSUAL_CERRADO` cuando el snapshot queda inmutable.

El estado anterior/posterior conserva periodo, estado, totales y hash. Un reintento
de `EN_REVISION` actualiza el borrador sin duplicar filas.

---

## 7. Fuera de alcance

- Conciliación contra extracto bancario externo.
- Cierre automático programado.
- Reapertura o corrección de un periodo `CERRADO`.

## 8. Consulta financiera y publicación (REP-01/02/05)

### Dashboard de Junta (REQ-14)

Resumen es la entrada del dashboard: selector mensual (mes actual Lima por
defecto), última actualización, ingresos/egresos/flujo y caja al corte del
periodo; deuda, morosidad y reserva declarada actuales con su fecha explícita.
Reportes conserva el detalle y las operaciones. No se duplican cálculos.

`GET /condominios/{cid}/reportes/resumen?periodo=YYYY-MM` reutiliza indicadores
en la misma transacción REPEATABLE READ y añade:
- Comprobantes EN_REVISION y OBSERVADO de todo el condominio, sin límite de página.
- Unidades activas/inactivas y activas con deuda vencida actual (fecha de emisión
  <= hoy, vencimiento < hoy, saldo positivo; se cuenta cada unidad una sola vez).
- Presupuesto del periodo seleccionado (estado, monto, moneda), nulo si no existe;
  emisión registrada en lote y número de cuotas; no depende de visitar Presupuesto.
- Último cierre por periodo, estado y fecha de publicación (nula si no publicado).
  Se verifica su hash antes de presentarlo.

Junta/Superadmin/Auditor leen; residentes y contexto ajeno reciben 403.
Respuestas privadas sin caché, consultas sin mutaciones. Error o ausencia no se
presentan como ceros simulados. Filtros futuros o inválidos: 422.
Resumen carga independientemente de la bandeja paginada de conciliación.

- `GET /condominios/{cid}/reportes/morosidad`: Junta/Auditor; filtros opcionales
  periodo de emisión, edificio y estado `TODOS`/`AL_DIA`/`DEUDOR`/`EN_MORA`.
  Una fila por cuota, saldo actual (no reconstrucción histórica), fecha Lima,
  vencimiento, antigüedad, exigible, pagado y pendiente. Vencida significa fecha
  de vencimiento anterior a hoy y pendiente positivo; no ejecuta moras.
  Incluye unidades inactivas con obligaciones. Totales sobre todos los resultados
  filtrados, independientes de la paginación (`offset`, `limit` 1–100).
  El detalle separa capital y mora pendientes usando la misma imputación de
  componentes del fondo de moras (ledger diario o prelación legacy), sin recalcular
  recargos. No confundir mora emitida con mora aún pendiente.
- `GET /condominios/{cid}/reportes/indicadores?periodo=YYYY-MM`: Junta/Auditor.
  Morosidad monetaria = deuda vencida actual / exigible actual de cuotas emitidas
  hasta hoy × 100. Recaudación = ingresos APROBADO por fecha bancaria en el mes;
  egresos netos y caja desde el ledger de la misma moneda. Flujo = ingresos menos
  egresos. Cero denominador devuelve porcentaje nulo. Periodo actual o pasado,
  fecha de actualización explícita. Fondo de moras disponible desde su ledger;
  fondo de reserva manual según §9 (nulo hasta configurarlo).
  No se confunde con moras ni se suman monedas distintas.
- `POST /condominios/{cid}/reportes/cierres/{periodo}/publicar`: Junta escritura,
  solo CERRADO íntegro. Publicación idempotente, única por cierre, auditada en la
  misma transacción; no cambia el snapshot inmutable.
- `GET /condominios/{cid}/reportes/publicados`: Junta/Auditor y residentes con
  vínculo activo PROPIETARIO_TITULAR o COPROPIETARIO en ese condominio.
  Lista paginada solo con periodo y fecha de publicación.
- `GET /condominios/{cid}/reportes/publicados/{periodo}/balance.pdf`: mismo acceso.
  PDF desde el snapshot cerrado, solo resumen/recaudación/caja agregados, sin
  unidades, deudas individuales, vouchers, referencias de pagos ni proveedores.
  No se expone el endpoint administrativo a propietarios. Un no publicado es 404.
  Estado de cuenta propio conserva su endpoint autorizado existente.
- Dinero Decimal/string; porcentajes string con dos decimales. Consultas sin
  efectos sobre saldos y respuestas privadas sin caché. Publicar registra los
  siete campos y actor; el auditor no publica. Inquilinos no acceden al balance.

## 9. Fondo de reserva demostrativo (0043)

Registro independiente de caja y fondo de moras. Sin adjuntos ni aprobaciones.
Junta/Superadmin configura una única APERTURA con fecha y monto >= 0, y registra
APORTE/USO con monto > 0, fecha y descripción breve obligatoria. Auditor solo lee;
residentes solo ven el agregado en balances publicados, no el historial.
No hay saldo cero implícito: sin apertura la consulta devuelve configurado=false.

- `GET /condominios/{cid}/reportes/fondo-reserva`: saldo actual, moneda, fecha
  inicial, historial paginado (`offset`, `limit` 1–100), hay_mas.
- `POST` misma ruta: `{tipo: APERTURA|APORTE|USO, monto: string decimal,
  fecha: YYYY-MM-DD, descripcion, clave: UUID}`. Resultado 200 con movimiento.
- `POST .../fondo-reserva/{id}/reversos`: `{fecha, descripcion, clave}`.
  Revierte una sola vez el importe completo del movimiento original, sin borrar.
  No se revierten reversos. Corregir apertura no permite crear otra apertura.
- Clave idempotente por condominio: misma entrada devuelve el mismo movimiento;
  reutilizarla con otro contenido es 409. Importes NUMERIC(12,2), sin float.
- No se permiten fechas futuras ni anteriores a apertura; el reverso no antecede
  al original. No se permite saldo negativo al final de ninguna fecha del historial,
  incluso con movimientos retroactivos. Los movimientos de un día se netean juntos.
- API y trigger PostgreSQL impiden editar/borrar movimientos. Toda escritura
  registra los siete campos de auditoría en la misma transacción y se serializa
  con cierres/publicaciones. No modifica ingresos, egresos ni saldo de caja.
- KPI muestra saldo actual declarado. Nuevos cierres incorporan saldo al corte
  (nulo si la apertura es posterior al corte). PDF administrativo/público muestra
  solo agregado etiquetado demostrativo. Cierres existentes permanecen intactos.
