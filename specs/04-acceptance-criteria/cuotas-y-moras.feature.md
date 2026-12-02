# Criterios de Aceptación: Cuotas, Pagos y Moras (BDD / Gherkin)

Incremento 02/12/2026: Pagos ofrece cuotas, conceptos de incidencias y reservas,
con métodos manual/simulado según [BDD](pasarela-simulada-y-reservas.feature.md).

## Portal residente — pagos por selección

```gherkin
Escenario: Pago completo o en partes sin escribir importe
  Dado cuotas pagables y cargos de incidencias de mi unidad
  Cuando selecciono pago completo o algunas obligaciones de un grupo
  Entonces el importe es la suma exacta de la selección y no es editable
  Y veo los importes persistidos de ambos grupos
  Y cada comprobante cubre un solo grupo
  Y seleccionar cuotas no cambia la prelación al aprobar

Escenario: Error y cambio de unidad
  Dado una consulta pendiente o fallida
  Entonces no se habilita un envío con un saldo estimado o falso cero
  Cuando cambio de unidad
  Entonces se descartan selección, confirmación y respuestas tardías anteriores
```

Ampliación objetivo pendiente de implementación y automatización:
[prorrateo y mora diaria](prorrateo-mora-reportes.feature.md). Los escenarios de
integración enlazados al final mantienen su contrato histórico hasta la adopción.

## Característica: Emisión, Conciliación y Aplicación Automática de Moras

### Escenario 1: Generación mensual de cuotas con alícuotas
```gherkin
Dado que el edificio "Torre A" tiene un presupuesto mensual de mantenimiento de S/ 15,000.00
Y el departamento 101 tiene un coeficiente de participación del 1.20%
Cuando el sistema ejecuta el proceso programado el día 1 del mes a las 00:00 horas
Entonces se genera una cuota ordinaria para el departamento 101 por un importe de S/ 180.00
Y la cuota queda registrada en estado "PENDIENTE"
Y la fecha de vencimiento se fija para el día 10 del mes a las 23:59:59 de Lima.
```

### Escenario 2: Aplicación de mora tras vencer periodo de gracia sin pago
```gherkin
Dado que el departamento 202 tiene una cuota de S/ 180.00 con vencimiento el día 10
Y la cuota conserva gracia 0 y mora diaria de S/ 1.00
Y el residente del departamento 202 no ha reportado ningún comprobante de pago
Cuando el motor procesa el día 11 en hora de Lima
Entonces el estado de la cuota cambia a "EN_MORA"
Y se agrega un cargo por mora de S/ 1.00 a la cuenta del departamento 202
Y el total de la deuda exigible pasa a ser de S/ 181.00
Y se registra el evento en la bitácora de auditoría inmutable con los 7 campos obligatorios.
```

### Escenario 3: Postergación de mora si existe comprobante reportado pendiente de revisión
```gherkin
Dado que el departamento 305 tiene una cuota vencida el día 10 sin gracia
Y el residente reportó un comprobante de pago el día 10 a las 18:00 (en estado "EN_REVISION")
Cuando el evaluador de moras corre el día 11 a las 00:05 en Lima
Entonces el sistema detecta el comprobante pendiente de conciliar
Y pospone la aplicación de la penalidad por 24 horas para permitir la revisión del administrador
Y la pausa no condona días ni se renueva indefinidamente al reprocesar
Y al aprobar se usa la fecha bancaria validada y al rechazar se recuperan días exigibles
Y notifica a la junta directiva que existe un comprobante pendiente de validación para evitar moras injustificadas.
```

### Escenario 4: Conciliación de pago con excedente (Saldo a Favor)
```gherkin
Dado que el departamento 401 tiene una cuota pendiente de S/ 150.00
Cuando el residente reporta un pago por S/ 200.00 y la junta directiva lo aprueba
Entonces la cuota de S/ 150.00 cambia al estado "PAGADA"
Y el remanente de S/ 50.00 se abona automáticamente como "saldo_a_favor" del departamento 401
Y dicho saldo queda disponible para descontarse en la emisión del próximo mes.
```
# Aceptación de emisión persistente CON-11

Los escenarios ejecutables del lote persistente se encuentran en
[`emision.feature`](../02-domains/01-cuotas/features/emision.feature), enlazados a
`src/tests/bdd/test_emision_bdd.py`. Cubren presupuesto aprobado, cuotas activas,
amortización de crédito, cierre contable, idempotencia y reversión completa.
Las pruebas de integración añaden concurrencia API/worker, autorización y outbox.
# Integración Sprint 2 — CON-22 y CON-70

Los escenarios ejecutables de reporte local, revisión e idempotencia están en
`specs/02-domains/02-pagos-y-moras/features/sprint_2_anderson.feature`.
Se verifican con PostgreSQL, archivos temporales reales y nuevas sesiones.
# Consolidación de bandeja — 18/11/2026

Escenario: filtros combinados y paginación autorizada
  Dado un actor con acceso vigente al condominio
  Cuando consulta comprobantes por fecha bancaria, departamento, banco y estado
  Entonces recibe solo los coincidentes, en orden estable, dentro del límite solicitado
  Y no recibe unidades sin vínculo ni registros de otro condominio
  Y la lectura no modifica las operaciones financieras

Escenario: parámetros inválidos
  Cuando se consulta un rango invertido, estado desconocido o paginación inválida
  Entonces la API responde 422 sin consultar ni modificar comprobantes
# Retirada de ruta manual

Escenario: evaluación manual deprecada
  Dado un administrador con contexto autorizado
  Cuando llama POST /moras/evaluar
  Entonces recibe 410 EVALUACION_MANUAL_RETIRADA sin alterar saldos ni eventos
  Y un residente, auditor o actor de otro condominio sigue recibiendo 403
