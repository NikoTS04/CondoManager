# Máquinas de Estados y Transiciones del Sistema (State Machines)

## 1. Máquina de Estados: Cuota de Mantenimiento (`cuotas_mantenimiento`)

```
               [ INICIO: Generación mensual ]
                              │
                              ▼
                        [ EMITIDA ]
                              │
               ┌──────────────┴──────────────┐
  (Tiene saldo a favor total)        (Saldo a pagar > 0)
               ▼                             ▼
          [ PAGADA ]                   [ PENDIENTE ]
               ▲                             │
               │ (Pago total aprobado)       ▼ (Llega fecha_vencimiento)
               ├────────────────────── [ VENCIDA ]
               │                             │
               │                             ▼ (Supera dias_gracia)
               ├────────────────────── [ EN_MORA ]
               │                             │
               │ (Abona parte del total)     ▼
               └────────────────────── [ PAGO_PARCIAL ]
```

### Tabla de Transiciones Legales:
| Estado Origen | Evento Disparador | Estado Destino | Pre-condiciones / Reglas |
| :--- | :--- | :--- | :--- |
| `NULL` | `GENERAR_CUOTA_MES` | `EMITIDA` | Presupuesto activo aprobado. |
| `EMITIDA` | `CONSUMIR_SALDO_FAVOR` | `PAGADA` | Saldo a favor $\ge$ Monto emitido. |
| `EMITIDA` | `PUBLICAR_A_RESIDENTES`| `PENDIENTE`| Saldo exigible $> 0$. |
| `PENDIENTE` | `LLEGAR_FECHA_CORTE` | `VENCIDA` | Fecha actual $>$ Fecha de vencimiento. |
| `VENCIDA` | `EXPIRAR_DIAS_GRACIA` | `EN_MORA` | Fecha Lima posterior a vencimiento + gracia histórica (default 0). Revisión pausa contabilización, no solvencia. |
| `EN_MORA` / `PAGO_PARCIAL` | `DEVENGAR_DIA_MORA` | `EN_MORA` | Principal impago y día exigible aún no registrado. Importe diario editable por cuota, default 1.00 PEN; sin capitalizar. |
| `PENDIENTE`/`VENCIDA`/`EN_MORA` | `APROBAR_PAGO_TOTAL` | `PAGADA` | Monto imputado cubre el 100% de la deuda. |
| `PENDIENTE`/`VENCIDA`/`EN_MORA` | `APROBAR_PAGO_PARCIAL`| `PAGO_PARCIAL`| Monto imputado cubre parte de la deuda. Saldo pendiente $> 0$. |

---

## 2. Máquina de Estados: Comprobante de Pago (`comprobantes_pago`)

```
   [ Residente envía comprobante ]
                 │
                 ▼
          [ EN_REVISION ]
                 │
        ┌────────┴────────┐
        ▼                 ▼
   [ APROBADO ]      [ RECHAZADO ]
        │             (Requiere motivo obligatorio)
        ▼
   [ IMPUTADO ]
(Distribución a cuotas)
```

---

## 3. Máquina de Estados: Reserva de Área Común (`reservas`)

```
     [ Residente solicita reserva ]
                   │
                   ▼
            [ SOLICITADA ]
                   │
          ┌────────┴────────┐
   (Solvente + Disponible) (Deuda vencida O Conflicto horario)
          ▼                 ▼
    [ CONFIRMADA ]    [ RECHAZADA ]
          │
     ┌────┴────────┐
     ▼             ▼
[ COMPLETADA ] [ CANCELADA ]
```

### Invariante Crítica:
- No es posible realizar una transición de `SOLICITADA` a `CONFIRMADA` si la consulta `SELECT COUNT(*) FROM cuotas_mantenimiento WHERE departamento_id = :id AND estado = 'EN_MORA'` es mayor a cero, a menos que exista un token de autorización forzada por la Junta Directiva.

---

## 4. Máquina de Estados: Incidencia (`incidencias`)

```
 [ REGISTRADO ] ──(rechazo con motivo)──> [ RECHAZADO ]  (terminal)
        │
        └──(asignar responsable + plazo)──> [ ASIGNADO ]
                    │                            ▲
                    │                            └──(reasignar)
                    ▼
              [ EN_PROCESO ]
                    │
                    ▼
              [ RESUELTO ]
               ┌────┴──────────────────┐
               ▼                       ▼
          [ CERRADO ]            [ EN_PROCESO ]
       (confirmación del          (reapertura con motivo)
        residente o decisión
        administrativa autorizada)

```

### Tabla de Transiciones Legales

| Estado origen | Evento | Estado destino | Pre-condiciones |
| :--- | :--- | :--- | :--- |
| `REGISTRADO` | `RECHAZAR_TICKET` | `RECHAZADO` | Motivo obligatorio y visible para el reportante (CON-54). |
| `REGISTRADO` | `ASIGNAR_TICKET` | `ASIGNADO` | Responsable interno vigente del condominio o proveedor con contacto, y plazo futuro (CON-55). |
| `ASIGNADO` | `REASIGNAR_TICKET` | `ASIGNADO` | Nueva asignación con nueva clave; los avisos anteriores se conservan (CON-55). |
| `ASIGNADO` | `INICIAR_SEGUIMIENTO` | `EN_PROCESO` | Solo compatibilidad de históricos sin costo único; no se presenta en el portal. |
| `ASIGNADO` / `EN_PROCESO` | `RESOLVER_TICKET` | `RESUELTO` | Junta registra descripción, evidencia opcional y, si hay costo positivo pendiente, confirma su reparto por alícuota o partes iguales según alcance. Sin nuevos importes; resolución y cargos atómicos. |
| `RESUELTO` | `CONFIRMAR_TICKET` | `CERRADO` | Confirmación del residente con calificación o decisión administrativa autorizada (CON-57). |
| `RESUELTO` | `REABRIR_TICKET` | `EN_PROCESO` | Motivo obligatorio del residente (CON-57). |

`RECHAZADO` y `CERRADO` son terminales. Toda transición exige versión vigente, actor autenticado, fecha y observación, y registra auditoría inmutable con los siete campos obligatorios.
