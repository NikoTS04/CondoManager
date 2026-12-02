# REP-03 / REP-04 — Cierre mensual y balance PDF

**Estado:** implementado en `feat/PROC-08-REP-03-04-balance-mensual`.
**Dominio:** [DOM-08](../../specs/02-domains/08-reportes-kpis/spec.md).
**Migración:** `20261211_0041_cierres_mensuales`.

## Alcance

- Cierre manual por condominio y periodo `YYYY-MM`.
- Snapshot inmutable con ingresos, egresos, caja, recaudación y cuentas por cobrar.
- `EN_REVISION` cuando hay diferencias; `CERRADO` cuando no las hay.
- PDF `Balance_Mensual_[Periodo].pdf` desde el snapshot cerrado.
- Pantalla **Reportes** en el portal de Junta.

## Reglas

- Corte en `America/Lima`, solo meses terminados.
- Ingresos: comprobantes `APROBADO` por `fecha_operacion`.
- Egresos: movimientos de caja `PAGO_EGRESO`/`REVERSO_PAGO` por `fecha_operacion`.
- Saldo: ledger interno de caja al corte; sin extracto bancario externo.
- Cuentas por cobrar: cuotas emitidas hasta el corte con saldo pendiente.
- Bloquean el cierre: comprobantes `EN_REVISION`/`OBSERVADO`, caja negativa y pago
  confirmado sin movimiento, o movimientos de caja en otra moneda.
- Un `CERRADO` no se recalcula ni se reabre.

Las cuotas excluyen los abonos y devengos diarios posteriores al corte. Los
importes legacy sin desglose fechado permanecen como base histórica; este reporte
no reconstruye movimientos inexistentes.

## Verificación

- Suite general: `1241 passed` con `pytest -q -n 4` y PostgreSQL local aislado,
  sin Supabase. Reejecución final de REP-03/REP-04: `31 passed`.
- TypeScript, ESLint y build de producción del frontend verificados.
- `verify_sdd_compliance.py`, `git diff --check` y Ruff de los archivos cambiados.
- Migración real desde una base vacía con `alembic upgrade head`: `20261211_0041`.
- No se ejecutó navegador: Playwright no está instalado en el entorno Python.
- El análisis Ruff global conserva avisos preexistentes fuera de esta historia.

## Fuera de alcance

- REP-01/REP-02 (KPIs y morosidad detallada).
- REP-05 (publicación a propietarios).
- Conciliación contra extracto bancario.
- Cierre automático por cron.
