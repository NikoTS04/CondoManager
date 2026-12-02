# PROC-07: Mesa de Ayuda y Gestión de Tickets de Incidencias

## 1. Ficha del Proceso
- **Identificador:** PROC-07
- **Responsable del Módulo:** **Mantenimiento / Administración**
- **Estado:** En Especificación
- **Versión:** 1.2
- **Módulos Vinculados:** PROC-06 (Proveedores), PROC-03 (Notificaciones)

---

## 2. Propósito y Alcance del Proceso
Permitir a los residentes reportar desperfectos, averías o incidencias en áreas comunes e infraestructura del condominio (ej. luminarias fundidas en pasadizos, filtraciones de agua, fallas en ascensores o portones de acceso), brindando trazabilidad en el ciclo de resolución y cierre formal con retroalimentación del vecino.

---

## 3. Disparadores y Ciclo de Vida del Ticket

### Flujo de Estados:
$$\text{REGISTRADO} \longrightarrow \text{ASIGNADO} \longrightarrow \text{EN\_PROCESO} \longrightarrow \text{RESUELTO} \longrightarrow \text{CERRADO}$$

1. **Apertura por Residente (CON-53):** El vecino elige categoría fija, descripción libre, urgencia y alcance Mi torre (EDIFICIO) o Todo el condominio (CONDOMINIO). Servidor genera ubicación desde torre/piso/departamento. Antes de registrar un posible duplicado abierto exige confirmación explícita. Los avisos generales comparten solo metadatos mínimos. Puede adjuntar foto JPEG/PNG de hasta 3 MiB; una foto inválida se descarta con advertencia. Véase [contrato del portal](../05-api/portal-residente-pagos-incidencias.md).
2. **Clasificación por Junta (CON-54):** Una cuenta `ADMIN_JUNTA` del condominio confirma o corrige la categoría y fija la prioridad (Baja, Media, Alta o Urgente). El ticket sigue `REGISTRADO` y conserva los datos declarados por el residente. La bandeja resalta y coloca primero los tickets urgentes pendientes, usando la prioridad confirmada o, mientras se revisan, la urgencia reportada.
3. **Rechazo (CON-54):** Junta puede pasar un ticket `REGISTRADO` a `RECHAZADO` con un motivo obligatorio que el reportante puede consultar. Un rechazo es terminal en este flujo. Una revisión con versión desactualizada se rechaza. Las decisiones y sus valores previos y posteriores se guardan en auditoría en la misma transacción.
4. **Asignación por Administración (CON-55):** El administrador evalúa la falla y asigna el ticket a un responsable interno vigente del condominio o a un proveedor externo del directorio de PROC-06. La asignación exige plazo futuro, versión vigente y una clave de idempotencia; cada confirmación guarda responsable, actor, fecha y avisos en la misma transacción.
5. **Costo único y resolución (CON-56):** Al asignar por primera vez, Junta registra repuesto/material (opcional si su importe es cero), monto del repuesto y monto de mano de obra no negativos, más una evidencia JPEG/PNG opcional de hasta 3 MiB. El servidor calcula un único total: repuesto + mano de obra, con `Decimal` y `NUMERIC(12,2)`. Reasignar conserva este costo y su evidencia. El portal no permite avances repetitivos. Se permite `ASIGNADO → RESUELTO` sin un avance intermedio; `EN_PROCESO` se conserva para reaperturas e históricos. La resolución exige descripción y admite una evidencia opcional, nunca nuevos repuestos ni importes. El proveedor no resuelve ni cierra el ticket.
6. **Confirmación y cierre (CON-57):** El residente confirma su conformidad y califica la atención, o reabre con motivo; Junta puede cerrar con una decisión administrativa autorizada.

El registro guarda la auditoría y encola un correo por cada cuenta activa con
rol `ADMIN_JUNTA` en el condominio del residente, en la misma transacción. El
correo incluye el identificador y el enlace privado al reporte. Si no hay cuentas
administrativas elegibles, el registro se conserva y la auditoría registra cero
avisos encolados. Un reintento con la misma clave y los mismos datos reutiliza
el ticket y sus avisos. El reportante con vínculo activo y la Junta de su
condominio pueden consultar el reporte y su foto.

En **Mis reportes**, el residente puede volver a consultar sus incidencias
del condominio activo, ordenadas de la más reciente a la más antigua. El
listado muestra la fecha, el estado vigente y el motivo de rechazo cuando
corresponde. Cada reporte abre su detalle y conserva las reglas de acceso
por autor y vínculo activo.

---

## 3.1 Proveedores y cargos por incidencia

- La asignación selecciona un proveedor activo del directorio del mismo condominio.
  Backend obtiene nombre y correo del directorio, conservando las instantáneas históricas.
- Una incidencia nueva tiene un único costo inmutable. Registrarlo no genera deuda.
  Al resolver con total positivo es obligatorio elegir `EQUITATIVA` o `POR_ALICUOTA`,
  previsualizar y confirmar el total único. El concepto público se genera desde el
  código del ticket, sin copiar notas, repuestos ni evidencias internos.
- Los participantes se determinan en servidor desde el alcance del reporte: `EDIFICIO`
  incluye solo departamentos activos de la torre de su departamento de origen;
  `CONDOMINIO` incluye todos los activos del condominio. Las alícuotas se normalizan
  entre estos participantes. No se permite sustituirlos por una selección manual.
- Resolución, historial, cargos y auditorías se confirman en una única transacción.
  Una huella obsoleta, falta de participantes o coeficientes inválidos impide todo
  el cambio. Un total cero permite resolver sin reparto ni cargos.
- Se calcula con Decimal: piso a centavos, remanente por mayor residuo, desempate por
  UUID ascendente. El desglose debe sumar exactamente el monto original.
- La previsualización incluye huella de monto, participantes y coeficientes. Publicar
  exige huella vigente y clave idempotente. Un monto admite un único reparto.
  Reintentar devuelve el original sin recalcular ni duplicar cargos.
- Se guardan participantes, coeficientes, importes, actor, fecha y auditoría. No se editan
  ni borran cargos publicados; futuras correcciones requieren un contrato compensatorio.
  Cambiar coeficientes o reabrir el ticket no modifica las deudas.
- Una reapertura reutiliza el reparto publicado: volver a resolver no lo recalcula,
  no cambia el método ni genera nuevos cargos. Cada resolución es idempotente.
- Los costos y repartos históricos se conservan sin sumarlos automáticamente. Un
  ticket antiguo abierto sin cargos exige regularización explícita de su costo único
  antes de resolver. Si ya tiene repartos publicados, la resolución conserva esos
  cargos y no crea otros; no se permite regularizarlo ni añadir más costos desde el
  portal. Las rutas históricas de reparto quedan limitadas a costos históricos no
  sustituidos por un costo único. El costo nuevo solo se publica al resolver.
- El residente consulta solo cargos de sus vínculos activos, aunque no sea el reportante.
  Recibir un cargo no autoriza consultar el ticket, comentarios ni evidencias privados.
- Puede reportar un comprobante para uno, varios o todos los cargos pendientes de UN
  departamento. La selección es persistente y su suma debe coincidir con el comprobante.
  No se mezclan cargos con cuotas en el mismo comprobante en este incremento.
- Solo aprobar cancela los importes seleccionados; observar/rechazar no paga. Si otro
  comprobante pagó un destino, se rechaza la aprobación sin reasignar fondos.
- Los pagos dirigidos no participan en prelación/reconstrucción de cuotas, no generan
  saldo a favor ni moras y no cambian por sí solos la solvencia para reservas.
  Se integran cargos y abonos al estado de cuenta. No se habilitan envíos ni pasarelas.

## 4. Mejora Futura Propuesta: Clasificación y Asignación con IA + RPA

> **Estado:** Propuesta pendiente (`TIC-06`). No implementada.

La mejora conserva el flujo anterior y asiste la clasificación y asignación mediante dos capacidades complementarias:

- **IA:** interpreta la descripción y evidencia, recomienda categoría, prioridad y especialidad responsable, detecta posibles duplicados y entrega un nivel de confianza.
- **RPA:** aplica reglas predefinidas y ejecuta la creación, asignación, inicio del plazo, actualización de estado, auditoría y verificación del resultado.

La IA no autoriza por sí sola el cierre, rechazo, gasto o tratamiento de una incidencia crítica. RPA tampoco interpreta libremente la incidencia: solo ejecuta reglas y acciones permitidas.

### 4.1 Regla ECA

> **CUANDO** un residente reporte una incidencia, **SI** la IA la clasifica con confianza suficiente, el caso no es crítico, no existe un duplicado confirmado y hay un proveedor compatible, **ENTONCES** RPA crea y asigna el ticket, inicia el plazo y registra la ejecución.

Si alguna condición no se cumple, el ticket permanece `REGISTRADO` o pasa a una bandeja de excepciones para revisión humana.

### 4.2 Ciclo Propuesto

| Fase | Ejecución |
| :--- | :--- |
| **Evento** | El residente registra descripción, ubicación, urgencia percibida y evidencia. |
| **Análisis IA** | Sugiere categoría, prioridad, duplicados y especialidad responsable; entrega nivel de confianza. |
| **Evaluación de reglas** | Valida umbral, criticidad, datos completos, duplicidad y proveedor compatible. |
| **Decisión** | Procesar automáticamente o solicitar revisión humana. |
| **Acción RPA** | Crea, asigna, inicia el plazo, actualiza el estado y registra auditoría. |
| **Verificación** | Confirma ticket único, estado permitido, responsable compatible, plazo y auditoría persistida. |
| **Retroalimentación** | El administrador corrige recomendaciones y el residente confirma o rechaza la solución. |

### 4.3 Modalidad de RPA

- **Desatendida:** procesa casos normales, controla plazos, verifica poscondiciones y escala vencimientos en segundo plano.
- **Atendida:** presenta la recomendación y solicita confirmación ante baja confianza, criticidad, ambigüedad, costo elevado o falta de proveedor compatible.

---

## 5. Detección, Recuperación y Control

| Señal | Decisión |
| :--- | :--- |
| Datos obligatorios incompletos | Solicitar corrección sin perder el reporte. |
| Baja confianza o contradicción | Detener asignación desatendida y solicitar revisión. |
| Señal crítica | Priorizar y escalar inmediatamente a una persona. |
| Posible duplicado | Proponer vinculación; no fusionar ni eliminar automáticamente. |
| Proveedor incompatible o no disponible | Buscar alternativa o escalar al administrador. |
| Fallo temporal | Reintentar con límite sin duplicar acciones. |
| Ejecución parcial | Marcar `FALLIDO_CONTROL` y continuar desde el último paso seguro. |
| Residente no conforme | Reabrir el ticket en `EN_PROCESO` y conservar el motivo. |

El administrador puede detener, corregir, reasignar o reanudar la automatización. Ningún fallo elimina el reporte original.

---

## 6. Indicadores de Evaluación

1. **Tiempo promedio de asignación:** suma de tiempos entre registro y asignación / tickets asignados.
2. **Exactitud de clasificación confirmada:** recomendaciones aceptadas sin corrección / recomendaciones revisadas x 100.
3. **Resolución dentro del plazo:** tickets resueltos dentro del SLA / tickets resueltos x 100.

Los indicadores se medirán durante un piloto; no representan resultados obtenidos.

---

## 7. Registro de Auditoría
Campos mínimos registrados en `auditoria_logs`:
- `departamento_id`: Departamento del residente informante.
- `timestamp`: UTC.
- `accion_ejecutada`: `"CREACION_TICKET_INCIDENCIA"`, `"ASIGNACION_RPA_TICKET"`, `"CORRECCION_RECOMENDACION_IA"` o `"CIERRE_CONFORME_TICKET"`.
- `motivo`: `"Falla en luminaria de pasadizo piso 4 - Atendido por electricista"`.
- `resultado`: `"RESUELTO"`.
- `estado_anterior`: `{"estado_ticket": "EN_PROCESO"}`.
- `estado_posterior`: `{"estado_ticket": "RESUELTO", "costo_reparacion": 45.00}`.

Cuando participe la mejora `TIC-06`, también se registra la recomendación original, confianza, reglas evaluadas, corrección humana, paso fallido, número de reintentos y verificación final.
