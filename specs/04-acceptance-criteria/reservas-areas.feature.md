# Criterios de Aceptación: Reservas de Áreas Comunes (BDD / Gherkin)

CON-73/74: los escenarios ejecutables de
[persistencia integrada](../02-domains/04-reservas/features/persistencia_sprint_2.feature)
comprueban sesiones independientes, rollback, diez reservas concurrentes,
deduplicación de eventos y recuperación de reintentos. Las comunicaciones con
transporte SIMULADO quedan ENVIADO; no se acredita entrega de correo externo.

## Característica: Reserva de Áreas Comunes y Control de Solvencia

CON-39: [catálogo persistente](../02-domains/04-reservas/catalogo-areas.md) y
[BDD ejecutable](../02-domains/04-reservas/features/catalogo_areas.feature).
Verificar CRUD contextual, Auditor de solo lectura, edificio exclusivo, costo
Decimal y moneda, horario/duración, no-op, rollback, adopción y reinicio. Desactivar
excluye del catálogo activo y rechaza nuevas reservas sin borrar las anteriores.

### Escenario 1: Bloqueo de reserva para departamento con deuda en mora
```gherkin
Dado que el departamento 501 tiene una deuda vencida en estado "EN_MORA"
Cuando el residente del departamento 501 intenta reservar la "Zona de Parrilla 1" para el 25 de octubre de 19:00 a 22:00
Entonces el sistema rechaza la solicitud de forma inmediata
Y retorna el mensaje de error "No es posible reservar: Su departamento mantiene cuotas vencidas pendientes"
Y el estado de la franja horaria en la parrilla permanece "DISPONIBLE" para otros vecinos.
```

### Escenario 2: Aprobación de reserva para departamento al día en sus pagos
```gherkin
Dado que el departamento 102 no tiene deudas pendientes y está al día
Y la "Sala de Eventos" se encuentra disponible el 15 de noviembre de 16:00 a 20:00
Cuando el residente del departamento 102 solicita la reserva de dicho espacio
Entonces el sistema bloquea inmediatamente el horario
Y la reserva cambia al estado "CONFIRMADA"
Y se envía un correo de confirmación con las normas de convivencia del área al residente.
```

### Escenario 3: Desbloqueo automático de reservas tras cancelar la deuda
```gherkin
Dado que el departamento 302 estaba bloqueado por mora
Cuando el tesorero aprueba en la bandeja de conciliación el pago que salda el 100% de la deuda del departamento 302
Entonces el estado financiero del departamento 302 se actualiza a "AL_DIA"
Y el residente queda automáticamente habilitado para realizar reservas de áreas comunes sin requerir llamada o intervención manual adicional.
```

### Escenario 4: Detección y prevención de colisión de horarios (Concurrencia)
```gherkin
Dado que la "Zona de Parrilla 1" está libre para el día sábado de 13:00 a 17:00
Cuando el residente del dpto 201 y el residente del dpto 304 envían la solicitud de reserva en el mismo milisegundo
Entonces el sistema otorga la reserva a la primera solicitud procesada por la transacción de base de datos
Y la segunda solicitud es rechazada de manera controlada con el mensaje "El horario seleccionado acaba de ser reservado por otro residente".
```
# Integración Sprint 2 — CON-42

Comprobar deuda SQL por departamento: EN_REVISION no desbloquea; aprobación que
extingue la mora habilita; cuotas futuras y otras unidades no bloquean. El rechazo
403 DEUDA_MORA_ACTIVA deja el horario libre y no emite confirmación. El contrato
está en `specs/02-domains/02-pagos-y-moras/sprint-2-anderson.md`.
# CON-80 — SQL como fuente única

Escenario: lectura desde otra sesión y después de reiniciar
  Dada una reserva confirmada en PostgreSQL
  Cuando otra instancia consulta historial y disponibilidad
  Entonces observa la misma reserva sin copiar estado del proceso original
  Cuando la cancela y repite la cancelación
  Entonces obtiene el mismo resultado persistido y el horario queda libre
  Y existe una sola cancelación, auditoría y evento de cancelación

Escenario: esquema incompleto o indisponible
  Cuando falla la consulta de una tabla requerida de reservas o bloqueos
  Entonces se devuelve 503 sin aparentar éxito ni calendario vacío
# Bloqueo preventivo

Escenario: mantenimiento sin reservas afectadas
  Dada una Junta autorizada y un intervalo futuro con zona y motivo
  Cuando crea un bloqueo
  Entonces el calendario lo muestra ocupado y las reservas solapadas fallan
  Cuando lo levanta
  Entonces el horario vuelve a estar disponible y se conserva auditoría

Escenario: impedir cancelaciones implícitas
  Dada una reserva confirmada en el intervalo
  Cuando Junta intenta bloquearlo
  Entonces recibe 409 sin cambiar reserva, saldo o outbox

## CON-80 — persistencia sin fuentes de memoria

```gherkin
Escenario: Dos procesos y reinicio comparten el estado de una reserva
  Dado dos procesos API independientes conectados al mismo PostgreSQL de pruebas
  Cuando ambos solicitan el mismo turno
  Entonces solo una solicitud confirma y la otra devuelve conflicto
  Y ambos consultan el mismo UUID confirmado
  Cuando el segundo proceso cancela y se inicia otro proceso
  Entonces el nuevo proceso consulta el mismo UUID cancelado
  Y puede reservar nuevamente el turno liberado

Escenario: Esquema incompleto no equivale a disponibilidad
  Dado que falta una tabla requerida de reservas o bloqueos en la base de pruebas
  Cuando se consulta el calendario o el historial afectado
  Entonces se recibe un error operativo 503 sin datos SQL internos
  Y no se devuelve un calendario libre ni se recurre a datos piloto
```

## CON-47 — Cerrar un área con reservas confirmadas

- **Dado** que un cierre afecta reservas confirmadas, **cuando** Junta lo confirma,
  **entonces** se bloquea el intervalo, se cancelan las reservas, se aplica CON-46 y
  se registra un aviso por titular con enlace a reservas. Repetir la confirmación
  devuelve el mismo bloqueo y no duplica las cancelaciones ni los avisos.
- **Dado** que las reservas afectadas cambian después de previsualizar,
  **cuando** Junta confirma, **entonces** recibe la lista actualizada y no se
  modifica el calendario hasta que confirme esa lista.
- **Dado** un cierre inmediato, **cuando** Junta lo confirma, **entonces** el
  servidor fija el inicio efectivo y distingue las reservas en curso. Auditor y
  usuarios de otro condominio no pueden consultar la vista previa ni confirmar.
# Cobros desde Pagos — incremento 02/12/2026

Los escenarios de cobro aprobado y cancelación pagada se detallan en
[pasarela simulada y reservas](pasarela-simulada-y-reservas.feature.md).
Tarifas pendientes no bloquean nuevas reservas; cancelar pagada deja ajuste
PENDIENTE sin transferencia externa y repetir no duplica ajustes.
