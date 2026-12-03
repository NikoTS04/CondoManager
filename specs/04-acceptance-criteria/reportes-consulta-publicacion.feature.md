# REP-01/02/05

Característica: Consulta y publicación financiera
  Escenario: Filtros y paginación de deuda
    Dadas cuotas de dos edificios, periodos y condominios
    Cuando la Junta filtra morosidad y pagina
    Entonces solo ve su contexto y los totales incluyen todas las filas filtradas
    Y no se modifica deuda ni se genera mora

  Escenario: Indicadores reales
    Dados pagos aprobados y pendientes, egresos y reversos
    Cuando se consultan indicadores de un mes
    Entonces solo los aprobados alimentan ingresos y no se mezclan monedas
    Y un denominador cero devuelve porcentaje nulo
    Y no se presenta el fondo de moras como fondo de reserva

  Escenario: Publicación autorizada e idempotente
    Dado un cierre cerrado
    Cuando la Junta publica dos veces
    Entonces hay una publicación y un evento de auditoría
    Y el snapshot no cambia
    Y un auditor no puede publicar ni un cierre en revisión puede publicarse

  Escenario: Privacidad del balance público
    Dado un propietario activo del condominio
    Cuando descarga un balance publicado
    Entonces recibe solo agregados sin deudas por unidad ni referencias bancarias
    Y no puede descargar el PDF administrativo
    Y un inquilino o propietario de otro condominio no puede descargarlo
