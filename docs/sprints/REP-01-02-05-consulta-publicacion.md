# REP-01/02/05 — Consulta financiera y publicación

Rama: `feat/PROC-08-indicadores-morosidad-publicacion`.

## Entrega

- Junta → Reportes: indicadores por periodo y deuda actual filtrada por
  periodo de emisión, edificio y estado. Paginación con totales globales;
  desglose de capital/mora, sin ejecutar recargos ni modificar saldos.
- Junta → Reportes → Publicar resumen: publicación explícita, idempotente
  y auditada de un cierre CERRADO.
- Propietario → Resumen → Balances publicados: PDF agregado sin deudas
  individuales, proveedores ni referencias bancarias. Inquilinos excluidos;
  propiedad activa comprobada en PostgreSQL para el condominio solicitado.
- El auditor consulta detalles administrativos y versiones publicadas.
- Decisión del usuario: fondo de reserva «sin datos» hasta existir ledger
  propio; no equivale al fondo de moras disponible.

## Migración

`20261212_0042_publicaciones_balance` crea únicamente la publicación separada
del cierre inmutable. Se validó `alembic upgrade head` desde una base vacía
PostgreSQL 16 local. **No aplicada a producción en esta entrega.**

## Verificación

- Suite general PostgreSQL: `1249 passed` (`pytest -q -n 4`).
- Reejecución final de reportes, incluidos componentes de deuda: `43 passed`.

- Pruebas de contrato, permisos, aislamiento, paginación, concurrencia,
  idempotencia, rollback de auditoría, componentes monetarios y privacidad PDF.
- TypeScript, ESLint y build de Next.js.
- Ruff en archivos modificados, verificador SDD y `git diff --check`.
- Sin prueba de navegador: Playwright no está instalado en el entorno.
