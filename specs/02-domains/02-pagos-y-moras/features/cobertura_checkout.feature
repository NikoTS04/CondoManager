# language: es
Característica: Cobertura pendiente compartida entre métodos de pago
  Escenario: Un reporte de mantenimiento bloquea otro método hasta decisión de Junta
    Dado una unidad con cuota pendiente y un pago reportado
    Cuando intenta pagar la misma deuda por otro canal en línea
    Entonces el nuevo pago se bloquea sin crear otro comprobante
    Cuando Junta rechaza el reporte pendiente
    Entonces puede registrar un checkout con operación numérica e intento repetible
