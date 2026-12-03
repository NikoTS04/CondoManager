"""Consulta y construcción del snapshot contable de un periodo."""

import re
from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.condominios.models import Condominio, Departamento, Edificio
from src.modules.cuotas.models import CuotaMantenimiento
from src.modules.cuotas.presupuestos.models import ConceptoPresupuestal
from src.modules.cuotas.saldos.models import AplicacionSaldoFavor
from src.modules.egresos.models import (
    CuentaCaja,
    Egreso,
    MovimientoCaja,
    PagoEgreso,
    ReversoPago,
)
from src.modules.pagos.models import ComprobantePago, ImputacionPago
from src.modules.pagos.models_mora import (
    AjusteDevengoMora,
    ConciliacionDiaria,
    DevengoMora,
    MovimientoImputacionDiaria,
)
from src.modules.proveedores.models import Proveedor
from src.modules.reportes.reserva import saldo_al_corte
from src.shared.decimal_types import Decimal

CERO = Decimal("0.00")
PERIODO_RE = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
ANTIGUEDADES = ("POR_VENCER", "0-30", "31-60", "61-90", ">90")


def rango_periodo(periodo: str) -> tuple[date, date]:
    """Primer y último día calendario del periodo en America/Lima."""
    if PERIODO_RE.fullmatch(periodo) is None:
        raise ValueError("El periodo debe tener formato YYYY-MM.")
    anio, mes = (int(parte) for parte in periodo.split("-"))
    inicio = date(anio, mes, 1)
    siguiente = date(anio + (mes == 12), mes % 12 + 1, 1)
    return inicio, siguiente - timedelta(days=1)


def _dinero(valor: Decimal | None) -> str:
    return f"{valor or CERO:.2f}"


def _unidad(edificio: str, numero: str) -> str:
    return f"{edificio} - {numero}"


def _antiguedad(vencimiento: date, corte: date) -> str:
    if vencimiento > corte:
        return "POR_VENCER"
    dias = (corte - vencimiento).days
    if dias <= 30:
        return "0-30"
    if dias <= 60:
        return "31-60"
    if dias <= 90:
        return "61-90"
    return ">90"


async def _ajustes_posteriores(session: AsyncSession, cid: UUID, corte: date) -> dict:
    """Deshace solo movimientos fechados posteriores; la base legacy no se inventa."""
    # shortcut: importes legacy sin fecha quedan en la base; reconstruirlos al migrar su ledger.
    ids = (
        select(CuotaMantenimiento.id)
        .join(Departamento, CuotaMantenimiento.departamento_id == Departamento.id)
        .join(Edificio, Departamento.edificio_id == Edificio.id)
        .where(Edificio.condominio_id == cid, CuotaMantenimiento.fecha_emision <= corte)
    )
    cero = literal(CERO)
    pagos_legacy = (
        select(
            ImputacionPago.cuota_id,
            cero.label("exigible"),
            ImputacionPago.monto_aplicado.label("pendiente"),
        )
        .join(ComprobantePago, ImputacionPago.comprobante_id == ComprobantePago.id)
        .where(
            ImputacionPago.cuota_id.in_(ids),
            ComprobantePago.estado == "APROBADO",
            ComprobantePago.fecha_operacion > corte,
            ~select(ConciliacionDiaria.comprobante_id)
            .where(ConciliacionDiaria.comprobante_id == ComprobantePago.id)
            .exists(),
        )
    )
    pagos_diarios = (
        select(MovimientoImputacionDiaria.cuota_id, cero, MovimientoImputacionDiaria.importe)
        .join(ComprobantePago, MovimientoImputacionDiaria.comprobante_id == ComprobantePago.id)
        .where(
            MovimientoImputacionDiaria.cuota_id.in_(ids),
            ComprobantePago.estado == "APROBADO",
            ComprobantePago.fecha_operacion > corte,
        )
    )
    devengos = select(DevengoMora.cuota_id, -DevengoMora.importe, -DevengoMora.importe).where(
        DevengoMora.cuota_id.in_(ids), DevengoMora.fecha_local > corte
    )
    ajustes = (
        select(DevengoMora.cuota_id, -AjusteDevengoMora.importe, -AjusteDevengoMora.importe)
        .join(AjusteDevengoMora, AjusteDevengoMora.devengo_id == DevengoMora.id)
        .where(DevengoMora.cuota_id.in_(ids), DevengoMora.fecha_local > corte)
    )
    siguiente = datetime.combine(corte + timedelta(days=1), time.min, ZoneInfo("America/Lima"))
    creditos = select(
        AplicacionSaldoFavor.cuota_id, cero, AplicacionSaldoFavor.monto_aplicado
    ).where(AplicacionSaldoFavor.cuota_id.in_(ids), AplicacionSaldoFavor.creado_en >= siguiente)
    movimientos = union_all(pagos_legacy, pagos_diarios, devengos, ajustes, creditos).subquery()
    filas = await session.execute(
        select(
            movimientos.c.cuota_id,
            func.sum(movimientos.c.exigible),
            func.sum(movimientos.c.pendiente),
        ).group_by(movimientos.c.cuota_id)
    )
    return {cid: (exigible, pendiente) for cid, exigible, pendiente in filas}


async def construir_snapshot(
    session: AsyncSession,
    condominio: Condominio,
    periodo: str,
    ahora: datetime,
) -> dict:
    """Lee las fuentes del periodo; no escribe ni publica estados."""
    inicio, fin = rango_periodo(periodo)
    cid = condominio.id
    moneda = condominio.moneda

    ingresos = (
        await session.execute(
            select(
                ComprobantePago,
                Edificio.nombre_bloque,
                Departamento.numero,
            )
            .join(Departamento, ComprobantePago.departamento_id == Departamento.id)
            .join(Edificio, Departamento.edificio_id == Edificio.id)
            .where(
                Edificio.condominio_id == cid,
                ComprobantePago.estado == "APROBADO",
                ComprobantePago.fecha_operacion.between(inicio, fin),
            )
            .order_by(ComprobantePago.fecha_operacion, ComprobantePago.id)
        )
    ).all()

    cuotas = (
        await session.execute(
            select(
                CuotaMantenimiento,
                Departamento.id,
                Departamento.numero,
                Edificio.nombre_bloque,
            )
            .join(Departamento, CuotaMantenimiento.departamento_id == Departamento.id)
            .join(Edificio, Departamento.edificio_id == Edificio.id)
            .where(
                Edificio.condominio_id == cid,
                CuotaMantenimiento.fecha_emision <= fin,
            )
            .order_by(CuotaMantenimiento.fecha_vencimiento, CuotaMantenimiento.id)
        )
    ).all()

    ajustes_cuotas = await _ajustes_posteriores(session, cid, fin) if cuotas else {}

    departamentos = (
        await session.execute(
            select(Departamento.id, Departamento.numero, Edificio.nombre_bloque)
            .join(Edificio, Departamento.edificio_id == Edificio.id)
            .where(Edificio.condominio_id == cid, Departamento.activo.is_(True))
            .order_by(Edificio.nombre_bloque, Departamento.numero)
        )
    ).all()

    pagos = (
        await session.execute(
            select(
                MovimientoCaja,
                PagoEgreso,
                Egreso,
                ConceptoPresupuestal,
                Proveedor,
            )
            .join(PagoEgreso, MovimientoCaja.pago_id == PagoEgreso.id)
            .join(Egreso, PagoEgreso.egreso_id == Egreso.id)
            .join(ConceptoPresupuestal, Egreso.concepto_id == ConceptoPresupuestal.id)
            .outerjoin(
                Proveedor,
                and_(
                    Egreso.proveedor_id == Proveedor.id,
                    Egreso.condominio_id == Proveedor.condominio_id,
                ),
            )
            .where(
                MovimientoCaja.condominio_id == cid,
                MovimientoCaja.tipo == "PAGO_EGRESO",
                PagoEgreso.moneda == moneda,
                MovimientoCaja.fecha_operacion.between(inicio, fin),
            )
            .order_by(MovimientoCaja.fecha_operacion, MovimientoCaja.id)
        )
    ).all()

    reversos = (
        await session.execute(
            select(
                MovimientoCaja,
                ReversoPago,
                PagoEgreso,
                Egreso,
                ConceptoPresupuestal,
                Proveedor,
            )
            .join(ReversoPago, MovimientoCaja.reverso_id == ReversoPago.id)
            .join(PagoEgreso, ReversoPago.pago_id == PagoEgreso.id)
            .join(Egreso, PagoEgreso.egreso_id == Egreso.id)
            .join(ConceptoPresupuestal, Egreso.concepto_id == ConceptoPresupuestal.id)
            .outerjoin(
                Proveedor,
                and_(
                    Egreso.proveedor_id == Proveedor.id,
                    Egreso.condominio_id == Proveedor.condominio_id,
                ),
            )
            .where(
                MovimientoCaja.condominio_id == cid,
                MovimientoCaja.tipo == "REVERSO_PAGO",
                PagoEgreso.moneda == moneda,
                MovimientoCaja.fecha_operacion.between(inicio, fin),
            )
            .order_by(MovimientoCaja.fecha_operacion, MovimientoCaja.id)
        )
    ).all()

    caja = (
        await session.execute(
            select(
                CuentaCaja,
                func.coalesce(func.sum(MovimientoCaja.importe), CERO),
                func.count(MovimientoCaja.id),
            )
            .outerjoin(
                MovimientoCaja,
                and_(
                    MovimientoCaja.cuenta_id == CuentaCaja.id,
                    MovimientoCaja.condominio_id == cid,
                    MovimientoCaja.fecha_operacion <= fin,
                ),
            )
            .where(CuentaCaja.condominio_id == cid)
            .group_by(CuentaCaja.id)
            .order_by(CuentaCaja.cuenta_referencia, CuentaCaja.id)
        )
    ).all()

    pendientes = (
        await session.execute(
            select(ComprobantePago, Edificio.nombre_bloque, Departamento.numero)
            .join(Departamento, ComprobantePago.departamento_id == Departamento.id)
            .join(Edificio, Departamento.edificio_id == Edificio.id)
            .where(
                Edificio.condominio_id == cid,
                ComprobantePago.estado.in_(("EN_REVISION", "OBSERVADO")),
                ComprobantePago.fecha_operacion <= fin,
            )
            .order_by(ComprobantePago.fecha_operacion, ComprobantePago.id)
        )
    ).all()

    movimiento_existe = (
        select(MovimientoCaja.id)
        .where(
            MovimientoCaja.pago_id == PagoEgreso.id,
            MovimientoCaja.tipo == "PAGO_EGRESO",
            MovimientoCaja.fecha_operacion <= fin,
        )
        .exists()
    )
    pagos_sin_movimiento = (
        await session.scalars(
            select(PagoEgreso).where(
                PagoEgreso.condominio_id == cid,
                PagoEgreso.estado == "CONFIRMADO",
                PagoEgreso.fecha_pago <= fin,
                ~movimiento_existe,
            )
        )
    ).all()

    total_ingresos = sum((fila[0].monto for fila in ingresos), CERO)
    total_egresos = sum((-fila[0].importe for fila in pagos), CERO)
    total_egresos -= sum((fila[0].importe for fila in reversos), CERO)

    detalle_ingresos = [
        {
            "comprobante_id": str(comprobante.id),
            "unidad": _unidad(edificio, numero),
            "fecha": comprobante.fecha_operacion.isoformat(),
            "monto": _dinero(comprobante.monto),
            "origen": comprobante.origen,
        }
        for comprobante, edificio, numero in ingresos
    ]

    detalle_egresos = [
        {
            "pago_id": str(pago.id),
            "proveedor": proveedor.razon_social if proveedor else "Sin proveedor",
            "concepto": concepto.descripcion,
            "fecha": movimiento.fecha_operacion.isoformat(),
            "monto": _dinero(-movimiento.importe),
            "referencia": pago.referencia,
        }
        for movimiento, pago, _egreso, concepto, proveedor in pagos
    ]

    detalle_reversos = [
        {
            "reverso_id": str(reverso.id),
            "pago_id": str(pago.id),
            "proveedor": proveedor.razon_social if proveedor else "Sin proveedor",
            "concepto": concepto.descripcion,
            "fecha": movimiento.fecha_operacion.isoformat(),
            "monto": _dinero(movimiento.importe),
        }
        for movimiento, reverso, pago, _egreso, concepto, proveedor in reversos
    ]

    total_caja = CERO
    cuentas_caja = []
    for cuenta, saldo, _cantidad in caja:
        if cuenta.moneda != moneda:
            continue
        saldo = Decimal(saldo or CERO)
        total_caja += saldo
        cuentas_caja.append(
            {
                "cuenta_id": str(cuenta.id),
                "referencia": cuenta.cuenta_referencia,
                "moneda": cuenta.moneda,
                "saldo": _dinero(saldo),
            }
        )

    deuda_por_unidad: dict[UUID, Decimal] = {}
    detalle_cobranza = []
    por_antiguedad = {clave: CERO for clave in ANTIGUEDADES}
    total_cobrar = CERO
    pendiente_periodo = CERO
    emitido_periodo = CERO
    for cuota, departamento_id, numero, edificio in cuotas:
        ajuste_exigible, ajuste_pendiente = ajustes_cuotas.get(cuota.id, (CERO, CERO))
        if cuota.periodo == periodo:
            emitido_periodo += cuota.monto_total_exigible + ajuste_exigible
        pendiente = cuota.monto_pendiente + ajuste_pendiente
        if pendiente <= 0:
            continue
        total_cobrar += pendiente
        deuda_por_unidad[departamento_id] = deuda_por_unidad.get(departamento_id, CERO) + pendiente
        if cuota.periodo == periodo:
            pendiente_periodo += pendiente
        tramo = _antiguedad(cuota.fecha_vencimiento, fin)
        por_antiguedad[tramo] += pendiente
        detalle_cobranza.append(
            {
                "unidad": _unidad(edificio, numero),
                "periodo": cuota.periodo,
                "fecha_vencimiento": cuota.fecha_vencimiento.isoformat(),
                "monto": _dinero(pendiente),
                "antiguedad": tramo,
            }
        )

    detalle_unidades = [
        {
            "unidad": _unidad(edificio, numero),
            "estado": "DEUDORA" if deuda_por_unidad.get(departamento_id, CERO) > 0 else "AL_DIA",
            "deuda": _dinero(deuda_por_unidad.get(departamento_id, CERO)),
        }
        for departamento_id, numero, edificio in departamentos
    ]
    unidades_deudoras = sum(1 for fila in detalle_unidades if fila["estado"] == "DEUDORA")

    diferencias = [
        {
            "codigo": "COMPROBANTE_PENDIENTE",
            "mensaje": (
                f"El comprobante de {_unidad(edificio, numero)} por "
                f"{_dinero(comprobante.monto)} sigue en revisión."
            ),
            "referencia": str(comprobante.id),
        }
        for comprobante, edificio, numero in pendientes
    ]
    for cuenta, saldo, cantidad in caja:
        saldo = Decimal(saldo or CERO)
        if cuenta.moneda != moneda:
            if cantidad:
                diferencias.append(
                    {
                        "codigo": "MONEDA_NO_COMPATIBLE",
                        "mensaje": f"La cuenta {cuenta.cuenta_referencia} opera en {cuenta.moneda}.",
                        "referencia": str(cuenta.id),
                    }
                )
            continue
        if saldo < 0:
            diferencias.append(
                {
                    "codigo": "CAJA_NEGATIVA",
                    "mensaje": (
                        f"La cuenta {cuenta.cuenta_referencia} tiene saldo "
                        f"{_dinero(saldo)} al corte."
                    ),
                    "referencia": str(cuenta.id),
                }
            )
    diferencias.extend(
        {
            "codigo": "PAGO_SIN_MOVIMIENTO",
            "mensaje": (
                f"El pago {pago.id} del {pago.fecha_pago.isoformat()} por "
                f"{_dinero(pago.monto)} no tiene movimiento de caja."
            ),
            "referencia": str(pago.id),
        }
        for pago in pagos_sin_movimiento
    )

    contenido = {
        "version": 1,
        "moneda": moneda,
        "condominio": {
            "id": str(condominio.id),
            "nombre": condominio.nombre,
            "moneda": moneda,
        },
        "periodo": periodo,
        "fecha_inicio": inicio.isoformat(),
        "fecha_corte": fin.isoformat(),
        "generado_en": ahora.isoformat(),
        "resumen": {
            "ingresos": _dinero(total_ingresos),
            "egresos": _dinero(total_egresos),
            "flujo_neto": _dinero(total_ingresos - total_egresos),
            "saldo_caja": _dinero(total_caja),
            "cuentas_por_cobrar": _dinero(total_cobrar),
            "fondo_reserva": await saldo_al_corte(session, cid, fin, moneda),
        },
        "recaudacion": {
            "emitido": _dinero(emitido_periodo),
            "cobrado": _dinero(total_ingresos),
            "pendiente": _dinero(pendiente_periodo),
            "unidades_al_dia": len(detalle_unidades) - unidades_deudoras,
            "unidades_deudoras": unidades_deudoras,
            "detalle_unidades": detalle_unidades,
        },
        "ingresos": {
            "total": _dinero(total_ingresos),
            "detalle": detalle_ingresos,
        },
        "egresos": {
            "total": _dinero(total_egresos),
            "detalle": detalle_egresos,
            "reversos": detalle_reversos,
        },
        "caja": {
            "total": _dinero(total_caja),
            "cuentas": cuentas_caja,
        },
        "cuentas_por_cobrar": {
            "total": _dinero(total_cobrar),
            "por_antiguedad": {clave: _dinero(valor) for clave, valor in por_antiguedad.items()},
            "detalle": detalle_cobranza,
        },
        "diferencias": diferencias,
    }

    return {
        "contenido": contenido,
        "diferencias": diferencias,
        "total_ingresos": total_ingresos,
        "total_egresos": total_egresos,
        "total_cuentas_por_cobrar": total_cobrar,
        "saldo_caja": total_caja,
    }
