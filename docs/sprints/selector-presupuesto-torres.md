# Prueba local: presupuestos por torre y comprobantes

Fecha: 2026-12-01. Rama: `feat/PROC-01-selector-presupuesto-torre`.

## Cambios para probar

- En Junta → Presupuesto, el selector **Torre del presupuesto** controla editor,
  fondo, reporte y exportación. La vista completa sigue disponible.
- Los nuevos gastos de una torre son `DIRECTO_EDIFICIO`; los comunes y explícitos
  se identifican como compartidos. Cambiar de torre conserva los cambios pendientes
  y guardar envía todos los ítems. Guardado y aprobación pertenecen al presupuesto
  completo del condominio/periodo.
- Una torre sin departamentos activos se advierte y no permite agregar nuevos
  gastos desde su vista. Completar su padrón en Estructura habilita el reparto.
- El texto del fondo explica qué dinero está disponible y cómo se aplica.

## Operaciones realizadas en este entorno

Estas operaciones son externas a Git: cambiar de rama no las revierte.

1. El volumen local `uploads/vouchers` pasó de `root:root` a `1000:1000`, el
   usuario del backend y worker de pagos. Se verificaron guardado binario, lectura
   y eliminación con `VoucherStorage` dentro del contenedor. Los comprobantes
   de prueba se registraron únicamente en la base local aislada de integración.
2. Se pausaron API/portal/workers para capturar `public` y los archivos locales.
   Respaldo privado: `/tmp/opencode/condomanager-selector-sqlm5nf7/`, con
   `public.dump`, `vouchers.tar.gz`, `SHA256SUMS`, `before.json` y `after.json`.
   Se restauraron las 72 tablas en PostgreSQL 17.11 y se ensayó la corrección allí.
3. En Supabase, el presupuesto `2a08b1dc-abbe-5432-910b-266cb671bf2f` del
   condominio piloto, periodo `2026-12`, continuó como **BORRADOR**, versión 2.
   Sus ocho ítems pasaron de `POR_PISOS` a `DIRECTO_EDIFICIO` hacia Torre piloto.
   El total permanece en **21180.00 PEN**. El servicio registró
   `PRESUPUESTO_MODIFICADO`, con las instantáneas anterior/posterior y actor
   operativo `operacion-local-selector-torre`.
4. Se compararon todos los demás presupuestos con el respaldo y los conteos de
   cuotas/comprobantes: permanecieron intactos. Se reconstruyó el frontend y se
   reanudó el stack conectado a Supabase.

## Verificación

- Backend: **579 pruebas aprobadas**, incluyendo unitarias, presupuestos,
  prorrateo, fondos y pagos. Las pruebas SQL usaron PostgreSQL local aislado.
- Frontend: **53 pruebas aprobadas** con `node --test tests/*.test.mjs`.
- `npm run lint`, `npx tsc --noEmit` y build Docker/Next: correctos.
- `frontend/e2e/presupuesto_torres.py`: Chromium, 1440 y 390 px; verifica
  selección, conservación de ítems ocultos al guardar, fondo/reporte sincronizados,
  ítems nuevos exclusivos y advertencia de torre vacía, con API interceptada.
- `frontend/e2e/con77_aislamiento.py`: regresión de contextos y respuestas tardías
  aprobada. Ruff de ambos archivos: correcto.
- Verificación de solo lectura de las rutas FastAPI con Supabase y actor de prueba
  inyectado: prorrateo global y Torre piloto → HTTP 200, `21180.00`; Torre B →
  HTTP 200, `0.00` y ningún ítem; exportación de Torre piloto PDF/DOCX → HTTP 200.
- `ruff check .` detecta **29 problemas preexistentes** en scripts, auditoría,
  reservas y otras pruebas. No están en los archivos modificados para esta entrega.

Portal de prueba: <http://localhost:3000>. Elegir Villa Bonita 3 (piloto), periodo
2026-12, y alternar Torre piloto/Torre B. Torre B sigue sin departamentos: su
presupuesto visible está vacío hasta completar su padrón y agregar gastos propios.

## Ampliación: cuotas reales y emisión única

En la misma rama se incorporó `GET /api/v1/cuotas/por-periodo`, administrativo,
contextual y de solo lectura. Devuelve el lote y las cuotas persistidas (incluidas
las de unidades que luego se desactivaron), distinguiendo exigible, pagado y saldo.
La consulta en Supabase para diciembre verificó 138 filas coincidentes con SQL y
un mínimo exigible de **139.65**, frente a la estimación anterior de **138.45**.

El portal retira la emisión si el periodo tiene lote/cuotas y completa el asistente.
Mientras consulta o falla la lectura, no habilita la acción. Después del POST
recarga el estado; `LOTE_YA_EMITIDO` se trata como emisión ya existente, y un fallo
de red se reconcilia leyendo antes de permitir otro intento. Las respuestas tardías
de otro periodo o condominio se ignoran. Antes de emitir se muestra el snapshot
aprobado; únicamente los presupuestos legacy sin detalle usan una estimación
normalizada de coeficientes activos. No se modificaron cuotas ni lotes en Supabase.

Verificación de esta ampliación:

- 562 pruebas de backend (unitarias, emisión SQL, consulta SQL, prorrateo y BDD).
- 57 pruebas frontend; lint, TypeScript, build y Ruff de Python modificado correctos.
- Validación de respuestas reales de prueba contra el nuevo esquema OpenAPI y
  Spectral sin errores (advertencias previas del contrato general).
- `frontend/e2e/cuotas_emitidas.py`: periodo emitido, emisión exitosa, 409 concurrente,
  emisión ocurrida antes de confirmar, error de consulta, respuesta tardía de otro
  periodo y visualización móvil, con API interceptada y sin escrituras reales.
- Regresiones Chromium de selección de torres y cambio de condominio aprobadas.
