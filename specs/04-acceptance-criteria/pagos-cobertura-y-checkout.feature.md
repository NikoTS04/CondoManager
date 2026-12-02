# Criterios de aceptación: cobertura, checkout y borradores

```gherkin
Escenario: Mantenimiento con un pago en revisión
  Dado una unidad con comprobante de mantenimiento EN_REVISION
  Cuando intenta reportar o pagar en línea por cualquier canal
  Entonces se bloquea el nuevo reporte de mantenimiento
  Y se muestra Esperando aprobación de Junta y el comprobante correspondiente

Escenario: Dos reservas distintas de igual monto
  Dado una reserva cubierta por un reporte pendiente y otra de igual tarifa sin reporte
  Cuando selecciona la segunda reserva
  Entonces puede pagarla sin volver a pagar la primera

Escenario: Observación y rechazo
  Dado un comprobante pendiente
  Cuando Junta lo observa
  Entonces conserva cobertura y permite subsanar el mismo comprobante
  Cuando Junta rechaza un comprobante pendiente
  Entonces libera su cobertura para un reporte corregido

Escenario: Reintento y concurrencia
  Dado dos solicitudes para una misma obligación desde distintos métodos
  Cuando llegan concurrentemente
  Entonces solo una crea comprobante, evidencia y cobertura
  Y repetir su Idempotency-Key conserva operación y resultado

Escenario: Formatos de operación sin perder ceros
  Dado Yape o Plin
  Cuando reporta un número distinto de ocho dígitos ASCII
  Entonces se rechaza en cliente y servidor
  Y un número válido con ceros iniciales se conserva completo

Escenario: Formularios y modal
  Dado un formulario completado
  Cuando se confirma la reserva o el reporte
  Entonces se limpia el borrador conservando la unidad y mostrando el resultado aparte
  Y Pagar en línea muestra su resumen y resultado en una única ventana accesible
  Pero si falla la operación conserva los datos y la clave de reintento
```

Matriz de aceptación: ambos métodos × seis canales × tres grupos de obligaciones;
doble clic, cambio de unidad, respuesta perdida, aprobación/observación/rechazo,
saldo parcial, dos dispositivos y fechas/longitudes/ceros. Fuente ejecutable:
`specs/02-domains/02-pagos-y-moras/features/cobertura_checkout.feature`.
