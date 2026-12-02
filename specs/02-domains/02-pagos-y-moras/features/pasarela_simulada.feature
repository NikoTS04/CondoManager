# language: es
Característica: Pasarela simulada con conciliación y cobros de reservas
  Escenario: Reporte simulado no acredita un cobro y aprobación es repetible
    Dado dos reservas pagables de mi unidad
    Cuando reporto un pago simulado por Yape dos veces
    Entonces recibo el mismo comprobante en revisión con plantilla privada
    Y las reservas siguen pendientes de pago
    Cuando Junta aprueba el comprobante dos veces
    Entonces existen dos cobros sin crédito ni imputación de cuotas
    Cuando cancelo una reserva pagada dos veces
    Entonces el ajuste pendiente conserva el importe del cobro original
