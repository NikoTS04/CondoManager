# PROC-08: Reportería Financiera, Indicadores (KPIs) y Balances Mensuales

## 1. Ficha del Proceso
- **Identificador:** PROC-08
- **Responsable del Módulo:** **Junta Directiva / Tesorería**
- **Estado:** REP-01 a REP-05 y fondo manual demostrativo implementados
- **Versión:** 3.0
- **Módulos Vinculados:** PROC-01 (Cuotas), PROC-02 (Pagos), PROC-06 (Egresos)

---

## 2. Propósito y Alcance del Proceso
Consolidar el mes operativo en un snapshot inmutable y generar el balance de
rendición de cuentas en PDF, consultar deuda e indicadores operativos y publicar
el resumen autorizado para propietarios.

---

## 3. Catálogo de Indicadores Clave (KPIs)

| Indicador | Fórmula Matemática | Frecuencia | Utilidad de Gestión |
| :--- | :--- | :--- | :--- |
| **Tasa de Morosidad Monetaria** | Deuda vencida actual / exigible actual de cuotas emitidas hasta hoy × 100 | Diaria | Alerta de liquidez; no es una reconstrucción histórica. |
| **Porcentaje de Recaudación Oportuna** | $\frac{\sum \text{Cobrado hasta Fecha Corte}}{\sum \text{Total Emitido Periodo}} \times 100$ | Mensual (Día 10, Lima) | Usa fecha bancaria validada; la gracia no amplía el indicador de puntualidad. |
| **Flujo de Caja Neto** | $\sum \text{Ingresos Conciliados} - \sum \text{Egresos Ejecutados}$ | Mensual | Muestra si el condominio opera con superávit o déficit en el periodo. |
| **Fondo de Reserva Acumulado** | $\sum \text{Aportes Reserva} - \sum \text{Gastos Emergencia}$ | Continua | Capital de contingencia disponible ante fallas mayores de infraestructura. |

REP-01 expone morosidad, recaudación monetaria y flujo. La puntualidad al día 10
permanece como indicador objetivo, no se confunde con el total cobrado del mes.
El fondo de reserva usa el ledger manual declarado (0043), separado de moras.
Hasta configurar su apertura no se inventa un saldo. REP-02 expone deuda.
El cierre de REP-03 calcula solo los
totales necesarios para el balance; no publica una tasa de morosidad ni un KPI de
puntualidad.

---

## 4. Cierre mensual y balance PDF (REP-03 / REP-04)

Estado 0041: `cierres_mensuales` y `src/modules/reportes/` implementan el cierre
manual por periodo y el balance PDF. El reporte de prorrateo (0018–0020) sigue
siendo un documento presupuestal distinto y conserva su propio snapshot aprobado.

### 4.1 Flujo

1. Tesorería elige un periodo ya terminado (`YYYY-MM`).
2. El sistema consolida, en una transacción consistente:
   - ingresos aprobados por fecha bancaria,
   - egresos y reversos por fecha de operación de caja,
   - saldo de caja al corte,
   - cuotas emitidas y cuentas por cobrar con antigüedad,
   - recaudación emitida/cobrada/pendiente y estado por unidad.
3. Si no hay diferencias, el cierre pasa a `CERRADO` y queda inmutable.
4. Si hay comprobantes pendientes, caja negativa o pagos sin movimiento, queda
   `EN_REVISION` y no se publica.
5. El PDF se genera bajo demanda únicamente desde un cierre `CERRADO`.

### 4.2 Reglas

- Corte en `America/Lima`; solo meses terminados. El mes en curso responde
  `422 PERIODO_NO_CERRADO`.
- Ingresos: `comprobantes_pago.estado = APROBADO` y `fecha_operacion` en el mes.
- Egresos: `movimientos_caja` de tipo `PAGO_EGRESO`/`REVERSO_PAGO` en el mes.
- El saldo es el ledger interno de caja. No hay conciliación contra extracto
  bancario externo en esta entrega.
- No se suman monedas distintas: una cuenta con movimientos en otra moneda al
  corte deja el cierre en revisión. Los egresos netos admiten reversos negativos.
- Se excluyen pagos y devengos diarios posteriores al corte de las cuentas por
  cobrar. La base legacy sin fechas se conserva sin inventar movimientos.
- Un `CERRADO` no se recalcula ni se reabre. Un reintento sobre `EN_REVISION`
  reemplaza el borrador y conserva una sola fila por `(condominio, periodo)`.
- Un cierre no genera PDF si está `EN_REVISION`.

### 4.3 Documento

`Balance_Mensual_[Periodo].pdf` identifica condominio, periodo, moneda, fecha de
cierre y fecha de generación. Incluye resumen, ingresos, egresos, recaudación,
caja y cuentas por cobrar. Se regenera desde el snapshot; un fallo de exportación
no modifica estados financieros.

### 4.4 Auditoría

Cada ejecución registra `CIERRE_MENSUAL_EN_REVISION` o `CIERRE_MENSUAL_CERRADO`
en `auditoria_logs` con los siete campos obligatorios y el hash encadenado.

---

## 5. Fuera de alcance

- Conciliación bancaria contra extracto externo.
- Cierre automático programado.
- Reapertura de periodos cerrados.

## 6. REP-01/02/05

REQ-14: la pantalla Resumen integra el dashboard definido en DOM-08 §8:
indicadores existentes y agregados globales de gestión, con lectura consistente.
Incluye selector mensual, fechas y accesos a conciliación, presupuesto, emisión,
cobranza y reportes. No se confunden flujos históricos con saldos actuales.

Extensión 0043: el fondo de reserva pasa de «sin datos» a registro manual
demostrativo, conforme DOM-08 §9. Apertura/aportes/usos/reversos no afectan caja.
Sin sustento ni doble aprobación; sí permisos, auditoría y control de saldo.

Las consultas administrativas son de solo lectura y muestran fecha de actualización,
filtros y totales globales independientes de la página. Se aplican las fórmulas y
permisos de DOM-08 §8. La Junta publica explícitamente un cierre CERRADO; la
publicación es independiente e idempotente, auditada, y no modifica el cierre.
Los propietarios activos solo descargan su versión agregada, sin deuda individual
de terceros. No se implementa un fondo de reserva inexistente mediante datos falsos.
