Feature: Incidencias de torre y condominio sin reportes repetidos accidentales

  Scenario: Confirmar un posible duplicado general conservando privacidad
    Given un reporte abierto para todo el condominio
    When otro residente intenta reportar la misma categoría en su torre
    Then recibe un aviso de posible duplicado sin descripción privada
    When confirma que desea reportar de todas formas
    Then se registra una sola vez y el reintento devuelve el mismo ID
