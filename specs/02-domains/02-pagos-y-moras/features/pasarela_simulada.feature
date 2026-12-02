# language: es
Característica: Pasarela simulada con conciliación automática y cobros de reservas
  Escenario: Pago por pasarela se confirma automáticamente y es repetible
    Dado dos reservas pagables de mi unidad
    Cuando reporto un pago simulado por Yape dos veces
    Entonces recibo el mismo comprobante aprobado automáticamente con plantilla privada
    Y existen dos cobros sin crédito ni imputación de cuotas
    Cuando cancelo una reserva pagada dos veces
    Entonces el ajuste pendiente conserva el importe del cobro original
