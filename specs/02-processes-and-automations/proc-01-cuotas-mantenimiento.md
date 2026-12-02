# PROC-01: Gestión de Cuotas de Mantenimiento

## 1. Ficha del Proceso
- **Identificador:** PROC-01
- **Responsable del Módulo:** **Anderson**
- **Estado:** En Especificación
- **Versión:** 1.1 (CON-9 especificado)
- **Módulos Vinculados:** PROC-02 (Pagos), PROC-03 (Notificaciones), PROC-08 (Reportes)

---

## 2. Propósito y Alcance del Proceso
Implementación 0018: ítems opcionales para conservar presupuestos legacy;
detalle nuevo con catálogo, total calculado, versión y snapshot congelado al
aprobar. La emisión detallada usa el snapshot, conserva cargos y ajustes por
cuota y no vuelve a repartir el total global. Padrón diferente al aprobado
rechaza emisión. Total cero permitido solo en el contrato detallado, sin
cuotas negativas ni consumo ficticio de saldos a favor.

Regla objetivo vigente: [prorrateo jerárquico y mora diaria](../02-domains/01-cuotas/prorrateo-y-mora-diaria.md).
El presupuesto se desglosa por concepto, edificio y unidad; el piloto usa pisos
para repartir AACC y división entre 139 para edificio 03. Esta ampliación está
pendiente de implementación; conserva el historial de CON-9/10/11/13.

Automatizar el cálculo, generación masiva y emisión periódica de las cuotas ordinarias y extraordinarias de mantenimiento para cada departamento o unidad habitacional del condominio/edificio. 

El módulo calcula el importe correspondiente a cada unidad según su modelo de reparto (alícuota fija o coeficiente de participación inmobiliario), programa su fecha de vencimiento y mantiene actualizado el estado de cada obligación financiera.

---

## 3. Disparadores y Eventos de Entrada
1. **Cron Programado de Inicio de Mes (Automático):** Disparado el primer día calendario de cada mes a las 00:00:00.
2. **Generación Manual por el Administrador (Bajo Demanda):** Formulario para emitir cuotas extraordinarias (ej. cuota especial para pintura de fachada o reparación de ascensores).
3. **Registro presupuestal por la junta:** Creación o modificación de un presupuesto
   mensual mientras permanece en `BORRADOR`.
4. **Aprobación presupuestal:** Transición explícita e irreversible de
   `BORRADOR` a `APROBADO`, previa a la emisión de cuotas.

---

## 4. Reglas de Negocio y Fórmulas

### 4.1 Ciclo de vida del presupuesto mensual (CON-9)

1. Un usuario `SUPERADMIN` o `ADMIN_JUNTA` autorizado registra condominio,
   periodo `YYYY-MM`, moneda, monto total positivo y fecha de vencimiento del
   mismo periodo.
2. El sistema valida que la moneda coincida con la del condominio y crea el
   registro en `BORRADOR` junto con `PRESUPUESTO_CREADO`.
3. Mientras sea borrador, los mismos roles pueden reemplazar sus datos; cada
   cambio genera `PRESUPUESTO_MODIFICADO` con estado anterior y posterior.
4. La aprobación registra `aprobado_por`, `aprobado_en` en UTC y la auditoría
   `PRESUPUESTO_APROBADO` dentro de una única transacción.
5. Un presupuesto aprobado no puede modificarse ni aprobarse nuevamente. Solo
   puede existir una fila por `(condominio_id, periodo)`.
6. `AUDITOR` tiene acceso de solo lectura dentro de su condominio. Todas las
   consultas validan el contexto del JWT para impedir cruces entre condominios.
7. Junta puede seleccionar una torre para editar sus gastos exclusivos y consultar
   su prorrateo y fondo de moras. Los ítems nuevos en esa vista usan
   `DIRECTO_EDIFICIO`. Los gastos comunes (`POR_PISOS`) y asignaciones explícitas
   que incluyen la torre se identifican como compartidos: editarlos afecta al
   presupuesto común. Cambiar la selección conserva los cambios de otras torres.
   Guardar y aprobar siguen operando sobre el presupuesto completo del periodo;
   la selección no crea presupuestos ni aprobaciones independientes.
8. Una torre sin departamentos activos muestra una advertencia. No se crean
   participantes ficticios ni se omite la validación del padrón para repartirle
   gastos. Un presupuesto histórico sin detalle conserva su contrato global.

```text
[BORRADOR] --APROBAR--> [APROBADO]
     |                       |
     +-- MODIFICAR           +-- INMUTABLE
```

### 4.2 Cálculo del Monto por Departamento
La consulta administrativa del periodo muestra las cuotas persistidas si existe
un lote o cuotas previas, incluyendo unidades desactivadas después de la emisión.
Se distinguen exigible, pagado y pendiente; no se recalculan los importes emitidos.
Antes de emitir, un presupuesto detallado utiliza su snapshot aprobado. Solo el
presupuesto legacy sin detalle ofrece una estimación por coeficientes activos
normalizados; se identifica como aproximación, no como cargo exigible.

Junta consulta el estado antes de ofrecer la emisión. Mientras carga o falla la
consulta, no permite emitir; si ya está emitido, retira la acción y marca el paso
completado. Después de emitir, recarga cuotas/estado. Un `LOTE_YA_EMITIDO` causado
por concurrencia se reconcilia consultando el periodo y se muestra como estado
informativo, manteniendo la restricción transaccional contra duplicados.

El sistema soporta dos modalidades parametrizables por edificio:
1. **Modalidad Alícuota / Coeficiente de Propiedad:**
   $$\text{Cuota}(d) = \text{Presupuesto Total Ordinario} \times \frac{\text{Coeficiente}(d)}{100}$$
   *Donde $\sum \text{Coeficiente} = 100.000\%$.*
2. **Modalidad Cuota Equitativa Fija:**
   $$\text{Cuota}(d) = \frac{\text{Presupuesto Total Ordinario}}{N \text{ Unidades Activas}}$$

### 4.3 Fechas Clave y Plazos
- **Fecha de Emisión:** Día 1 del mes correspondiente.
- **Fecha Límite de Pago Oportuno (Vencimiento):** Día 10 a las 23:59:59 de `America/Lima` en el piloto.
- **Periodo de Gracia:** Predeterminado 0; configurable globalmente y por vínculo del responsable de pago propietario/inquilino. La cuota conserva la política efectiva al emitirse.

### 4.4 Manejo de Saldos a Favor Anteriores
Si un departamento cuenta con un saldo a favor en su cuenta corriente (originado por pagos en exceso previos o notas de crédito):
- El sistema aplica automáticamente dicho saldo para amortizar o liquidar la nueva cuota emitida:
  $$\text{Monto a Pagar} = \max(0, \text{Cuota Emitida} - \text{Saldo a Favor})$$
- Se descuenta el saldo a favor consumido y se registra el movimiento correspondiente.

---

## 5. Ciclo de Automatización

| Fase | Detalle Técnico |
| :--- | :--- |
| **1. Evento** | `CronJob: 0 0 1 * *` dispara la tarea `GenerarCuotasMensuales(condominio_id, periodo)`. |
| **2. Evaluación de Reglas** | En la integración de CON-11, consulta por `condominio_id + periodo` exclusivamente el presupuesto `APROBADO` persistido por CON-9, la lista de unidades activas, sus coeficientes de participación y los saldos a favor pendientes. El cliente dejará de proporcionar un monto sustituto. |
| **3. Decisión** | ¿Existe presupuesto aprobado para el periodo? <br>- Sí $\rightarrow$ Continúa con el cálculo individual por departamento. <br>- No $\rightarrow$ Genera alerta urgente al Administrador y aborta emisión masiva. |
| **4. Acción** | 1. Inserta las filas en la tabla `cuotas_mantenimiento` con estado `EMITIDA`. <br>2. Aplica saldos a favor si existiesen. <br>3. Cambia estado a `PENDIENTE` (o `PAGADA` si se cubrió con saldo a favor). <br>4. Emite el evento `CuotasEmitidasEvent(periodo)`. |
| **5. Verificación** | La suma de cuotas brutas coincide con el presupuesto distribuible aprobado, después de abonos y cobertura con moras cobradas, no con el gasto bruto. Cada nivel e ítem cierra centavos. Dispara PROC-03. |

---

## 6. Máquina de Estados de la Cuota

```
 [ INICIO ]
     │
     ▼
 [ EMITIDA ] ──(Tiene saldo a favor total)──▶ [ PAGADA ] (Cerrada)
     │
     ▼
 [ PENDIENTE ] ──(Pago conciliado a tiempo)─▶ [ PAGADA ]
     │
     ▼ (Llega fecha de vencimiento)
 [ VENCIDA ] ──(Se supera periodo de gracia)──▶ [ EN_MORA ] ──(Pago tardío)─▶ [ PAGADA ]
```

---

## 7. Intervención Humana y Excepciones
- **Aprobación de Cuotas Extraordinarias:** El Administrador ingresa el monto total aprobado en acta de asamblea, la cantidad de cuotas a fraccionar y la descripción del proyecto.
- **Anulación de Cuota:** En caso de error de digitación del presupuesto, solo se permite anular una emisión si ningún residente ha efectuado pagos aún sobre dicho lote; en caso contrario, se procesa vía ajuste contable auditado.

---

## 8. Registro de Auditoría
Las operaciones de CON-9 escriben en `auditoria_logs` dentro de la misma
transacción del presupuesto:

- `PRESUPUESTO_CREADO`: estado anterior `{}` y estado posterior con el borrador.
- `PRESUPUESTO_MODIFICADO`: fotografías completas anterior y posterior.
- `PRESUPUESTO_APROBADO`: transición de `BORRADOR` a `APROBADO`, incluyendo actor
  y fecha UTC.
- Al ser eventos generales del condominio, `departamento_id` se registra como
  `NULL`.

Campos mínimos registrados en `auditoria_logs`:
- `departamento_id`: Identificador de la unidad.
- `timestamp`: Marca de tiempo UTC.
- `accion_ejecutada`: `"EMISION_CUOTA_ORDINARIA"` o `"APLICACION_SALDO_FAVOR"`.
- `motivo`: `"Emisión mensual automatizada periodo 2026-10"`.
- `resultado`: `"EXITOSO"`.
- `estado_anterior`: `{"estado": "SIN_EMISION", "saldo": 0.00}`.
- `estado_posterior`: `{"cuota_id": "uuid", "monto": 165.50, "estado": "PENDIENTE"}`.

---

## 9. Escenarios de Aceptación (BDD)
Los escenarios ejecutables completos de creación, validación, aprobación,
autorización, unicidad y aislamiento se encuentran en
`02-domains/01-cuotas/features/cuotas.feature`.

```gherkin
Escenario: Emisión exitosa de cuota ordinaria mensual
  Dado que existe un condominio con presupuesto mensual aprobado de S/ 20,000
  Y el departamento 301 tiene un coeficiente de participación del 0.85%
  Cuando el reloj del sistema marca las 00:00 del día 1 del mes
  Entonces el sistema emite una cuota de S/ 170.00 para el departamento 301
  Y la cuota queda en estado "PENDIENTE" con fecha de vencimiento el día 10 del mes en curso.
```
# Integración persistente CON-11 (Sprint 1)

La [especificación de dominio](../02-domains/01-cuotas/spec.md#emisión-persistente-con-11)
define el contrato vigente de emisión: el comando contiene solo condominio y
periodo. CON-9 aporta el presupuesto aprobado; CON-10 aporta el método vigente y
departamentos activos; CON-13 aplica créditos después del cierre de centavos.
El presupuesto no puede sustituirse con importes enviados por el cliente.

Se guarda el lote, todas sus cuotas, amortizaciones, auditoría y
`CuotasEmitidasEvent` en una sola transacción. El evento se publica desde outbox a
Redis Streams con entrega al menos una vez. La unicidad por condominio/periodo
y el bloqueo de la raíz protegen reintentos concurrentes entre API y worker.
La API exige administrador autorizado; el worker ejecuta como sistema.

El worker revisa diariamente a las 00:00 UTC y al arrancar desde
`CUOTAS_DIA_EMISION` (1..28, predeterminado 1); recupera pendientes del mes actual.
La ejecución manual permite seleccionar otro periodo sin cambiar el presupuesto.
Escenarios ejecutables: `02-domains/01-cuotas/features/emision.feature`.
