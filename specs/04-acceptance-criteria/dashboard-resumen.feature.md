# REQ-14 / REP-01

Característica: Dashboard Resumen
  Escenario: Visión financiera sin abrir otros módulos
    Cuando la Junta abre Resumen y selecciona un mes
    Entonces ve indicadores con el periodo y fecha de actualización
    Y ve el presupuesto y lote de ese periodo sin visitar Presupuesto primero
    Y los saldos actuales se distinguen de los flujos al corte

  Escenario: Contadores globales
    Dados más de 25 comprobantes pendientes y múltiples cuotas de una unidad
    Cuando consulta Resumen
    Entonces se cuentan todos los comprobantes y solo una vez cada unidad deudora
    Y no se mezclan condominios

  Escenario: Errores, contexto y permisos
    Dado un error de la bandeja de conciliación
    Cuando la Junta visita Resumen
    Entonces el dashboard puede cargar independientemente
    Y un residente o contexto ajeno no obtiene información
    Y se puede reintentar un fallo sin mostrar importes inventados
