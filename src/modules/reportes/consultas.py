"""Lecturas administrativas; no ejecutan conciliaciones ni recargos."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.errors import APIError
from src.modules.condominios.models import Condominio, Departamento, Edificio
from src.modules.cuotas.models import CuotaMantenimiento as Cuota
from src.modules.cuotas.models import LoteCuotas
from src.modules.cuotas.presupuestos.models import PresupuestoMensual
from src.modules.egresos.models import CuentaCaja, MovimientoCaja
from src.modules.pagos.calculo_diario import es_diaria
from src.modules.pagos.fondos_models import MovimientoFondoMoras
from src.modules.pagos.models import ComprobantePago
from src.modules.pagos.models_mora import MovimientoImputacionDiaria
from src.modules.reportes.models import CierreMensual, PublicacionBalance
from src.modules.reportes.reserva import saldo_al_corte
from src.modules.reportes.service import _autorizar, _validar_periodo, _verificar_hash
from src.modules.reportes.snapshot import _antiguedad, rango_periodo
from src.shared.decimal_types import Decimal, redondear_moneda
from src.shared.fechas import fecha_lima

CERO = Decimal("0.00")


def mora_pendiente(cuota, cobrada):
    pagado = cobrada if es_diaria(cuota) else cuota.monto_pagado
    return min(cuota.monto_pendiente, max(cuota.monto_mora - pagado, CERO))


async def contexto(db, actor, cid):
    cid = _autorizar(actor, cid, escritura=False)
    condominio = await db.get(Condominio, cid)
    if condominio is None:
        raise APIError(404, "CONDOMINIO_NO_ENCONTRADO", "No existe el condominio.")
    return condominio


def cuotas_contexto(cid):
    return (
        select(Cuota, Departamento.numero, Edificio.nombre_bloque)
        .join(Departamento, Cuota.departamento_id == Departamento.id)
        .join(Edificio, Departamento.edificio_id == Edificio.id)
        .where(Edificio.condominio_id == cid, Cuota.fecha_emision <= fecha_lima())
    )


async def morosidad(
    db: AsyncSession,
    actor: dict,
    cid: UUID,
    *,
    periodo=None,
    edificio_id=None,
    estado="TODOS",
    offset=0,
    limit=25,
):
    await db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    condominio = await contexto(db, actor, cid)
    hoy = fecha_lima()
    consulta = cuotas_contexto(cid)
    pendiente = Cuota.monto_total_exigible - Cuota.monto_pagado
    if periodo:
        _validar_periodo(periodo, solo_formato=True)
        consulta = consulta.where(Cuota.periodo == periodo)
    if edificio_id:
        consulta = consulta.where(Edificio.id == edificio_id)
    if estado == "AL_DIA":
        consulta = consulta.where(pendiente == 0)
    elif estado == "DEUDOR":
        consulta = consulta.where(pendiente > 0)
    elif estado == "EN_MORA":
        consulta = consulta.where(pendiente > 0, Cuota.fecha_vencimiento < hoy)
    datos = consulta.subquery()
    saldo = datos.c.monto_total_exigible - datos.c.monto_pagado
    total = (
        (
            await db.execute(
                select(
                    func.count().label("filas"),
                    func.coalesce(func.sum(saldo), CERO).label("pendiente"),
                    func.coalesce(
                        func.sum(case((datos.c.fecha_vencimiento < hoy, saldo), else_=CERO)), CERO
                    ).label("vencido"),
                    func.coalesce(func.sum(datos.c.monto_total_exigible), CERO).label("exigible"),
                    func.coalesce(func.sum(datos.c.monto_pagado), CERO).label("pagado"),
                )
            )
        )
        .mappings()
        .one()
    )
    filas = (
        await db.execute(
            consulta.order_by(Cuota.fecha_vencimiento, Cuota.id).offset(offset).limit(limit)
        )
    ).all()
    cobradas = dict(
        (
            await db.execute(
                select(
                    MovimientoImputacionDiaria.cuota_id,
                    func.sum(MovimientoImputacionDiaria.importe),
                )
                .where(
                    MovimientoImputacionDiaria.cuota_id.in_([f[0].id for f in filas]),
                    MovimientoImputacionDiaria.componente == "MORA",
                )
                .group_by(MovimientoImputacionDiaria.cuota_id)
            )
        ).all()
    )
    return {
        "moneda": condominio.moneda,
        "fecha_corte": hoy,
        "generado_en": datetime.now(UTC),
        "total_filas": total["filas"],
        "totales": {k: f"{total[k]:.2f}" for k in ("exigible", "pagado", "pendiente", "vencido")},
        "hay_mas": offset + len(filas) < total["filas"],
        "items": [
            {
                "cuota_id": cuota.id,
                "departamento_id": cuota.departamento_id,
                "unidad": f"{edificio} - {numero}",
                "periodo": cuota.periodo,
                "fecha_vencimiento": cuota.fecha_vencimiento,
                "exigible": f"{cuota.monto_total_exigible:.2f}",
                "pagado": f"{cuota.monto_pagado:.2f}",
                "pendiente": f"{cuota.monto_pendiente:.2f}",
                "mora_emitida": f"{cuota.monto_mora:.2f}",
                "mora_pendiente": f"{mora_pendiente(cuota, cobradas.get(cuota.id, CERO)):.2f}",
                "capital_pendiente": f"{cuota.monto_pendiente - mora_pendiente(cuota, cobradas.get(cuota.id, CERO)):.2f}",
                "antiguedad": _antiguedad(cuota.fecha_vencimiento, hoy),
                "estado": "AL_DIA"
                if cuota.monto_pendiente == 0
                else "EN_MORA"
                if cuota.fecha_vencimiento < hoy
                else "DEUDOR",
            }
            for cuota, numero, edificio in filas
        ],
    }


async def indicadores(db, actor, cid, periodo):
    await db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    condominio = await contexto(db, actor, cid)
    _validar_periodo(periodo, solo_formato=True)
    hoy = fecha_lima()
    if periodo > hoy.strftime("%Y-%m"):
        raise APIError(422, "PERIODO_FUTURO", "No se puede consultar un periodo futuro.")
    inicio, fin = rango_periodo(periodo)
    corte = min(fin, hoy)
    datos = cuotas_contexto(cid).subquery()
    exigible, vencido = (
        await db.execute(
            select(
                func.coalesce(func.sum(datos.c.monto_total_exigible), CERO),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                datos.c.fecha_vencimiento < hoy,
                                datos.c.monto_total_exigible - datos.c.monto_pagado,
                            ),
                            else_=CERO,
                        )
                    ),
                    CERO,
                ),
            )
        )
    ).one()
    ingresos = await db.scalar(
        select(func.coalesce(func.sum(ComprobantePago.monto), CERO))
        .join(Departamento, ComprobantePago.departamento_id == Departamento.id)
        .join(Edificio, Departamento.edificio_id == Edificio.id)
        .where(
            Edificio.condominio_id == cid,
            ComprobantePago.estado == "APROBADO",
            ComprobantePago.fecha_operacion.between(inicio, corte),
        )
    )
    egresos, caja = (
        await db.execute(
            select(
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    MovimientoCaja.tipo.in_(("PAGO_EGRESO", "REVERSO_PAGO")),
                                    MovimientoCaja.fecha_operacion >= inicio,
                                ),
                                -MovimientoCaja.importe,
                            ),
                            else_=CERO,
                        )
                    ),
                    CERO,
                ),
                func.coalesce(func.sum(MovimientoCaja.importe), CERO),
            )
            .join(CuentaCaja, MovimientoCaja.cuenta_id == CuentaCaja.id)
            .where(
                MovimientoCaja.condominio_id == cid,
                CuentaCaja.moneda == condominio.moneda,
                MovimientoCaja.fecha_operacion <= corte,
            )
        )
    ).one()
    fondo = await db.scalar(
        select(func.coalesce(func.sum(MovimientoFondoMoras.importe), CERO)).where(
            MovimientoFondoMoras.condominio_id == cid,
            MovimientoFondoMoras.moneda == condominio.moneda,
        )
    )
    return {
        "periodo": periodo,
        "moneda": condominio.moneda,
        "generado_en": datetime.now(UTC),
        "fecha_corte": corte,
        "fecha_deuda": hoy,
        "morosidad_porcentaje": f"{redondear_moneda(vencido / exigible * Decimal('100')):.2f}"
        if exigible
        else None,
        "deuda_vencida": f"{vencido:.2f}",
        "ingresos": f"{ingresos:.2f}",
        "egresos": f"{egresos:.2f}",
        "flujo_neto": f"{ingresos - egresos:.2f}",
        "saldo_caja": f"{caja:.2f}",
        "fondo_moras_disponible": f"{fondo:.2f}",
        "fondo_reserva": await saldo_al_corte(db, cid, hoy, condominio.moneda),
        "fondo_reserva_motivo": "Registro manual demostrativo, sin conciliación bancaria; configura su apertura si aún no tiene saldo.",
    }


async def resumen(db, actor, cid, periodo):
    kpis = await indicadores(db, actor, cid, periodo)
    hoy = fecha_lima()
    pendientes, observados = (
        await db.execute(
            select(
                func.count().filter(ComprobantePago.estado == "EN_REVISION"),
                func.count().filter(ComprobantePago.estado == "OBSERVADO"),
            )
            .join(Departamento, ComprobantePago.departamento_id == Departamento.id)
            .join(Edificio, Departamento.edificio_id == Edificio.id)
            .where(Edificio.condominio_id == cid)
        )
    ).one()
    tiene_deuda = (
        select(Cuota.id)
        .where(
            Cuota.departamento_id == Departamento.id,
            Cuota.fecha_emision <= hoy,
            Cuota.fecha_vencimiento < hoy,
            Cuota.monto_total_exigible > Cuota.monto_pagado,
        )
        .exists()
    )
    activas, inactivas, deudoras = (
        await db.execute(
            select(
                func.count().filter(Departamento.activo.is_(True)),
                func.count().filter(Departamento.activo.is_(False)),
                func.count().filter(and_(Departamento.activo.is_(True), tiene_deuda)),
            )
            .join(Edificio, Departamento.edificio_id == Edificio.id)
            .where(Edificio.condominio_id == cid)
        )
    ).one()
    presupuesto = await db.scalar(
        select(PresupuestoMensual).where(
            PresupuestoMensual.condominio_id == cid, PresupuestoMensual.periodo == periodo
        )
    )
    lote = await db.scalar(
        select(LoteCuotas).where(LoteCuotas.condominio_id == cid, LoteCuotas.periodo == periodo)
    )
    ultimo = (
        await db.execute(
            select(CierreMensual, PublicacionBalance.publicado_en)
            .outerjoin(PublicacionBalance, PublicacionBalance.cierre_id == CierreMensual.id)
            .where(CierreMensual.condominio_id == cid)
            .order_by(CierreMensual.periodo.desc())
            .limit(1)
        )
    ).one_or_none()
    if ultimo:
        _verificar_hash(ultimo[0])
    return {
        "indicadores": kpis,
        "comprobantes_pendientes": pendientes,
        "comprobantes_observados": observados,
        "unidades_activas": activas,
        "unidades_inactivas": inactivas,
        "unidades_deudoras": deudoras,
        "presupuesto": {
            "estado": presupuesto.estado,
            "monto_total": f"{presupuesto.monto_total:.2f}",
            "moneda": presupuesto.moneda,
        }
        if presupuesto
        else None,
        "cuotas_emitidas": lote.total_cuotas_emitidas if lote else 0,
        "ultimo_cierre": {
            "periodo": ultimo[0].periodo,
            "estado": ultimo[0].estado,
            "publicado_en": ultimo[1],
        }
        if ultimo
        else None,
    }
