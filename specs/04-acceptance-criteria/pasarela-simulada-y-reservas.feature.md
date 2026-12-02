# Criterios BDD: pasarela simulada y pagos de reservas

Fuente ejecutable: `specs/02-domains/02-pagos-y-moras/features/pasarela_simulada.feature`.

```gherkin
Escenario: Dos métodos de pago
  Dado un residente con obligaciones de su unidad
  Cuando abre Pagos
  Entonces puede elegir Reportar pago o Pasarela simulada
  Y ve cuotas de mantenimiento, conceptos de incidencias y pagos de reservas
  Y el método manual exige voucher y el simulado genera la plantilla común

Escenario: Simulación confirmada automáticamente e idempotente
  Dado un pago simulado de reservas por Yape
  Cuando lo reporta y repite la misma operación
  Entonces conserva el mismo comprobante APROBADO y archivo privado generado
  Y las reservas quedan pagadas automáticamente sin requerir aprobación manual de Junta

Escenario: Aprobación repetible y cancelación de reserva pagada
  Dado un comprobante aprobado dirigido a reservas de tarifa positiva
  Cuando Junta intenta aprobarlo nuevamente y luego cancela una reserva
  Entonces cada reserva tiene un único CobroReserva
  Y la cancelación devuelve ajuste PENDIENTE por el cobro sin devolución externa
  Y repetir la cancelación conserva su resultado sin otra compensación

Escenario: Cancelación antes de aprobar
  Dado una reserva con comprobante EN_REVISION
  Cuando se cancela la reserva y se intenta aprobar el comprobante
  Entonces se rechaza con 409 sin cobros, cuotas ni crédito modificados

Escenario: Destinos protegidos y suma exacta
  Dado cargos y reservas de diferentes unidades o monedas
  Cuando intenta mezclarlos, duplicarlos o pagar un monto distinto
  Entonces se rechaza sin guardar evidencia ni cambiar saldos

Escenario: Reservas no participan en mora de cuotas
  Dado un reporte pendiente dirigido solo a reservas
  Cuando el worker reconstruye cuotas y el residente consulta estado de cuenta
  Entonces ese reporte no pausa mora ni se imputa a cuotas
  Y la solvencia depende únicamente de cuotas vencidas
```
