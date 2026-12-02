# REP-03 / REP-04 — Cierre mensual y balance PDF

Característica: Cierre mensual operativo

  Escenario: Cerrar un periodo sin diferencias
    Dado un condominio con ingresos aprobados, egresos confirmados y cuotas pendientes
    Cuando Tesorería ejecuta el cierre de un mes terminado
    Entonces el periodo queda CERRADO
    Y se guarda un snapshot con ingresos, egresos, caja, recaudación y cuentas por cobrar
    Y los importes del snapshot son cadenas decimales, sin float
    Y se registra CIERRE_MENSUAL_CERRADO con los siete campos de auditoría

  Escenario: Un comprobante pendiente impide publicar
    Dado un comprobante EN_REVISION con fecha bancaria dentro del periodo o anterior
    Cuando se ejecuta el cierre
    Entonces el periodo queda EN_REVISION
    Y la diferencia identifica el comprobante y su importe
    Y no se puede descargar el balance PDF

  Escenario: Caja negativa impide publicar
    Dado un condominio cuya caja interna queda con saldo negativo al corte
    Cuando se ejecuta el cierre
    Entonces el periodo queda EN_REVISION con la cuenta afectada

  Escenario: Reintento de un periodo en revisión
    Dado un cierre EN_REVISION
    Cuando Tesorería lo ejecuta de nuevo
    Entonces se recalcula el mismo registro
    Y no se duplica la fila por condominio y periodo
    Y puede pasar a CERRADO si las diferencias se resolvieron

  Escenario: Un periodo cerrado es inmutable
    Dado un cierre CERRADO
    Cuando se intenta ejecutar nuevamente o modificar su snapshot
    Entonces la API responde conflicto
    Y la base de datos rechaza UPDATE o DELETE sobre la fila cerrada

  Escenario: Autorización del cierre
    Dado un usuario con rol RESIDENTE
    Cuando intenta consultar o ejecutar el cierre
    Entonces recibe 403
    Y un AUDITOR puede consultar y descargar, pero no ejecutar
    Y ADMIN_JUNTA solo opera en su condominio

Característica: Balance mensual en PDF

  Escenario: Reverso de un pago de un periodo anterior
    Dado un pago ejecutado en un mes anterior
    Cuando su reverso se registra dentro del mes que se cierra
    Entonces el egreso neto del mes puede ser negativo sin alterar el cierre anterior

  Escenario: Dos cierres concurrentes del mismo periodo
    Cuando dos solicitudes intentan cerrar simultáneamente el mismo periodo
    Entonces solo una publica el snapshot
    Y la otra recibe conflicto sin duplicar el registro ni la auditoría

  Escenario: No mezclar monedas
    Dada una cuenta con movimientos hasta el corte en una moneda distinta del condominio
    Cuando se ejecuta el cierre
    Entonces queda EN_REVISION con MONEDA_NO_COMPATIBLE sin sumar monedas distintas

  Escenario: Una cobranza posterior no reduce la deuda al corte
    Dada una cuota emitida en enero y pagada por una operación bancaria de febrero
    Cuando se ejecuta el cierre de enero
    Entonces la cuota sigue pendiente en enero aunque su saldo actual esté pagado
    Y no se incluyen los devengos diarios posteriores a enero

  Escenario: Generar el balance de un cierre cerrado
    Dado un cierre CERRADO con snapshot y hash válido
    Cuando la Junta descarga el balance
    Entonces recibe un PDF llamado Balance_Mensual_[Periodo].pdf
    Y el documento identifica condominio, periodo, fecha de cierre y fecha de generación
    Y los totales coinciden con el snapshot

  Escenario: El balance no se genera desde datos vivos
    Dado un cierre CERRADO
    Cuando se registra un nuevo pago con fecha posterior al corte
    Entonces el PDF y la consulta del cierre conservan los importes del snapshot

  Escenario: Snapshot alterado
    Dado un cierre cuyo contenido no coincide con su hash
    Cuando se consulta o descarga
    Entonces la API responde CIERRE_ALTERADO y no entrega importes inconsistentes
