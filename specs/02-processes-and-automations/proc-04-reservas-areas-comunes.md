# PROC-04: Gestión de Reservas de Áreas Comunes y Control de Solvencia

CON-42 integra la evaluación de deuda persistida mediante el
[contrato financiero Sprint 2](../02-domains/02-pagos-y-moras/sprint-2-anderson.md).
No altera el catálogo, la cancelación ni la política de intervalos de otros tickets.

## 1. Ficha del Proceso
- **Identificador:** PROC-04
- **Responsable del Módulo:** **Brandon**
- **Estado:** En Especificación
- **Versión:** 1.0
- **Módulos Vinculados:** PROC-02 (Pagos y Morosidad), PROC-03 (Notificaciones)

---

## 2. Propósito y Alcance del Proceso
Automatizar el catálogo, calendario y reserva de áreas comunes del condominio (ej. zonas de parrillas/BBQ, salón de usos múltiples/eventos, gimnasio, salas de coworking o canchas deportivas). 

El módulo garantiza la equidad en el uso de los espacios comunes, evita solapamientos de horarios y aplica una **regla de validación cruzada automática con el estado financiero del residente**, impidiendo solicitudes de departamentos que mantengan deudas vencidas impagas.

---

## 3. Disparadores y Eventos de Entrada
1. **Solicitud de Reserva por Residente:** Selección de área común, fecha y franja horaria desde el portal web o móvil.
2. **Evento de Regularización de Deuda (Desbloqueo Automático):** Cuando PROC-02 aprueba un pago que deja la deuda en cero, se emite `SolvenciaRestablecidaEvent`, habilitando automáticamente al residente para reservar.
3. **Cancelación por Residente o Administrador:** Anulación de una reserva previa con liberación del espacio en el calendario.

---

## 4. Reglas de Negocio

### CON-39 — Catálogo administrativo persistente

Contrato vigente: [catálogo de áreas](../02-domains/04-reservas/catalogo-areas.md).
SuperAdmin/Junta configuran áreas de su contexto; Auditor consulta. Edificio
opcional, aforo, costo por turno y duración máxima se guardan junto con apertura/
cierre diarios en hora de Lima. Cambios y auditoría son atómicos. Desactivar no
cancela ni borra reservas anteriores y bloquea nuevas solicitudes. Las reservas
leen condiciones SQL y respetan horario, duración y edificio autorizado.

### 4.1 Validación Cruzada de Solvencia Financiera
La gracia efectiva se toma de la cuota (global o excepción del responsable), no
de una constante ni de la configuración global actual. Con default 0, vence el
10 y restringe desde el 11 en Lima. Mora pendiente también bloquea, aunque el
principal esté pagado. Se consulta deuda, sin depender de que el cron haya corrido.
Ver [regla financiera objetivo](../02-domains/01-cuotas/prorrateo-y-mora-diaria.md).

Antes de evaluar la disponibilidad física de un espacio, el motor consulta el estado financiero del departamento solicitante:
- **Condición de Rechazo Automático:** Si el departamento posee al menos una cuota en estado `EN_MORA` o con vencimiento superado tras el periodo de gracia:
  $$\text{Deuda Exigible}(d) > 0 \implies \text{Bloqueo Inmediato de Reserva}$$
- El sistema muestra un mensaje claro al residente: *"Su departamento registra una deuda vencida pendiente. Regularice su cuota para habilitar el sistema de reservas."*

### 4.2 Control de Disponibilidad y Concurrencia
- **Bloqueo de Intervalos (Pessimistic Lock):** Dos residentes no pueden reservar el mismo espacio en horarios coincidentes o solapados.
- **Aforo y Límites de Uso:** Cada área común posee reglas configurables:
  - *Máximo de reservas activas por departamento:* (ej. máximo 2 reservas activas simultáneas para asegurar rotación).
  - *Anticipación mínima y máxima:* (ej. mínimo 24 horas antes, máximo 30 días de antelación).
  - *Costo de mantenimiento o limpieza:* (si aplica canon o depósito de garantía).

---

## 5. Ciclo de Automatización

| Fase | Detalle Técnico |
| :--- | :--- |
| **1. Evento** | Residente envía solicitud: `POST /api/v1/reservas` con `{area_id, fecha, hora_inicio, hora_fin}`. |
| **2. Evaluación de Reglas** | 1. Valida solvencia financiera en `cuotas_mantenimiento` (¿Saldo vencido == 0?). <br>2. Valida disponibilidad en `reservas` para ese horario (`SELECT ... FOR UPDATE`). <br>3. Valida límites de reservas mensuales del residente. |
| **3. Decisión** | ¿Cumple todas las condiciones? <br>- Sí $\rightarrow$ Aprueba y bloquea el horario. <br>- No (Deudor) $\rightarrow$ Rechaza por motivo `"DEUDA_PENDIENTE"`. <br>- No (Ocupado) $\rightarrow$ Rechaza por motivo `"HORARIO_NO_DISPONIBLE"`. |
| **4. Acción** | Si aprueba: <br>1. Crea fila en tabla `reservas` con estado `CONFIRMADA`. <br>2. Emite `ReservaConfirmadaEvent`. <br>3. Genera cargo de limpieza en estado de cuenta si el área tiene tarifa. |
| **5. Verificación** | Confirma que el calendario refleja el bloqueo y dispara a PROC-03 (Alejandro) el envío del comprobante de reserva con las reglas del espacio. |

---

## 6. Máquina de Estados de la Reserva

```
  [ SOLICITADA ]
        │
   (Validación de Solvencia y Horario)
        │
   ┌────┴──────────────────────────┐
   ▼                               ▼
[ CONFIRMADA ]                [ RECHAZADA ]
   │                           - Por Mora
   ├──────────────────┐        - Por Conflicto Horario
   ▼                  ▼
[ COMPLETADA ]   [ CANCELADA ]
 (Uso efectivo)   (Por residente / fuerza mayor)
```

---

## 7. Intervención Humana y Excepciones
- **Reserva de Emergencia o Bloqueo por Mantenimiento:** La Junta Directiva puede bloquear preventivamente un área común (ej. fumigación o reparación de parrilla). Junta revisa las reservas confirmadas solapadas y confirma el cierre programado o inmediato. Si el conjunto cambia, el sistema devuelve una vista actualizada para confirmar de nuevo. En una sola transacción registra el bloqueo, cancela los turnos con las reglas de CON-46, registra la auditoría y encola un aviso de mantenimiento por reserva para que el titular elija otro turno.
- **Excepción Especial de Junta:** El Administrador puede autorizar manualmente una reserva extraordinaria aprobada por la directiva incluso si existe un acuerdo de pago diferido.

---

## 8. Registro de Auditoría
Campos mínimos registrados en `auditoria_logs`:
- `departamento_id`: Departamento solicitante.
- `timestamp`: UTC.
- `accion_ejecutada`: `"SOLICITUD_RESERVA_AREA"` o `"CANCELACION_RESERVA"`.
- `motivo`: `"Reserva de Parrilla 1 aprobada - Residente al día"` / `"Rechazada por mora activa"`.
- `resultado`: `"CONFIRMADA"` o `"RECHAZADA"`.
- `estado_anterior`: `{"area_id": "parrilla-01", "estado_slot": "LIBRE"}`.
- `estado_posterior`: `{"reserva_id": "uuid", "estado_slot": "RESERVADO"}`.

---

## 9. Escenarios de Aceptación (BDD)
```gherkin
Escenario: Rechazo automático de reserva por cuota en mora
  Dado que el departamento 201 tiene una cuota vencida de S/ 170.00 en estado "EN_MORA"
  Cuando el residente del departamento 201 intenta reservar la "Zona de Parrillas" para el próximo sábado
  Entonces el sistema rechaza la solicitud de forma inmediata
  Y muestra el mensaje "No es posible reservar: Su departamento mantiene cuotas vencidas pendientes"
  Y no altera el calendario de disponibilidad del área común.
```
# Persistencia CON-73

La transacción y adopción de históricos se rigen por
[persistencia Sprint 2](../02-domains/04-reservas/persistencia-sprint-2.md).
Crear/cancelar conservan auditoría y outbox atómicos con la solvencia de CON-42.
# Consolidación CON-80 — 18/11/2026

SQL es la única fuente de reservas en creación, historial, disponibilidad y
cancelación. No se combina ni se adopta estado desde memoria del proceso.
Se conserva el orden de locks condominio → departamento → área → reserva,
la solvencia SQL y la transacción de reserva/auditoría/outbox.
La cancelación conserva su resultado repetible y el ajuste financiero existente.
Si falta una tabla requerida o falla SQL se responde 503: nunca lista/calendario
vacío ni confirmación simulada. Datos antiguos que solo existan en un proceso
requieren reconciliación explícita antes de apagarlo; esta entrega no los importa.
# Bloqueos preventivos — 18/11/2026

Junta/SuperAdmin crea y levanta bloqueos futuros, Auditor consulta. Intervalos
con zona explícita se conservan UTC, [inicio, fin); el motivo obligatorio queda
en auditoría. No se borra el bloqueo al levantarlo. Se usan locks de condominio
y área compartidos con creación de reservas. Si hay reservas confirmadas afectadas
se rechaza con 409: no se cancelan ni devuelven importes automáticamente.
La reprogramación y aviso a afectados sigue pendiente del flujo/proveedor.

## Cobro de reservas desde Pagos — 02/12/2026

Corrección de experiencia/cobertura: confirmar limpia área, fecha y horas del
formulario sin reiniciar la unidad. Un comprobante EN_REVISION/OBSERVADO bloquea
otro reporte para esas reservas en todos los canales; errores conservan datos.
Ver [contrato vigente](../05-api/pagos-proteccion-y-checkout.md).

La tarifa fotografiada al reservar aparece en Pagos como obligación de la unidad.
Áreas gratuitas no generan cobro. Una reserva CONFIRMADA o COMPLETADA puede
pagarse mediante reporte manual o pasarela simulada, siempre con aprobación Junta.
El productor financiero crea `CobroReserva` solo al aprobar, con monto íntegro de
la tarifa, `monto_compensado=0.00` y `reembolsable=true`. Un comprobante puede
cancelar varias reservas, pero cada reserva tiene como máximo un cobro.

Se conserva el lock financiero condominio → departamento antes de bloquear
reservas ordenadas por UUID; cancelación y aprobación se serializan con ese lock.
Una reserva cancelada antes de aprobar ya no admite cobro. Cancelar una reserva
pagada usa el ajuste existente: PENDIENTE por monto menos compensado, sin
transferencia ni devolución ficticia. Solo un asiento compensatorio confirmado
puede declarar APLICADO. Cancelar sin cobro devuelve NO_APLICA.
Las tarifas pendientes no participan en la deuda vencida que bloquea reservas.
