"""Guardas comunes: el llamador posee la transacción y el lock financiero de la unidad."""

from collections import Counter
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError

from src.core.errors import APIError
from src.modules.pagos.coberturas_models import BloqueoPago, OperacionPago
from src.modules.pagos.models import ComprobantePago
from src.modules.pagos.repository import SQLAlchemyPagosRepository
from src.modules.pagos.schemas import CoberturaPagoDTO, CoberturasPagoResponse

ACTIVOS = ("EN_REVISION", "OBSERVADO")


def destinos(pago):
    if pago.cargos_incidencia_ids:
        return "INCIDENCIAS", {str(id) for id in pago.cargos_incidencia_ids}
    if pago.reserva_ids:
        return "RESERVAS", {str(id) for id in pago.reserva_ids}
    return "CUOTAS", {str(pago.departamento_id)}


async def activos_unidad(session, departamento_id):
    return list(await session.scalars(select(ComprobantePago).where(
        ComprobantePago.departamento_id == departamento_id,
        ComprobantePago.estado.in_(ACTIVOS),
    ).order_by(ComprobantePago.creado_en, ComprobantePago.id)))


async def verificar_cobertura(session, pago, excluir=None, *, aprobacion=False):
    tipo, elegidos = destinos(pago)
    for previo in await activos_unidad(session, pago.departamento_id):
        if previo.id == excluir:
            continue
        grupo, cubiertos = destinos(previo)
        if tipo == grupo and elegidos & cubiertos:
            raise APIError(
                409, "COBERTURA_EN_CONFLICTO" if aprobacion else "PAGO_PENDIENTE_REVISION",
                "La obligación ya tiene un comprobante esperando revisión de Junta."
                if previo.estado == "EN_REVISION" else "Subsana el comprobante observado de esta obligación.",
                detalles={"comprobante_id": str(previo.id), "estado": previo.estado, "tipo": tipo},
            )


async def reservar_cobertura(session, comprobante):
    tipo, ids = destinos(comprobante)
    existentes = list(await session.scalars(select(BloqueoPago).where(
        BloqueoPago.comprobante_id == comprobante.id, BloqueoPago.activo.is_(True),
    )))
    cubiertos = {str(b.cargo_id or b.reserva_id or b.departamento_id) for b in existentes}
    for destino in sorted(ids - cubiertos):
        session.add(BloqueoPago(
            comprobante_id=comprobante.id, departamento_id=comprobante.departamento_id, tipo=tipo,
            cargo_id=UUID(destino) if tipo == "INCIDENCIAS" else None,
            reserva_id=UUID(destino) if tipo == "RESERVAS" else None, activo=True,
        ))
    await session.flush()


async def liberar_cobertura(session, comprobante_id):
    await session.execute(update(BloqueoPago).where(
        BloqueoPago.comprobante_id == comprobante_id, BloqueoPago.activo.is_(True),
    ).values(activo=False))


async def consultar_coberturas(session, usuario, departamento_id):
    try:
        async with session.begin():
            await SQLAlchemyPagosRepository(session).departamento(departamento_id, usuario)
            filas = []
            for pago in await activos_unidad(session, departamento_id):
                tipo, ids = destinos(pago)
                filas.extend(CoberturaPagoDTO(
                    tipo=tipo, obligacion_id=id, comprobante_id=pago.id, estado=pago.estado,
                ) for id in sorted(ids))
            frecuencias = Counter((fila.tipo, fila.obligacion_id) for fila in filas)
            for fila in filas:
                fila.conflicto = frecuencias[fila.tipo, fila.obligacion_id] > 1
            return CoberturasPagoResponse(departamento_id=departamento_id, coberturas=filas)
    except SQLAlchemyError as exc:
        raise APIError(503, "COBERTURA_NO_DISPONIBLE", "No pudimos consultar los pagos en revisión.") from exc


def numero_normalizado(numero):
    return "".join(numero.split()).lstrip("0") or "0"


async def buscar_operacion(session, condominio_id, banco, fecha, numero):
    normalizado = numero_normalizado(numero)
    operacion = await session.get(OperacionPago, (condominio_id, banco, fecha, normalizado))
    if operacion is not None:
        return await session.get(ComprobantePago, operacion.comprobante_id)
    # Históricos ambiguos no adoptados por la migración también quedan protegidos.
    from src.modules.condominios.models import Departamento, Edificio
    return await session.scalar(select(ComprobantePago).join(
        Departamento, ComprobantePago.departamento_id == Departamento.id,
    ).join(Edificio, Departamento.edificio_id == Edificio.id).where(
        Edificio.condominio_id == condominio_id, ComprobantePago.banco_origen == banco,
        ComprobantePago.fecha_operacion == fecha,
        func.coalesce(func.nullif(func.ltrim(func.regexp_replace(
            ComprobantePago.numero_operacion, "[[:space:]]", "", "g",
        ), "0"), ""), "0") == normalizado,
    ).order_by(ComprobantePago.creado_en, ComprobantePago.id).limit(1))
