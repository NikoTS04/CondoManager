# Fondo de reserva manual demostrativo

Rama: `feat/PROC-08-fondo-reserva-manual`.

- Junta → Reportes → Fondo de reserva manual: configurar apertura (incluido cero),
  registrar aporte/uso y corregir mediante reverso total.
- Sin adjuntos ni segunda aprobación. Requiere descripción y fecha válidas.
- Saldo declarado independiente de caja y moras, con auditoría y permisos.
- No permite saldo negativo por fecha, incluso con registro retroactivo.
- Clave idempotente por envío y ledger append-only protegido en PostgreSQL.
- Auditor solo lee. Propietarios reciben únicamente saldo agregado desde balances
  publicados, nunca el historial de movimientos de reserva.
- KPI muestra saldo actual; nuevos cierres/PDF congelan el saldo al corte.
  Cierres anteriores no se migran ni recalculan.

Migración: `20261213_0043_fondo_reserva`. No aplicada en producción.
Es un registro demostrativo, no una conciliación o certificación bancaria.

Verificación: 51 pruebas específicas de reportes/reserva aprobadas; TypeScript,
ESLint, build Next.js, Ruff de cambios, verificador SDD y diff sin errores.
Suite general PostgreSQL: 1258 pruebas aprobadas (`pytest -q -n 4`).
Alembic upgrade desde base vacía y downgrade/upgrade 0043 con tabla vacía
verificados en PostgreSQL 16 local aislado. Sin prueba de navegador.
