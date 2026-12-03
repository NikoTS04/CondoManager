# Diccionario de Datos Exhaustivo (Data Dictionary)

Este documento especifica a nivel de campo y columna todas las tablas relacionales de la base de datos PostgreSQL de **CondoManager**.

---

## Identidad persistente — CON-04

Contrato: [alta administrativa](../../02-domains/05-usuarios-rbac/alta-administrativa.md).

`usuarios` conserva sus campos originales y añade:

| Columna | Tipo | Nulo | Default | Regla |
|---|---|---|---|---|
| `esta_activo` | BOOLEAN | NO | `false` | Estado administrativo global de SuperAdmin; la activación CON-76 habilita exclusivamente la identidad pendiente autorizada por su token. |
| `auth_revision` | INTEGER | NO | `1` | Positivo; cambia atómicamente con el estado o los permisos e invalida JWT previos. |
| `es_superadmin` | BOOLEAN | NO | `false` | Concesión global provisionada por CLI, no por API. |

`email` usa índice único `lower(btrim(email))`; `documento_identidad` usa índice
único `upper(btrim(documento_identidad))`. Se validan duplicados históricos al adoptar
las tablas. `password_hash` guarda PBKDF2-SHA256 y nunca se expone.
`usuario_roles` mantiene una asignación por `(usuario_id, condominio_id)` y
`usuario_departamentos` un vínculo por `(usuario_id, departamento_id)`, ambos
con claves foráneas y checks de los catálogos canónicos.

## Invitación y cola de identidad — CON-76/7 (0021)

- `usuarios.activacion_pendiente BOOLEAN NOT NULL DEFAULT false`: true solo para
  nuevas identidades invitadas; la activación atómica lo retira. La migración no
  cambia estados, contraseñas ni privilegios existentes.
- `invitaciones_usuario`: UUID PK, FK usuario/condominio/creador RESTRICT,
  token_hash SHA-256 único (VARCHAR(64)), revision_cuenta positiva, creado_en y
  expira_en obligatorios UTC (expira > creado), utilizada_en/revocada_en nullable.
  Índice por usuario. No se almacena el token en claro.
- `operaciones_identidad`: PK (condominio_id FK RESTRICT, clave UUID), huella SHA-256
  de actor/operación/cuerpo y respuesta JSONB sin secretos. Serialización mediante
  locks SQL; una clave incompatible produce conflicto.
- `notificaciones_logs.finalidad`: OPERATIVA (default), INVITACION, SEGURIDAD o
  ADMINISTRATIVA. OPERATIVA mantiene departamento obligatorio y contenido_cifrado NULL
  mediante CHECK. Identidad admite departamento NULL. ADMINISTRATIVA exige
  `departamento_id NULL`, `usuario_destinatario_id` y contenido_cifrado NULL; se usa
  para avisos al condominio (p. ej. vencimiento de contratos a la Junta).
  `contenido_cifrado TEXT NULL` contiene
  solo material Fernet de entrega, nunca expuesto en DTO/eventos/auditoría.
  `notificaciones_alertas.departamento_id` admite NULL para avisos de identidad.
- El downgrade rechaza perder invitaciones, operaciones o avisos de identidad.

Contrato: [invitación y relevo](../../02-domains/05-usuarios-rbac/invitacion-y-relevo.md).

## Asignaciones revocables — CON-06

`usuario_roles.es_activo BOOLEAN NOT NULL DEFAULT true` distingue asignación
vigente y revocada sin eliminar filas ni vínculos. La migración `20261020_0008`
conserva las asignaciones existentes como activas. La unicidad del par y el check
de cuatro roles SQL se mantienen; la API solo concede ADMIN_JUNTA/AUDITOR/RESIDENTE.
Cambios reales actualizan `usuarios.auth_revision` y registran auditoría en la
misma transacción. El downgrade elimina únicamente la columna de actividad y
rechaza bajar si existen asignaciones revocadas, ya que la revisión anterior no
representa esa revocación. Las filas y auditorías se conservan. Contrato:
[roles y permisos](../../02-domains/05-usuarios-rbac/roles-y-permisos.md).

## Vínculos de tenencia — CON-05

Se reutiliza `usuario_departamentos`: UUID estable, FK de usuario y departamento,
relación canónica y `es_activo`. PUT conserva la unicidad del par; la revocación no
borra filas. Cada cambio real incrementa revisión y audita en la misma transacción.
La regla del último titular se comprueba bajo bloqueo del usuario/contexto/unidad,
incluidas carreras entre usuarios. La migración `20261020_0009` añade
`idx_vinculos_titulares_activos` sobre `(departamento_id, tipo_relacion)` donde
`es_activo IS TRUE`; no reescribe datos históricos. Contrato:
[vínculos](../../02-domains/05-usuarios-rbac/vinculos-departamentos.md).

## 1. Tabla: `condominios`
Extensión 0020, sin caja histórica automática:
- `cobros_mora_fondo`: UUID, comprobante/cuota únicos, condominio/edificio/moneda
  de origen congelados, base_no_adoptada NUMERIC(12,2) no negativa y creación UTC.
- `aplicaciones_fondo_moras`: UUID, presupuesto/ítem/edificio, importe positivo,
  motivo, clave única por presupuesto, versión solicitada, estado y fechas UTC.
  Trigger admite únicamente RESERVADA → CONFIRMADA/LIBERADA; no DELETE ni cambios
  de importe/origen. El ítem vive en JSONB, validado bajo el lock del presupuesto.
- `movimientos_fondo_moras`: UUID, ámbito/moneda, importe firmado, COBRO/RESERVA/
  LIBERACION, referencia a cobro o aplicación, fuente diaria/legacy única nullable
  y creación UTC. UNIQUE(aplicacion_id, tipo) impide reservar/liberar dos veces.
  Cobros y movimientos son inmutables; sum(importe) es el disponible del fondo.
- `eventos_fondo_moras_outbox`: UUID, edificio, payload, creación/publicación UTC.
No se admite sobregiro bajo locks de condominio; ajustes bancarios insuficientes
se revierten íntegramente. El resumen aprobado se conserva en prorrateo_snapshot.

Extensión 0019 (sin adopción de cuotas/pagos históricos):
- `devengos_mora`: UUID, FK cuota, fecha local, importe positivo NUMERIC(12,2),
  política JSONB y creación UTC; UNIQUE(cuota_id, fecha_local).
- `ajustes_devengo_mora`: UUID, FK devengo, importe firmado no cero, comprobante
  causante nullable y creación UTC. La suma con el cargo da su valor vigente.
- `conciliaciones_diarias`: PK/FK comprobante, cuotas evaluadas JSONB y creación
  UTC; fija el alcance para no reutilizar crédito en emisiones posteriores.
- `movimientos_imputacion_diaria`: UUID, FK comprobante, cuota nullable solo para
  CREDITO, componente MORA/EXTRAORDINARIA/ORDINARIA/CREDITO, importe firmado no cero,
  causante nullable y creación UTC. Suma por comprobante/cuota/componente es la
  imputación vigente; `imputaciones_pago` y revisiones conservan el recibo original.
- `eventos_mora_outbox`: UUID, FK cuota, payload JSONB, creación/publicación UTC.
Los cuatro ledgers rechazan UPDATE/DELETE; ajustes se insertan con auditoría.
No representan fondos disponibles para gastar. Downgrade bloqueado con uso diario.

Extensión 0018: catálogo `conceptos_presupuestales` con UUID, FK de condominio,
código único por condominio, categoría, descripción y activo. Presupuesto añade
`version INTEGER` positivo default 1, `items JSONB NULL`, `prorrateo_snapshot JSONB NULL`;
cuota añade `detalle_prorrateo JSONB NULL`. Totales de presupuesto/lote admiten 0
para cierre neto de ítems; contrato legacy sigue exigiendo monto positivo.
Lote añade método JERARQUICA. Ítems y snapshots se validan y auditan dentro del
agregado mensual; no se crean tablas de ítems/asignaciones duplicadas.

Migración de trabajo 0017 (requiere 0016): `usuario_departamentos.dias_gracia_override`
SMALLINT nullable 0..30; `departamentos.responsable_pago_id` UUID nullable FK a
vínculo (pertenencia a la unidad validada en servicio) y `condiciones_pago_version`
INTEGER positivo, default 1. `cuotas_mantenimiento.politica_mora_aplicada` JSONB
nullable contiene snapshot de nuevas emisiones; no se fabrican snapshots legacy.
La FK de responsable es SET NULL ante borrado físico; en la API la revocación
lógica retira explícitamente la designación e incrementa versión con auditoría.

**Extensión objetivo pendiente de implementación:** MONTO_DIARIO, monto diario
editable (1.00 PEN por defecto), día 10 y gracia 0. Las tablas y CHECK de esta
sección describen la integración previa; no usar sus defaults como regla piloto.
El [contrato de persistencia objetivo](../../05-api/prorrateo-mora-reportes.md#4-persistencia-objetivo-no-migración)
define excepciones por vínculo, política histórica por cuota, catálogo, ítems,
asignaciones, devengos únicos por cuota/fecha, fondos y versiones de reportes.
No es una migración aplicada; todos los importes mantienen NUMERIC/Decimal.

Almacena las comunidades inmobiliarias o edificios matrices.

| Columna | Tipo de Dato | Nulo | Default | Restricciones / Checks | Descripción |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `UUID` | NO | `gen_random_uuid()` | `PRIMARY KEY` | Identificador único global del condominio. |
| `nombre` | `VARCHAR(150)` | NO | - | - | Nombre comercial del edificio (ej. "Edificio 3 - Villa Bonita 3"). |
| `direccion` | `TEXT` | NO | - | - | Ubicación geográfica formal. |
| `moneda` | `VARCHAR(3)` | NO | `'PEN'` | `CHECK (moneda IN ('PEN', 'USD'))` | Moneda oficial para cobro de cuotas y libros contables. |
| `regla_mora_tipo` | `VARCHAR(20)` | NO | - | `CHECK (regla_mora_tipo IN ('MONTO_FIJO', 'PORCENTAJE_SALDO'))` | Mecanismo de recargo punitorio por mora. |
| `monto_mora_fijo` | `NUMERIC(12,2)` | SÍ | `NULL` | `CHECK (monto_mora_fijo >= 0.00)` | Importe de penalidad fija; obligatorio solo para `MONTO_FIJO`. |
| `tasa_mora_porcentaje`| `NUMERIC(7,4)` | SÍ | `NULL` | `CHECK (tasa_mora_porcentaje BETWEEN 0.0000 AND 100.0000)` | Tasa mensual; obligatoria solo para `PORCENTAJE_SALDO`. |
| `dia_vencimiento` | `SMALLINT` | NO | - | `CHECK (dia_vencimiento BETWEEN 1 AND 28)` | Día calendario de vencimiento regular. Nombre canónico que reemplaza `dias_corte`. |
| `dias_gracia` | `SMALLINT` | NO | - | `CHECK (dias_gracia BETWEEN 0 AND 30)` | Días calendario de tolerancia antes de ejecutar la penalidad de mora. |
| `activo` | `BOOLEAN` | NO | `TRUE` | - | Habilita el contexto del condominio; el cliente no lo establece durante el alta. |
| `creado_en` | `TIMESTAMP TZ` | NO | `NOW()` | - | Auditoría de creación de registro. |

Restricción condicional `ck_condominio_configuracion_mora`:

```sql
CHECK (
    (regla_mora_tipo = 'MONTO_FIJO'
        AND monto_mora_fijo IS NOT NULL
        AND tasa_mora_porcentaje IS NULL)
    OR
    (regla_mora_tipo = 'PORCENTAJE_SALDO'
        AND tasa_mora_porcentaje IS NOT NULL
        AND monto_mora_fijo IS NULL)
)
```

---

## 2. Tabla: `presupuestos_mensuales`

Almacena el presupuesto ordinario de cada condominio y periodo (CON-9).

| Columna | Tipo de Dato | Nulo | Default | Restricciones / Checks | Descripción |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `UUID` | NO | `gen_random_uuid()` | `PRIMARY KEY` | Identificador único del presupuesto. |
| `condominio_id` | `UUID` | NO | - | `REFERENCES condominios(id) ON DELETE RESTRICT` | Condominio propietario del presupuesto. |
| `periodo` | `VARCHAR(7)` | NO | - | Formato `YYYY-MM`; `UNIQUE (condominio_id, periodo)` | Mes contable del presupuesto. |
| `moneda` | `VARCHAR(3)` | NO | - | `CHECK (moneda IN ('PEN', 'USD'))` | Debe coincidir con `condominios.moneda`; la aplicación valida esta regla transrelacional. |
| `monto_total` | `NUMERIC(12,2)` | NO | - | `CHECK (monto_total > 0.00)` | Total ordinario aprobado para distribuir. |
| `fecha_vencimiento` | `DATE` | NO | - | Debe pertenecer a `periodo` | Fecha límite de pago de las cuotas resultantes. |
| `estado` | `VARCHAR(20)` | NO | `'BORRADOR'` | `CHECK (estado IN ('BORRADOR', 'APROBADO'))` | Estado del ciclo de vida. |
| `creado_por` | `VARCHAR(100)` | NO | - | - | Claim `sub` del actor que creó el borrador. |
| `creado_en` | `TIMESTAMP TZ` | NO | `NOW()` | - | Fecha y hora UTC de creación. |
| `aprobado_por` | `VARCHAR(100)` | SÍ | `NULL` | - | Claim `sub` del actor que aprobó. |
| `aprobado_en` | `TIMESTAMP TZ` | SÍ | `NULL` | - | Fecha y hora UTC de aprobación. |
| `actualizado_en` | `TIMESTAMP TZ` | NO | `NOW()` | - | Última modificación UTC. |

Restricciones adicionales:

- `ck_presupuesto_periodo`: valida el patrón `YYYY-MM` y un mes entre `01` y `12`.
- `ck_presupuesto_vencimiento_periodo`: compara año y mes de
  `fecha_vencimiento` con `periodo`.
- `ck_presupuesto_aprobacion`: exige ambos campos de aprobación en estado
  `APROBADO` y ambos nulos en `BORRADOR`.
- La coincidencia de moneda con el condominio y la inmutabilidad posterior a la
  aprobación se aplican transaccionalmente en el servicio.

---

## Tabla: `configuraciones_distribucion` (CON-10)

Una configuración vigente por condominio, sin versionado por periodo.

| Columna | Tipo de Dato | Nulo | Default | Restricciones / Checks | Descripción |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `UUID` | NO | `gen_random_uuid()` | `PRIMARY KEY` | Identificador de configuración. |
| `condominio_id` | `UUID` | NO | - | FK `condominios(id) ON DELETE RESTRICT`; `uq_distribucion_condominio` UNIQUE | Contexto propietario. |
| `metodo` | `VARCHAR(20)` | NO | - | `ck_distribucion_metodo`: `POR_ALICUOTA` o `EQUITATIVA` | Modalidad vigente. |
| `actualizado_por` | `VARCHAR(100)` | NO | - | - | Claim `sub` del último actor que cambió el método. |
| `actualizado_en` | `TIMESTAMP TZ` | NO | - | - | Fecha UTC asignada por el servicio. |

El servicio valida departamentos y suma porcentual, registra auditoría en la misma
transacción y bloquea el condominio para serializar PUT concurrentes. Un PUT sin
cambio no modifica actor, fecha ni auditoría. Migración `20261014_0003`, sobre
`20261008_0002`. No se modifica el modelo Departamento en esta historia.

---

## Tabla: `edificios` (CON-3)

| Columna | Tipo | Nulo | Restricción |
|---|---|---|---|
| `id` | UUID | NO | PK, generado por servidor |
| `condominio_id` | UUID | NO | FK condominios(id), ON DELETE CASCADE |
| `nombre_bloque` | VARCHAR(100) | NO | Único por condominio; índice único normalizado lower(btrim(nombre_bloque)) |
| `total_pisos` | INTEGER | NO | CHECK >=1; API máximo 32767 |

## 3. Tabla: `departamentos`
Almacena cada unidad inmobiliaria exclusiva (departamento, flat, local).

| Columna | Tipo de Dato | Nulo | Default | Restricciones / Checks | Descripción |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `UUID` | NO | `gen_random_uuid()` | `PRIMARY KEY` | Identificador único de la unidad. |
| `edificio_id` | `UUID` | NO | - | `REFERENCES edificios(id) ON DELETE CASCADE` | El condominio se obtiene a través del edificio. |
| `numero` | `VARCHAR(20)` | NO | - | `UNIQUE (edificio_id, numero)` e índice único normalizado | Número identificador del departamento (ej. "101", "504B"). |
| `piso` | `SMALLINT` | NO | - | `CHECK (piso >= 1)` | Piso o nivel en el que se ubica la unidad. |
| `coeficiente_participacion` | `NUMERIC(7,4)` | NO | - | `CHECK (>0 AND <=100)` | Alícuota porcentual; cadena decimal en API. |
| `saldo_a_favor` | `NUMERIC(12,2)` | NO | `0.00` | `CHECK (saldo_a_favor >= 0.00)` | Fondo crediticio a favor del departamento por pagos en exceso. |
| `estado_financiero` | `VARCHAR(20)` | NO | `'AL_DIA'` | `CHECK (estado_financiero IN ('AL_DIA', 'OBSERVADO', 'EN_MORA'))` | Estado de solvencia para control de reservas comunes. |
| `activo` | `BOOLEAN` | NO | `TRUE` | - | Estado operativo; inactivos se excluyen de futuras distribuciones sin perder el historial. |

Migración `20261018_0005`: adopta el esquema existente de Supabase tras verificarlo,
o lo crea en instalaciones nuevas. El piso máximo se valida contra el edificio en
el servicio. Los registros y cambios de actividad se auditan transaccionalmente.

---

## 4. Tabla: `cuotas_mantenimiento`
Almacena las obligaciones devengadas mensuales por cada departamento (Anderson - PROC-01).

| Columna | Tipo de Dato | Nulo | Default | Restricciones / Checks | Descripción |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `UUID` | NO | `gen_random_uuid()` | `PRIMARY KEY` | Identificador de la cuota. |
| `departamento_id` | `UUID` | NO | - | `REFERENCES departamentos(id) ON DELETE RESTRICT` | Departamento deudor. |
| `periodo` | `VARCHAR(7)` | NO | - | - | Periodo contable en formato `YYYY-MM` (ej. "2026-10"). |
| `monto_ordinario` | `NUMERIC(12,2)` | NO | - | `CHECK (monto_ordinario >= 0.00)` | Monto base correspondiente al presupuesto mensual. |
| `monto_extraordinario` | `NUMERIC(12,2)`| NO | `0.00` | `CHECK (monto_extraordinario >= 0.00)`| Cargos aprobados por obras o imprevistos. |
| `monto_mora` | `NUMERIC(12,2)` | NO | `0.00` | `CHECK (monto_mora >= 0.00)` | Recargo punitorio aplicado al vencer la gracia. |
| `monto_descuento` | `NUMERIC(12,2)` | NO | `0.00` | `CHECK (monto_descuento >= 0.00)` | Descuentos aplicados por pronto pago o saldos a favor. |
| `monto_total_exigible` | `NUMERIC(12,2)`| NO | - | `CHECK (monto_total_exigible >= 0.00)`| Importe neto exigible: `(ordinario + extra + mora) - descuento`. |
| `monto_pagado` | `NUMERIC(12,2)` | NO | `0.00` | `CHECK (monto_pagado BETWEEN 0.00 AND monto_total_exigible)`| Total amortizado mediante pagos conciliados. |
| `fecha_emision` | `DATE` | NO | - | - | Fecha formal de devengo (día 1 del mes). |
| `fecha_vencimiento`| `DATE` | NO | - | - | Fecha límite de pago oportuno (día de corte). |
| `estado` | `VARCHAR(20)` | NO | `'EMITIDA'` | `CHECK (estado IN ('EMITIDA', 'PENDIENTE', 'PAGO_PARCIAL', 'PAGADA', 'VENCIDA', 'EN_MORA'))` | Ciclo de vida de la obligación. |

---

## Tabla: `aplicaciones_saldo_favor` (CON-13)

Evidencia histórica de la amortización inicial, incluso si el crédito aplicado es cero.
El departamento y condominio se obtienen mediante la cuota; no se duplican claves.

| Columna | Tipo de Dato | Nulo | Default | Restricciones / Checks | Descripción |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `UUID` | NO | `gen_random_uuid()` | `PRIMARY KEY` | Identificador de aplicación. |
| `cuota_id` | `UUID` | NO | - | UNIQUE; FK diferida a CON-11 | Clave de idempotencia. |
| `saldo_previo` | `NUMERIC(12,2)` | NO | - | >= 0 | Crédito antes del consumo. |
| `monto_aplicado` | `NUMERIC(12,2)` | NO | - | >= 0 | Pago con crédito, no descuento. |
| `monto_pendiente` | `NUMERIC(12,2)` | NO | - | >= 0 | Neto después de amortizar. |
| `saldo_restante` | `NUMERIC(12,2)` | NO | - | >= 0 | Remanente conservado. |
| `estado_anterior` | `VARCHAR(20)` | NO | - | EMITIDA | Estado antes de amortizar. |
| `estado_posterior` | `VARCHAR(20)` | NO | - | PAGADA / PENDIENTE | Estado resultante. |
| `creado_en` | `TIMESTAMP TZ` | NO | `NOW()` | - | Fecha UTC de aplicación. |

Checks: `saldo_previo = monto_aplicado + saldo_restante`; `PAGADA` exige pendiente
cero y `PENDIENTE` exige pendiente positivo. La cuota conserva el bruto exigible y
descuento cero; su `monto_pagado` aumenta por el crédito aplicado. Esta regla de
CON-13 prevalece sobre la descripción histórica de descuentos por saldo a favor.
Cuota, departamento, registro y auditoría se escriben en una sola transacción.

La migración `20261014_0004` no declara la FK porque todavía no existe la tabla
`cuotas_mantenimiento` en las migraciones. La migración de CON-11 que la cree debe
añadir `fk_aplicacion_saldo_cuota` (`cuota_id` → `cuotas_mantenimiento.id`,
`ON DELETE RESTRICT`). El modelo ORM conserva esta relación. Los bloqueos siguen
el orden condominio → departamento → cuota para mantener lineal la cadena auditada.

---

## 5. Tabla: `comprobantes_pago`

0039 incorpora bloqueos_pago (cobertura activa con unicidad parcial por destino),
operaciones_pago (identidad bancaria sin monto) y solicitudes_pago_en_linea
(clave UUID, huella, actor y comprobante). Referencia:
[contrato 0039](../../05-api/pagos-proteccion-y-checkout.md).

Incremento 0038: `origen TEXT NOT NULL DEFAULT 'REPORTE_MANUAL'` con CHECK
REPORTE_MANUAL/PASARELA_SIMULADA; `reserva_ids JSONB NOT NULL DEFAULT '[]'`
array de UUID únicos, excluyente con cargos_incidencia_ids. CobroReserva mantiene
PK reserva_id y permite varios cobros por comprobante mediante índice no único
comprobante_id. El productor valida suma de tarifas igual al comprobante; la
cancelación usa monto menos monto_compensado sin acreditar devolución externa.
Almacena los reportes de vouchers subidos por los residentes (Tarqui - PROC-02).

| Columna | Tipo de Dato | Nulo | Default | Restricciones / Checks | Descripción |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `UUID` | NO | `gen_random_uuid()` | `PRIMARY KEY` | Identificador del comprobante. |
| `departamento_id` | `UUID` | NO | - | `REFERENCES departamentos(id)` | Departamento que reporta el pago. |
| `banco_origen` | `VARCHAR(30)` | NO | - | - | Entidad bancaria o billetera (Yape, Plin, BCP, BBVA, etc.). |
| `numero_operacion`| `VARCHAR(50)` | NO | - | - | Código de operación impreso en el voucher bancario. |
| `fecha_operacion` | `DATE` | NO | - | - | Fecha en que se efectuó la transferencia. |
| `monto` | `NUMERIC(12,2)` | NO | - | `CHECK (monto > 0.00)` | Importe total pagado según voucher. |
| `url_voucher` | `TEXT` | NO | - | - | Clave privada del archivo vigente; la API publica una ruta autenticada, no esta clave. |
| `idempotency_hash` | `VARCHAR(64)` | NO | - | `UNIQUE` | Hash SHA-256 para evitar duplicación del voucher. |
| `estado` | `VARCHAR(20)` | NO | `'EN_REVISION'` | `CHECK (estado IN ('EN_REVISION', 'APROBADO', 'RECHAZADO', 'OBSERVADO'))` | Estado en la bandeja de conciliación. |
| `motivo_rechazo` | `TEXT` | SÍ | `NULL` | - | Justificación obligatoria si el estado es `RECHAZADO`. |
| `conciliado_por` | `UUID` | SÍ | `NULL` | `REFERENCES usuarios(id)` | Miembro de la junta que validó el pago. |
| `conciliado_en` | `TIMESTAMP TZ` | SÍ | `NULL` | - | Fecha y hora UTC de la conciliación. |

---

## Catálogo `areas_comunes` — CON-39

Contrato: [catálogo persistente](../../02-domains/04-reservas/catalogo-areas.md).
La migración `20261020_0010` crea/adopta la tabla y valida sus atributos base.

| Columna | Tipo | Nulo | Default | Regla |
|---|---|---|---|---|
| `id` | UUID | NO | gen_random_uuid() | PK estable |
| `condominio_id` | UUID | NO | — | FK CASCADE a condominios |
| `edificio_id` | UUID | SÍ | NULL | FK SET NULL a edificios; mismo condominio |
| `nombre` | VARCHAR(100) | NO | — | Nombre del área |
| `descripcion` | TEXT | SÍ | NULL | Condiciones descriptivas |
| `aforo_maximo` | INTEGER | NO | — | >0 |
| `costo_reserva` | NUMERIC(12,2) | NO | 0.00 | >=0; por turno, moneda del condominio |
| `tiempo_maximo_horas` | INTEGER | NO | 4 | >=1; nuevas configuraciones 1–24 |
| `esta_activa` | BOOLEAN | NO | true | Desactivación lógica |
| `hora_apertura` | TIME | NO | 00:00 | Hora local de Lima; precisión de minuto |
| `hora_cierre` | TIME | NO | 23:59 | Posterior a apertura; mismo día |

Check `ck_area_horario_catalogo`: cierre > apertura y segundos cero en ambas horas.
Índice contextual `idx_areas_catalogo_contexto` sobre condominio, estado y nombre.
No se eliminan reservas ni se alteran costos históricos al editar el catálogo.
Auditoría de altas/cambios/estado atómica; no-op sin nueva entrada. El downgrade
retira horas e índice, conservando tablas adoptadas o con datos/referencias.

## Alcance de `incidencias` — portal residente

La migración 20261206_0036 agrega `alcance TEXT NOT NULL DEFAULT 'EDIFICIO'`,
check EDIFICIO/CONDOMINIO e índice contextual de reportes abiertos. Conserva
ubicaciones históricas; nuevas ubicaciones se generan desde la unidad autorizada.
Contrato: [portal residente](../../05-api/portal-residente-pagos-incidencias.md).

## 6. Tabla: `reservas`
Almacena las solicitudes y reservas de áreas comunes (Brandon - PROC-04).

CON-73 completa esta tabla mediante Alembic `20261020_0012`, posterior a la
convergencia `0011`. Reutiliza el catálogo de CON-39. La adopción valida tipos,
PK, FK y coherencia de condominio antes de completar columnas, sin borrar datos.

| Columna añadida | Tipo | Regla |
|---|---|---|
| `condominio_id` | UUID NOT NULL FK RESTRICT | Contexto del área y unidad; validado dentro de la transacción. |
| `usuario_id` | UUID FK RESTRICT | Actor de creación; NULL solo para históricos sin actor verificable. |
| `area_nombre` | TEXT NOT NULL | Instantánea al confirmar; el catálogo puede cambiar de nombre después. |
| `moneda` | VARCHAR(3) NOT NULL | PEN/USD, instantánea del contexto al confirmar. |
| `zona_horaria` | VARCHAR(40) NOT NULL | America/Lima para nuevas; UTC para históricos sin marca. |
| `fecha_cancelacion` | TIMESTAMPTZ NULL | Resultado original conservado al repetir cancelación. |
| `cancelado_por` | UUID FK RESTRICT NULL | Actor de cancelación. |
| `motivo_cancelacion` | TEXT NULL | Motivo conservado junto al evento. |

Índices `(condominio_id, departamento_id)` y `(area_id, fecha_reserva, estado)`.
La exclusión concurrente utiliza lock SQL estable sobre el área, no solo un índice.

### Tablas de comunicaciones y recuperación CON-73

- `bloqueos_area`: UUID PK, área FK RESTRICT, inicio/fin TIMESTAMPTZ, activo;
  check fin > inicio. Índice de área. Escrituras operativas deben bloquear área
  bajo el mismo protocolo de reservas; no se añade API pública de gestión.
- `eventos_reserva_outbox`: UUID PK/event_id, reserva FK RESTRICT, payload JSONB,
  creado_en y publicado_en TIMESTAMPTZ nullable. Índices de reserva y pendientes.
- `notificaciones_logs`: UUID PK; condominio, departamento y usuario destinatario
  FK RESTRICT NOT NULL; evento_id/operacion_id UUID; tipo_evento, canal, contacto,
  asunto/cuerpo, estado, transporte, ciclo, intentos y próximo reintento;
  lease interno `bloqueado_hasta` UTC (cinco minutos, no expuesto en la API);
  referencia del proveedor, error sanitizado y fechas UTC. Unicidad lógica
  `(evento_id, operacion_id, usuario_destinatario_id, canal)`; hasta cuatro intentos
  por ciclo. Índices de contexto/destinatario y estado/próximo reintento.
- `notificaciones_intentos`: UUID PK, aviso FK RESTRICT, ciclo/número únicos por
  aviso, inicio/fin UTC, error sanitizado y referencia del proveedor. Un intento
  sin terminar impide adquirir el aviso otra vez. Tras cinco minutos pasa a
  revisión de aceptación incierta, sin reenvío automático.
- `notificaciones_eventos`: PK `(consumidor, event_id)`, procesado_en UTC. Insertar
  el marcador y los avisos en la misma transacción evita duplicar el consumo.
- `notificaciones_incidencias`: hash SHA256 del mensaje como PK, motivo sanitizado
  y fecha UTC; no conserva el contenido potencialmente sensible del mensaje.
- `notificaciones_alertas` (CON-37, migración `20261021_0015`): UUID PK; aviso
  FK `notificaciones_logs` RESTRICT, condominio FK RESTRICT y departamento FK RESTRICT,
  todos NOT NULL; `ciclo` entero; `tipo` VARCHAR(40) con CHECK en `ERROR_DEFINITIVO`,
  `INTENTOS_AGOTADOS`, `ACEPTACION_INCIERTA`, `DESTINATARIO_INVALIDO`,
  `PROVEEDOR_NO_CONFIGURADO`; `mensaje` TEXT sin contactos ni datos sensibles;
  `creada_en` TIMESTAMPTZ NOT NULL; `atendida_en` TIMESTAMPTZ y `atendida_por`
  (FK `usuarios` RESTRICT) nulos. Restricciones: `ck_alerta_atencion`
  `(atendida_en IS NULL) = (atendida_por IS NULL)` y unicidad
  `uq_alerta_notificacion_tipo (notificacion_id, ciclo, tipo)`, que hace idempotente
  la creación. Índice parcial `idx_alerta_abierta (condominio_id, creada_en)
  WHERE atendida_en IS NULL`. RLS habilitado.
  CON-84 (migración `20261125_0025`): `origen_tipo` VARCHAR(10) NOT NULL (`CORREO`|`JOB`),
  `origen_id` VARCHAR(100) NOT NULL (id de la notificación o nombre del job),
  `referencia_correlacion` VARCHAR(64) nullable (la llena CON-82); `notificacion_id` y
  `condominio_id` pasan a admitir NULL solo para `JOB` (`ck_alerta_origen`); nuevo tipo
  `JOB_FALLO_DEFINITIVO`; la unicidad pasa a `uq_alerta_origen_tipo
  (origen_tipo, origen_id, ciclo, tipo)`.

Las tablas tienen RLS habilitado sin políticas públicas: el acceso del prototipo
se realiza exclusivamente por la API con conexión privilegiada y autorización
contextual. Una tabla previa incompatible hace fallar la migración de forma
transaccional; no se inventan identidades para adoptar bitácoras incompletas.

| Columna | Tipo de Dato | Nulo | Default | Restricciones / Checks | Descripción |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `UUID` | NO | `gen_random_uuid()` | `PRIMARY KEY` | Identificador de la reserva. |
| `area_id` | `UUID` | NO | - | `REFERENCES areas_comunes(id)` | Parrilla, salón o zona solicitada. |
| `departamento_id` | `UUID` | NO | - | `REFERENCES departamentos(id)` | Departamento titular de la reserva. |
| `fecha_reserva` | `DATE` | NO | - | - | Día calendario reservado. |
| `hora_inicio` | `TIME` | NO | - | - | Hora de inicio del uso. |
| `hora_fin` | `TIME` | NO | - | `CHECK (hora_fin > hora_inicio)` | Hora de término del uso. |
| `costo_reserva` | `NUMERIC(12,2)` | NO | `0.00` | `CHECK (costo_reserva >= 0.00)` | Canon de uso o limpieza asignado. |
| `estado` | `VARCHAR(20)` | NO | `'SOLICITADA'` | `CHECK (estado IN ('SOLICITADA', 'CONFIRMADA', 'RECHAZADA', 'CANCELADA', 'COMPLETADA'))` | Ciclo de vida de la reserva. |

---

## 7. Tabla: `auditoria_logs`
Almacena la bitácora inmutable de eventos (7 campos obligatorios).

| Columna | Tipo de Dato | Nulo | Default | Restricciones / Checks | Descripción |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `UUID` | NO | `gen_random_uuid()` | `PRIMARY KEY` | Identificador del log. |
| `condominio_id` | `UUID` | NO | - | `REFERENCES condominios(id)` | Condominio en el que ocurrió el evento. |
| `departamento_id` | `UUID` | SÍ | `NULL` | - | Unidad involucrada o NULL si es general. |
| `timestamp` | `TIMESTAMP TZ` | NO | `NOW()` | - | Marca de tiempo UTC inalterable. |
| `accion_ejecutada` | `VARCHAR(100)` | NO | - | - | Código estándar de la operación (ej. `CONCILIACION_PAGO`). |
| `motivo` | `TEXT` | NO | - | - | Justificación de negocio o regla evaluada. |
| `resultado` | `VARCHAR(20)` | NO | - | `CHECK (resultado IN ('EXITOSO', 'FALLIDO'))` | Resultado de la acción. |
| `actor_tipo` | `VARCHAR(30)` | NO | - | - | `SISTEMA_AUTOMATICO`, `ADMINISTRADOR`, `RESIDENTE`. |
| `actor_id` | `VARCHAR(100)` | NO | - | - | ID del usuario o worker. |
| `estado_anterior` | `JSONB` | NO | `'{}'` | - | Fotografía de datos antes de la mutación. |
| `estado_posterior`| `JSONB` | NO | `'{}'` | - | Fotografía de datos después de la mutación. |
| `hash_actual` | `VARCHAR(64)` | NO | - | - | Hash SHA-256 encadenado del registro actual. |
| `hash_previo` | `VARCHAR(64)` | SÍ | `NULL` | - | Hash SHA-256 del registro anterior en la cadena. |
# Extensión CON-11 — lotes y eventos

- `lotes_cuotas`: `id UUID PK`, `condominio_id UUID FK RESTRICT`,
  `presupuesto_id UUID FK RESTRICT`, `periodo VARCHAR(7)`, `metodo VARCHAR(20)`,
  `actor_id VARCHAR(150)`, `total_cuotas_emitidas INTEGER`,
  `monto_total_facturado NUMERIC(12,2)`, `cuotas_cubiertas_saldo_favor INTEGER`,
  `fecha_emision TIMESTAMPTZ`, `fecha_vencimiento DATE`. Campos obligatorios;
  unicidad `(condominio_id, periodo)`, cantidad y total positivos. Resumen histórico.
- `eventos_lote_outbox`: `id UUID PK` (event_id estable), `lote_id UUID UNIQUE FK
  RESTRICT`, `payload JSONB NOT NULL` (envelope), `publicado_en TIMESTAMPTZ NULL`.
  NULL indica publicación pendiente. Se guarda junto al lote.
- CON-11 crea `cuotas_mantenimiento` y completa `fk_aplicacion_saldo_cuota` con
  `ON DELETE RESTRICT`; `monto_total_exigible` conserva el bruto y `monto_pagado`
  incluye el crédito aplicado por CON-13. Migración `20261019_0006`.
# Extensión financiera Sprint 2 (CON-22 / CON-70)

Contrato: `specs/02-domains/02-pagos-y-moras/sprint-2-anderson.md`.
`comprobantes_pago.url_voucher` conserva TEXT; las nuevas filas almacenan solamente
un nombre local UUID con extensión. El condominio se obtiene por departamento →
edificio, sin añadir campos incompatibles al modelo existente.

- `imputaciones_pago`: UUID PK, comprobante_id y cuota_id FK RESTRICT,
  monto_aplicado NUMERIC(12,2) positivo, fecha_imputacion TIMESTAMPTZ.
- `archivos_voucher`: nombre TEXT PK, departamento_id FK RESTRICT, usuario_id UUID,
  content_type, size_bytes (1..5242880), creado_en TIMESTAMPTZ,
  comprobante_id UUID nullable FK RESTRICT; varias versiones por comprobante desde
  CON-72/0013. NULL conserva subidas históricas pendientes de limpieza.
- `revisiones_pago`: UUID PK, comprobante_id FK RESTRICT, decision, motivo nullable,
  actor_id UUID, creado_en TIMESTAMPTZ, resultado JSONB con importes como strings,
  archivo_nombre FK RESTRICT y notas_internas privadas nullable.
- `eventos_pago_outbox`: UUID PK, comprobante_id FK RESTRICT, payload JSONB,
  creado_en TIMESTAMPTZ, publicado_en TIMESTAMPTZ nullable. No contiene el archivo.

La revisión Alembic nueva crea o valida/adopta comprobantes e imputaciones sin
borrar filas. El downgrade no elimina tablas adoptadas. No se alteran revisiones
ya aplicadas ni tablas de reservas/notificaciones.
# Adopción CON-72 — revisión de evidencia

Alembic `20261021_0013` retira únicamente la unicidad de
`archivos_voucher.comprobante_id`: el nombre privado sigue siendo PK y el FK al
comprobante conserva RESTRICT. Se permiten varias versiones sin eliminar la
anterior; `comprobantes_pago.url_voucher` identifica la evidencia vigente.
`revisiones_pago.archivo_nombre` es FK nullable RESTRICT a esa evidencia y
`notas_internas` es TEXT privado. La migración asocia revisiones anteriores a su
único archivo registrado; deja NULL cuando no existe evidencia verificable.
No modifica hashes, saldos, auditorías, resultados JSON ni eventos históricos.
# Extensión 0022 — cierre EMAIL

`comunicados`: UUID de borrador/lote, condominio, contenido y audiencia JSONB
inmutables por API, creación y confirmación. El mismo UUID identifica los avisos.
`politicas_notificaciones`: una política por condominio; días, hora de Lima,
habilitación y cursor diario de recuperación.
`contactos_bloqueados`: PK (condominio_id, email normalizado); motivo y fecha.
Reactivación solo administrativa con auditoría.
`eventos_solvencia_outbox`: UUID, comprobante único y envelope
SolvenciaRestablecidaEvent v1; se confirma junto con el pago.
`estado_job_notificaciones`: última ejecución del programador de correo.
`notificaciones_logs`: añade recordatorio_vencimiento (DATE),
recordatorio_dias (INTEGER) y estado OMITIDO. No se modifica dinero ni se
convierte el historial SIMULADO. Downgrade rechaza pérdida de operación.

# Extensión 0026 — alertas de contratos (CON-50)

`avisos_contrato`: UUID PK; condominio_id FK RESTRICT; contrato_id UUID **sin llave
foránea** hasta que exista la tabla de contratos (CON-49); vigencia TEXT; umbral_dias
INTEGER (60/30); estado (GENERADO/OMITIDO); prioridad (INFORMATIVA/PRIORITARIA);
destinatario_rol; fecha_fin DATE y dias_restantes INTEGER observados; motivo TEXT;
omitido_por_umbral INTEGER nullable; fecha_evaluacion DATE; creado_en TIMESTAMPTZ.
Única por (contrato_id, vigencia, umbral_dias). Sin importes. Downgrade elimina la tabla.

# Contrato objetivo CON-51/52 — egresos, aprobación, pagos y caja

**Estado: contrato objetivo; no implementado ni migrado.** El módulo vive en
`src/modules/egresos/`. Las tablas de este apartado no deben confundirse con
`comprobantes_pago`, `presupuestos_mensuales` o `movimientos_fondo_moras`.

- `egresos`: `id UUID PK`; `condominio_id UUID FK RESTRICT`; `concepto_id UUID FK
  RESTRICT` a `conceptos_presupuestales`; `proveedor_id UUID NULL` y
  `contrato_id UUID NULL`; `presupuesto_id UUID NULL` y `item_presupuesto_id UUID
  NULL` (ambos nulos o presentes); `descripcion`, `justificacion`; `moneda` PEN/USD;
  `fecha_gasto DATE`; `monto_pactado NUMERIC(12,2) NULL`,
  `monto_solicitado NUMERIC(12,2)`, `monto_aprobado NUMERIC(12,2) NULL`,
  `monto_pagado NUMERIC(12,2)`; `estado`; `version INTEGER > 0`; `creado_por UUID
  FK RESTRICT`; `creado_en`, `actualizado_en TIMESTAMPTZ`. Checks de importes,
  moneda, versión y estado. Índices de contexto/fecha/estado, concepto y proveedor.
  La categoría deriva del concepto; no se duplica catálogo.
- `proveedor_id`/`contrato_id` son UUID nullable desde la primera versión del
  contrato. Mientras CON-48/49 no esté integrada, no tienen FK física; servicio
  comprueba las referencias contra el contrato de integración cuando el proveedor
  esté disponible. Tras integrar tablas reales, una revisión Alembic posterior
  valida datos y añade las FKs. No se crean tablas ficticias ni se modifica una
  revisión ya aplicada.
- `documentos_financieros`: UUID PK; `condominio_id` FK RESTRICT; `egreso_id UUID
  NULL` FK RESTRICT; tipo `SUSTENTO|EVIDENCIA_PAGO|APERTURA_CAJA`; nombre de archivo
  controlado por servidor, MIME validado, tamaño positivo y limitado, SHA-256,
  referencia privada, `creado_por` FK usuario RESTRICT y `creado_en`. CHECK:
  `SUSTENTO`/`EVIDENCIA_PAGO` requiere egreso; `APERTURA_CAJA` no tiene egreso y
  puede asociarse a una única apertura. Unicidad del hash/objeto según adapter,
  historial append-only y control de uso de evidencia. Su acceso siempre se valida
  contra condominio y recurso propietario.
- `configuracion_aprobacion_egreso`: UUID PK, `condominio_id` único FK RESTRICT,
  `umbral NUMERIC(12,2) NOT NULL` (sin default), `pagos_parciales_habilitados
  BOOLEAN NOT NULL DEFAULT false`, `version INTEGER > 0`, actor y fecha de cambio.
  La ausencia de fila significa no configurado; no se crea un umbral implícito.
- `aprobaciones_egreso`: UUID PK, egreso FK RESTRICT, versión de egreso, importe
  revisado NUMERIC(12,2), decisión, motivo, actor FK usuario, fecha UTC y marca de
  vigencia para la versión. Registros append-only. Índice por egreso/versión/fecha;
  una decisión del mismo actor para la misma versión no se duplica.
- `cuentas_caja`: UUID PK, condominio FK RESTRICT, moneda, alias/referencia no
  sensible, activa y fechas. Unicidad de identidad de cuenta dentro del
  condominio; no guardar credenciales bancarias. La apertura explícita crea o
  inicializa la cuenta lógica que identifica su alias y moneda.
- `movimientos_caja`: UUID PK, cuenta FK RESTRICT, importe firmado NUMERIC(12,2),
  tipo `APERTURA|PAGO_EGRESO|REVERSO_PAGO|AJUSTE_CONCILIADO`, referencia a egreso/
  pago cuando aplica, actor, fecha bancaria y fecha de reconocimiento UTC/local
  según política. Inmutable por trigger/política equivalente; saldo es SUM(importe).
  UNIQUE por operación origen para impedir salida/reverso duplicados.
- `pagos_egreso`: UUID PK, egreso/cuenta FK RESTRICT, documento FK RESTRICT nullable
  solo para intentos fallidos, monto positivo, moneda, fecha de pago, referencia
  bancaria, estado `CONFIRMADO|FALLIDO|REVERSADO`, actor, clave idempotente y huella
  del request, movimiento de caja nullable solo para intento fallido, fechas.
  UNIQUE por ámbito y clave; referencia de operación según alcance que confirme
  Tesorería. Reversos referencian pago original y generan un movimiento
  compensatorio, sin borrar el original. El neto pagado es confirmados menos
  reversados; un reverso restaura saldo pendiente sin rebasar el aprobado.
- `aperturas_caja` puede persistirse como operación de origen con cuenta, saldo,
  moneda, fecha de corte, referencia, documento, actor y clave idempotente; genera
  un único movimiento `APERTURA`. No se importa caja histórica automáticamente.

Toda transición registra `auditoria_logs` con los siete campos, actor y contexto.
La decisión exacta de atomicidad exige que egreso/pago, movimiento y auditoría se
escriban en la misma transacción. Las escrituras de caja y aprobación se serializan
con locks PostgreSQL; versión esperada evita lost updates. Los fondos de moras y
sus aplicaciones permanecen en sus tablas 0020 y no se mezclan con caja operativa.

# Extensión 0041 — cierre mensual y balance (REP-03/REP-04)

0043 `movimientos_reserva`: id UUID PK, condominio_id UUID FK RESTRICT,
moneda PEN/USD, tipo APERTURA/APORTE/USO/REVERSO, importe NUMERIC(12,2) firmado,
fecha DATE, descripcion VARCHAR(500), actor_id UUID FK usuarios RESTRICT,
clave UUID, hash_solicitud CHAR(64), original_id UUID FK propia nullable,
creado_en TIMESTAMPTZ. UNIQUE(condominio_id,clave), UNIQUE(original_id);
índice único parcial de APERTURA por condominio; FK compuesta de origen
garantiza el mismo condominio. Checks de signo/tipo/hash. RLS habilitado;
trigger append-only UPDATE/DELETE. Downgrade bloqueado si hay movimientos.

Extensión 0042: `publicaciones_balance` tiene `cierre_id UUID PK/FK RESTRICT`
a cierres_mensuales, `publicado_por UUID FK RESTRICT` a usuarios y
`publicado_en TIMESTAMPTZ NOT NULL`. No altera los snapshots. RLS habilitado,
acceso mediante API autorizada; publicación única e idempotente por cierre.
Sin importes nuevos. Downgrade rechaza eliminar publicaciones existentes.

`cierres_mensuales` guarda un único snapshot por condominio y periodo. Los
importes se persisten como `NUMERIC(12,2)` y dentro de JSONB como cadenas
decimales; nunca `float`.

| Columna | Tipo | Nulo | Restricciones | Descripción |
|---|---|---:|---|---|
| `id` | `UUID` | NO | PK | Identificador del cierre. |
| `condominio_id` | `UUID` | NO | FK `condominios` RESTRICT | Condominio del cierre. |
| `periodo` | `VARCHAR(7)` | NO | `YYYY-MM` | Periodo cerrado en America/Lima. |
| `estado` | `VARCHAR(20)` | NO | `EN_REVISION`/`CERRADO` | Estado del cierre. |
| `moneda` | `VARCHAR(3)` | NO | `PEN`/`USD` | Moneda del condominio. |
| `contenido` | `JSONB` | NO | - | Snapshot canónico con importes string. |
| `hash_contenido` | `VARCHAR(64)` | NO | SHA-256 hex | Integridad del snapshot. |
| `diferencias` | `JSONB` | NO | array | Bloqueos que impiden publicar. |
| `total_ingresos` | `NUMERIC(12,2)` | NO | `>= 0` | Ingresos conciliados del periodo. |
| `total_egresos` | `NUMERIC(12,2)` | NO | - | Egresos netos de reversos; puede ser negativo si el mes solo registra reversos. |
| `total_cuentas_por_cobrar` | `NUMERIC(12,2)` | NO | `>= 0` | Saldo pendiente al corte. |
| `saldo_caja` | `NUMERIC(12,2)` | NO | - | Saldo del ledger interno al corte. |
| `ejecutado_por` | `UUID` | NO | FK `usuarios` RESTRICT | Actor de la última ejecución. |
| `ejecutado_en` | `TIMESTAMPTZ` | NO | - | Fecha UTC de la ejecución. |
| `cerrado_por` | `UUID` | SÍ | FK `usuarios` RESTRICT | Actor que publicó el cierre. |
| `cerrado_en` | `TIMESTAMPTZ` | SÍ | - | Fecha UTC de publicación. |
| `creado_en` | `TIMESTAMPTZ` | NO | default now | Creación del registro. |
| `actualizado_en` | `TIMESTAMPTZ` | NO | default now | Última actualización del borrador. |

Restricciones:

- `UNIQUE (condominio_id, periodo)`.
- `CHECK` de periodo, moneda, estado, ingresos/cuentas por cobrar no negativos y
  hash SHA-256. `contenido` es un objeto y `diferencias` un array JSON.
- `EN_REVISION` exige `cerrado_por`/`cerrado_en` nulos; `CERRADO` exige ambos
  presentes y `diferencias = []`.
- RLS habilitado por condominio.
- Trigger que rechaza `UPDATE`/`DELETE` cuando `OLD.estado = 'CERRADO'`.

El cierre `CERRADO` es inmutable y el PDF se regenera desde `contenido`. Un
`EN_REVISION` puede recalcularse y reemplazar el borrador, sin duplicar filas.
Cada ejecución registra `CIERRE_MENSUAL_EN_REVISION` o `CIERRE_MENSUAL_CERRADO`
en `auditoria_logs` con la cadena de hash existente.
