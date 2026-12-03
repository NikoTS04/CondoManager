# REQ-14 — Dashboard en Resumen

Rama: `feat/PROC-08-dashboard-resumen`.

- Selector de mes Lima y actualización de datos. Recaudación, egresos, flujo y
  caja al corte, distinguidos de deuda, morosidad y reserva manual actuales.
- Totales globales de comprobantes pendientes/observados y unidades activas con
  deuda vencida (sin duplicar una unidad con varias cuotas).
- Presupuesto y emisión del mes consultados desde SQL, aunque el usuario no haya
  visitado esos módulos; el acceso a Presupuesto conserva el mes seleccionado.
- Último cierre con estado y publicación. Accesos a gestión sin nuevas mutaciones.
- Carga independiente de la bandeja paginada de conciliación; error/reintento sin
  mostrar cifras simuladas o de otro contexto.
- Usa los tokens y componentes actuales; sin gráficos ni tendencias ficticias.

No requiere migración nueva; presupone el esquema existente hasta 0043.
No desplegado ni probado contra producción.

## Verificación

- Reejecución focalizada de reportes/reserva/dashboard: 55 pruebas aprobadas.
- Navegador: seis recorridos aprobados (tres roles × dos tamaños).
- Suite general PostgreSQL: 1266 pruebas aprobadas (`pytest -q -n 4`).

- Integración PostgreSQL real: contrato, permisos, aislamiento, más de 25 pendientes,
  presupuesto/emisión/publicación y consultas sin auditoría/mutaciones.
- Chromium sobre build Next.js, API interceptada: Junta, Auditor y Superadmin,
  1440/390 px; periodo, errores/reintento, independencia de conciliación, acceso
  a presupuesto con el mes seleccionado y ausencia de escrituras.
- Capturas revisadas en `/tmp/opencode/dashboard-ADMIN_JUNTA-1440.png` y
  `/tmp/opencode/dashboard-ADMIN_JUNTA-390.png`.
- TypeScript, ESLint, build, Ruff de cambios, SDD y `git diff --check`.
