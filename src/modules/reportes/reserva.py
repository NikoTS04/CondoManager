"""Fondo manual demostrativo, independiente de ingresos y caja."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text

from src.core.errors import APIError
from src.modules.condominios.models import Condominio
from src.modules.egresos.schemas import DineroNoNegativo, TextoNoVacio
from src.modules.reportes.models import MovimientoReserva
from src.shared.decimal_types import Decimal
from src.shared.fechas import fecha_lima

CERO = Decimal("0.00")
MAXIMO = Decimal("9999999999.99")


class ReversoReserva(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fecha: date
    descripcion: TextoNoVacio = Field(max_length=500)
    clave: UUID


class AltaReserva(ReversoReserva):
    tipo: Literal["APERTURA", "APORTE", "USO"]
    monto: DineroNoNegativo


class MovimientoDTO(BaseModel):
    id: UUID
    tipo: str
    importe: str
    fecha: date
    descripcion: str
    original_id: UUID | None
    creado_en: datetime


class FondoDTO(BaseModel):
    configurado: bool
    moneda: str
    fecha_inicio: date | None
    saldo: str | None
    items: list[MovimientoDTO]
    hay_mas: bool


def representar(m):
    return {
        k: getattr(m, k) for k in ("id", "tipo", "fecha", "descripcion", "original_id", "creado_en")
    } | {"importe": f"{m.importe:.2f}"}


async def saldo_al_corte(db, cid, corte, moneda=None):
    apertura = await db.scalar(
        select(MovimientoReserva).where(
            MovimientoReserva.condominio_id == cid, MovimientoReserva.tipo == "APERTURA"
        )
    )
    if apertura is None or apertura.fecha > corte:
        return None
    if moneda is not None and apertura.moneda != moneda:
        raise APIError(409, "RESERVA_MONEDA_INCOMPATIBLE", "La moneda del fondo no coincide.")
    saldo = await db.scalar(
        select(func.coalesce(func.sum(MovimientoReserva.importe), CERO)).where(
            MovimientoReserva.condominio_id == cid, MovimientoReserva.fecha <= corte
        )
    )
    return f"{saldo:.2f}"


async def consultar(db, actor, cid, offset=0, limit=25):
    from src.modules.reportes.service import _autorizar

    _autorizar(actor, cid, escritura=False)
    condominio = await db.get(Condominio, cid)
    if condominio is None:
        raise APIError(404, "CONDOMINIO_NO_ENCONTRADO", "No existe el condominio.")
    filas = list(
        await db.scalars(
            select(MovimientoReserva)
            .where(MovimientoReserva.condominio_id == cid)
            .order_by(
                MovimientoReserva.fecha.desc(),
                MovimientoReserva.creado_en.desc(),
                MovimientoReserva.id.desc(),
            )
            .offset(offset)
            .limit(limit + 1)
        )
    )
    apertura = await db.scalar(
        select(MovimientoReserva.fecha).where(
            MovimientoReserva.condominio_id == cid, MovimientoReserva.tipo == "APERTURA"
        )
    )
    return {
        "configurado": apertura is not None,
        "moneda": condominio.moneda,
        "fecha_inicio": apertura,
        "saldo": await saldo_al_corte(db, cid, fecha_lima(), condominio.moneda),
        "items": [representar(m) for m in filas[:limit]],
        "hay_mas": len(filas) > limit,
    }


def validar_historia(filas, fecha, importe):
    por_fecha = {}
    for dia, valor in [*filas, (fecha, importe)]:
        por_fecha[dia] = por_fecha.get(dia, CERO) + valor
    saldo = CERO
    for dia in sorted(por_fecha):
        saldo += por_fecha[dia]
        if saldo < 0:
            raise APIError(409, "RESERVA_SALDO_INSUFICIENTE", "El movimiento deja saldo negativo.")
        if saldo > MAXIMO:
            raise APIError(409, "RESERVA_LIMITE_EXCEDIDO", "El saldo supera el límite permitido.")
    return saldo


async def registrar(db, actor, cid, datos, original_id=None):
    from src.modules.reportes.service import _auditar, _autorizar, _hash_contenido

    _autorizar(actor, cid, escritura=True)
    # Mismo bloqueo que cierres/publicaciones: evita bifurcar su auditoría.
    await db.execute(text("LOCK TABLE cierres_mensuales IN SHARE ROW EXCLUSIVE MODE"))
    condominio = await db.get(Condominio, cid)
    if condominio is None:
        raise APIError(404, "CONDOMINIO_NO_ENCONTRADO", "No existe el condominio.")
    firma = _hash_contenido(
        {
            "entrada": datos.model_dump(mode="json"),
            "original_id": str(original_id) if original_id else None,
        }
    )
    previo = await db.scalar(
        select(MovimientoReserva).where(
            MovimientoReserva.condominio_id == cid, MovimientoReserva.clave == datos.clave
        )
    )
    if previo is not None:
        if previo.hash_solicitud != firma:
            raise APIError(409, "IDEMPOTENCIA_CONFLICTO", "La clave se usó con otros datos.")
        return representar(previo)
    apertura = await db.scalar(
        select(MovimientoReserva).where(
            MovimientoReserva.condominio_id == cid, MovimientoReserva.tipo == "APERTURA"
        )
    )
    if apertura is not None and apertura.moneda != condominio.moneda:
        raise APIError(409, "RESERVA_MONEDA_INCOMPATIBLE", "La moneda del fondo no coincide.")
    if datos.fecha > fecha_lima() or (apertura and datos.fecha < apertura.fecha):
        raise APIError(
            422, "RESERVA_FECHA_INVALIDA", "Fecha futura o anterior al inicio del fondo."
        )
    if original_id is not None:
        original = await db.scalar(
            select(MovimientoReserva).where(
                MovimientoReserva.id == original_id, MovimientoReserva.condominio_id == cid
            )
        )
        if original is None:
            raise APIError(404, "RESERVA_MOVIMIENTO_NO_ENCONTRADO", "No existe el movimiento.")
        existe = await db.scalar(
            select(MovimientoReserva.id).where(MovimientoReserva.original_id == original_id)
        )
        if original.tipo == "REVERSO" or existe:
            raise APIError(409, "RESERVA_REVERSO_INVALIDO", "No se puede revertir este movimiento.")
        if datos.fecha < original.fecha:
            raise APIError(
                422, "RESERVA_FECHA_INVALIDA", "El reverso no puede anteceder al original."
            )
        tipo, importe = "REVERSO", -original.importe
    else:
        tipo = datos.tipo
        if (tipo == "APERTURA" and apertura) or (tipo != "APERTURA" and not apertura):
            raise APIError(
                409, "RESERVA_APERTURA_INVALIDA", "Configura una única apertura primero."
            )
        if tipo != "APERTURA" and datos.monto == 0:
            raise APIError(422, "RESERVA_MONTO_INVALIDO", "El importe debe ser positivo.")
        importe = -datos.monto if tipo == "USO" else datos.monto
    historial = (
        await db.execute(
            select(MovimientoReserva.fecha, MovimientoReserva.importe).where(
                MovimientoReserva.condominio_id == cid
            )
        )
    ).all()
    saldo = validar_historia(historial, datos.fecha, importe)
    movimiento = MovimientoReserva(
        condominio_id=cid,
        moneda=condominio.moneda,
        tipo=tipo,
        importe=importe,
        fecha=datos.fecha,
        descripcion=datos.descripcion,
        actor_id=UUID(str(actor["sub"])),
        clave=datos.clave,
        hash_solicitud=firma,
        original_id=original_id,
    )
    db.add(movimiento)
    await db.flush()
    await _auditar(
        db,
        actor,
        cid,
        "FONDO_RESERVA_" + tipo,
        {"saldo": f"{saldo - importe:.2f}"},
        {"saldo": f"{saldo:.2f}", "movimiento_id": str(movimiento.id)},
        datos.descripcion,
    )
    return representar(movimiento)
