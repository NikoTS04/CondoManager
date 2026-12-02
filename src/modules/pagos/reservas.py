"""Pagos dirigidos a tarifas de reservas; no participan en cuotas, crédito o mora."""

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.core.errors import APIError
from src.modules.pagos.contabilidad import CERO
from src.modules.pagos.repository import SQLAlchemyPagosRepository
from src.modules.pagos.schemas import ReservaPendienteDTO
from src.modules.reservas.models import CobroReserva, Reserva


async def consultar_reservas_pendientes(session, usuario, departamento_id):
    try:
        async with session.begin():
            depto, condominio = await SQLAlchemyPagosRepository(session).departamento(
                departamento_id, usuario
            )
            reservas = await session.scalars(
                select(Reserva)
                .where(
                    Reserva.departamento_id == depto.id,
                    Reserva.condominio_id == condominio.id,
                    Reserva.moneda == condominio.moneda,
                    Reserva.estado.in_(["CONFIRMADA", "COMPLETADA"]),
                    Reserva.costo_reserva > CERO,
                    ~select(CobroReserva.reserva_id)
                    .where(CobroReserva.reserva_id == Reserva.id)
                    .exists(),
                )
                .order_by(Reserva.fecha_reserva, Reserva.hora_inicio, Reserva.id)
            )
            return [
                ReservaPendienteDTO(
                    reserva_id=r.id,
                    concepto=f"Reserva de {r.area_nombre}",
                    fecha_reserva=r.fecha_reserva,
                    hora_inicio=r.hora_inicio,
                    hora_fin=r.hora_fin,
                    moneda=r.moneda,
                    pendiente=f"{r.costo_reserva:.2f}",
                )
                for r in reservas
            ]
    except SQLAlchemyError as exc:
        raise APIError(
            503, "RESERVAS_PAGO_NO_DISPONIBLES", "No se pudo consultar las reservas por pagar."
        ) from exc


async def seleccionar_reservas(session, ids, depto_id, condominio, monto):
    reservas = list(
        await session.scalars(
            select(Reserva)
            .where(
                Reserva.id.in_(ids),
                Reserva.departamento_id == depto_id,
                Reserva.condominio_id == condominio.id,
            )
            .order_by(Reserva.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    cobradas = list(
        await session.scalars(
            select(CobroReserva.reserva_id).where(CobroReserva.reserva_id.in_(ids))
        )
    )
    if (
        len(reservas) != len(ids)
        or cobradas
        or any(
            r.estado not in {"CONFIRMADA", "COMPLETADA"}
            or r.costo_reserva <= CERO
            or r.moneda != condominio.moneda
            for r in reservas
        )
    ):
        raise APIError(
            409, "RESERVA_NO_PAGABLE", "Actualice las reservas: alguna ya no es pagable."
        )
    if sum((r.costo_reserva for r in reservas), CERO) != monto:
        raise APIError(422, "MONTO_RESERVAS_INVALIDO", "El importe no coincide con las reservas.")
    return reservas
