# Fondo de reserva manual

Característica: Reserva demostrativa independiente
  Escenario: Apertura y movimientos
    Dada una apertura declarada de 100.00
    Cuando la Junta aporta 20.10 y usa 50.00
    Entonces el saldo es 70.10 sin alterar caja ni moras
    Y existe auditoría por cada movimiento

  Escenario: Seguridad e idempotencia
    Cuando se repite una clave con la misma entrada
    Entonces se devuelve el mismo movimiento sin duplicar auditoría
    Y un auditor o residente no puede escribir
    Y un actor de otro condominio no accede al historial

  Escenario: Reverso y saldo histórico
    Dado un aporte ya utilizado
    Cuando se intenta revertirlo dejando saldo negativo o usar saldo insuficiente
    Entonces se rechaza sin efectos, incluso con fechas retroactivas
    Y un reverso válido compensa el original una sola vez

  Escenario: Cierre congelado
    Dado un cierre cerrado con reserva al corte
    Cuando se registran nuevos movimientos
    Entonces su snapshot y PDF conservan el saldo original
    Y los balances anteriores sin reserva siguen siendo válidos
