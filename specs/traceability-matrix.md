# Matriz de Trazabilidad Integral (Traceability Matrix)

CON-80/81: ver la [trazabilidad canónica de persistencia y ambiente](00-core/traceability-matrix.md#persistencia-y-ambiente-sprint-3--nicolás)
y la [entrega con límites operativos](../docs/sprints/CON-80-81.md).

CON-7/76: ver la [trazabilidad canónica de identidad Sprint 3](00-core/traceability-matrix.md#identidad-y-cambios-de-acceso-sprint-3--jerson)
y su [contrato](02-domains/05-usuarios-rbac/invitacion-y-relevo.md). Correo real y
aceptación del equipo se acreditan separadamente de las pruebas locales.

CON-25/26/27/28: ver la [trazabilidad canónica de pagos Sprint 3](00-core/traceability-matrix.md#consolidación-de-pagos-sprint-3--anderson)
y su [contrato compatible](05-api/pagos-sprint-3.md). La verificación local no
declara integradas las dependencias de correo real ni cambia estados de Jira.

Ampliación financiera 2026-10-24: ver [matriz canónica](00-core/traceability-matrix.md#extensión-financiera-implementada-00180020)
y [dominio de prorrateo/mora diaria](02-domains/01-cuotas/prorrateo-y-mora-diaria.md).
Incluye FIN-PRORRATEO, FIN-MORA-DIARIA, FIN-FONDOS-MORA y FIN-REPORTE:
implementados en entregas 0018–0020, con pruebas unitarias/SQL. La automatización
del feature documental completo sigue diferenciada de esas pruebas.
Ver [inventario vigente](../docs/sprints/ESTADO-ACTUAL.md); las filas de egresos,
tickets y balances son trazabilidad objetivo, no implementación acreditada.

Esta matriz garantiza la cobertura total del ciclo de vida del software en **CondoManager**, vinculando cada requerimiento de negocio y directiva de automatización con su especificación técnica, modelo de datos, contrato API, criterios de prueba BDD, módulo de código fuente y responsable del equipo.

---

## Matriz de Trazabilidad de Extremo a Extremo (End-to-End)

| ID Req. Negocio | Funcionalidad / Directiva de Automatización | Especificación SDD | Modelo de Datos | Contrato API | Criterio BDD | Módulo en `src/` | Responsable |
| :---: | :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| **REQ-00 / CON-2** | Configuración inicial y aislamiento de condominios | `proc-05-gestion-usuarios.md`, `02-domains/05-usuarios-rbac/spec.md` | `condominios` | `POST /api/v1/condominios`, `GET /api/v1/condominios/{condominio_id}` | `02-domains/05-usuarios-rbac/features/condominios.feature` | `src/modules/condominios/` | **Gerardo** |
| **CUE-01 / CON-9** | Registro, modificación, aprobación y consulta del presupuesto mensual | `02-domains/01-cuotas/spec.md`, `proc-01-cuotas-mantenimiento.md` | `presupuestos_mensuales`, `auditoria_logs` | `POST /api/v1/presupuestos`, `PUT /api/v1/presupuestos/{id}`, `POST /api/v1/presupuestos/{id}/aprobar`, `GET /api/v1/condominios/{condominio_id}/presupuestos/{periodo}` | `02-domains/01-cuotas/features/cuotas.feature` | `src/modules/cuotas/presupuestos/` | **Gerardo** |
| **REQ-01** | Emisión mensual de cuotas, alícuotas y estados | `proc-01-cuotas-mantenimiento.md` | `cuotas_mantenimiento` | `POST /api/v1/cuotas/emitir` | `cuotas-y-moras.feature.md` (Esc. 1) | `src/modules/cuotas/` | **Anderson** |
| **REQ-02** | Reporte de comprobante de pago (Yape/CCI) | `proc-02-pagos-y-morosidad.md` | `comprobantes_pago` | `POST /api/v1/pagos/reportar` | `cuotas-y-moras.feature.md` (Esc. 3) | `src/modules/pagos/` | **Tarqui** |
| **REQ-03** | Bandeja de conciliación y validación de pagos | `proc-02-pagos-y-morosidad.md` | `imputaciones_pago` | `POST /api/v1/pagos/{id}/conciliar`| `cuotas-y-moras.feature.md` (Esc. 4) | `src/modules/pagos/` | **Tarqui** |
| **REQ-04** | Motor automático de mora y corte tras gracia | `proc-02-pagos-y-morosidad.md` | `cuotas_mantenimiento` | `POST /api/v1/moras/evaluar` (Cron) | `cuotas-y-moras.feature.md` (Esc. 2) | `src/modules/pagos/` | **Tarqui** |
| **REQ-05** | Notificaciones automáticas de cuotas y vencimiento | `proc-03-notificaciones.md` | `notificaciones_logs` | `POST /api/v1/notificaciones/despachar` | `notificaciones.feature.md` (Esc. 1) | `src/modules/notificaciones/`| **Alejandro** |
| **REQ-06** | Confirmación de pago y reintentos ante fallos | `proc-03-notificaciones.md` | `notificaciones_logs` | Worker asíncrono (Event-Driven) | `notificaciones.feature.md` (Esc. 2, 3) | `src/modules/notificaciones/`| **Alejandro** |
| **REQ-06b / CON-37** | Alertas administrativas por fallo permanente y su atención | `delivery-policy.md` (dominio 03) | `GET /api/v1/notificaciones/alertas`, `POST .../alertas/{id}/atender` | `src/tests/integration/test_alertas_notificaciones_db.py` | `src/modules/notificaciones/`, `docs/sprints/CON-32-34-36-37-notificaciones.md` | **Alejandro** |
| **REQ-07** | Catálogo y calendario de áreas comunes | `proc-04-reservas-areas-comunes.md` | `areas_comunes`, `reservas` | `GET /api/v1/areas` | `reservas-areas.feature.md` (Esc. 2) | `src/modules/reservas/` | **Brandon** |
| **REQ-08** | Bloqueo automático de reserva por deuda en mora | `proc-04-reservas-areas-comunes.md` | `reservas`, `cuotas_mantenimiento`| `POST /api/v1/reservas` | `reservas-areas.feature.md` (Esc. 1) | `src/modules/reservas/` | **Brandon** |
| **REQ-09** | Concurrencia y prevención de doble reserva | `proc-04-reservas-areas-comunes.md` | Bloqueo pesimista en DB | `POST /api/v1/reservas` | `reservas-areas.feature.md` (Esc. 4) | `src/modules/reservas/` | **Brandon** |
| **REQ-10** | Directorio y perfiles de usuarios (Admin/Residente) | `proc-05-gestion-usuarios.md` | `usuarios`, `usuario_departamentos`| `POST /api/v1/usuarios` | Manual / Unit test | `src/modules/usuarios/` | **Junta** |
| **REQ-11** | Clasificación de egresos y facturas | `proc-06-egresos-y-proveedores.md` | `gastos_egresos`, `proveedores` | `POST /api/v1/egresos` | Manual / Unit test | `src/modules/egresos/` | **Tesorería** |
| **REQ-12** | Repositorio de contratos y alertas a 30/60 días | `proc-06-egresos-y-proveedores.md` | `contratos_proveedor` | Cron Job diario | Unit test | `src/modules/egresos/` | **Tesorería** |
| **REQ-13** | Mesa de ayuda y tickets de infraestructura | `proc-07-tickets-incidencias.md` | `tickets_incidencias` | `POST /api/v1/tickets` | Manual / Unit test | `src/modules/tickets/` | **Mantenimiento** |
| **REQ-14** | Dashboard de KPIs financieros y balance en PDF | `proc-08-reportes-kpis.md` | Agregados SQL y cierres inmutables | `GET /api/v1/condominios/{cid}/reportes/resumen`; `GET .../cierres/{periodo}/balance.pdf` | `test_dashboard_resumen_db.py`, `test_reportes.py`, `frontend/e2e/dashboard_resumen.py` | `src/modules/reportes/` | **Junta** |
| **REQ-15** | Bitácora inmutable de auditoría (7 campos) | `audit-and-traceability.md` | `auditoria_logs` | Middleware / Hook de auditoría | Test de integridad SHA-256 | `src/core/audit.py` | **Core** |
