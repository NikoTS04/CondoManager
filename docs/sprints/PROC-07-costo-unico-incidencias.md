# PROC-07 — Asignación con costo único y resolución con reparto

Rama: `feat/PROC-07-costo-unico-incidencias`, desde `develop`.

## Flujo vigente

1. **Asignar:** responsable, plazo, repuesto/material, monto del repuesto y monto
   de mano de obra. Ambos importes admiten cero; el servidor calcula su suma.
   Una sola evidencia JPEG/PNG opcional, hasta 3 MiB. El costo no genera deuda.
2. **Resolver:** descripción obligatoria y una evidencia opcional. No se aceptan
   nuevos repuestos ni importes. Con costo positivo pendiente se elige partes
   iguales o alícuota, se previsualiza y se confirma **Resolver y generar cargos**.
3. **Repartir:** el servidor incluye departamentos activos de la torre del reporte
   o de todo el condominio según su alcance. La suma exacta de cargos coincide
   con el costo único, con distribución determinista de centavos.

La resolución, sus cargos y las auditorías se guardan en una transacción. Una
vista previa obsoleta o un fallo de escritura no deja cambios parciales. El
portal no presenta el formulario de avances repetitivos. Reasignar conserva el
costo; reabrir y resolver nuevamente conserva el reparto sin volver a cobrar.
El total cero permite resolver sin cargos.

## Históricos y persistencia

- Migración aditiva `20261207_0037`, sobre `20261206_0036`: añade el desglose
  decimal y la idempotencia de resoluciones a `incidencias_actualizaciones`.
  Un índice parcial único impide dos costos únicos para el mismo ticket, y una
  restricción exige que total = repuesto + mano de obra.
- No se recalifican ni se suman costos anteriores en la migración.
- Históricos abiertos sin cargos muestran un formulario para confirmar
  explícitamente su costo único. Los antecedentes se conservan.
- Históricos con cargos publicados conservan sus repartos; se resuelven sin
  crear otros ni permitir una regularización que vuelva a cobrar.
- Los sustentos del costo son privados para Junta y Auditor. Los residentes
  conservan acceso únicamente a sus actualizaciones públicas y sus cargos.
- Las rutas históricas de reparto independiente siguen disponibles para sus
  registros anteriores; no publican el costo único ni sus antecedentes sustituidos.

## Verificación local

- Suite completa con PostgreSQL efímero independiente: **1.133 pruebas aprobadas**.
- Después de los ajustes de validación JSON y cierre de archivos: **70 pruebas
  específicas aprobadas** de incidencias, asignación, resolución, cierre,
  repartos y validación decimal.
- Chromium con API interceptada: asignación 100.00 + 50.00 y resolución en
  escritorio (1280 px, alícuota) y móvil (390 px, partes iguales), sin montos en
  resolución, sin desbordamiento horizontal ni errores de JavaScript.
- `npm run lint`, TypeScript y `npm run build`: aprobados.
- `ruff check` de los archivos modificados y `git diff --check`: aprobados.
- `python scripts/verify_sdd_compliance.py`: aprobado.
- Spectral sobre el contrato principal, incluidas las nuevas rutas: sin errores.
- `ruff check .` global encuentra 30 errores previos en archivos ajenos a este
  incremento (imports y definiciones duplicadas, entre otros).

Comandos de navegador y de verificación específica:

```bash
.venv/bin/python frontend/e2e/incidencias_costo_unico.py http://localhost:3000
.venv/bin/pytest -q src/tests/integration/test_costo_unico_incidencias_db.py
```

Las pruebas SQL requieren `CON13_TEST_DATABASE_URL` apuntando a una base de
pruebas independiente. La prueba Chromium intercepta la API y no crea cargos
en la base de la aplicación.
