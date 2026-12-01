"""Lectura administrativa de cuotas, sin sustituir los importes por estimaciones."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.errors import APIError
from src.modules.condominios.models import Condominio, Departamento, Edificio
from src.modules.cuotas.models import CuotaMantenimiento, LoteCuotas
from src.modules.cuotas.schemas import CuotaPeriodoItem, CuotasPeriodoResponse


async def consultar_periodo(
    session: AsyncSession, cid: UUID, periodo: str, departamento_id: UUID | None = None
) -> CuotasPeriodoResponse:
    async with session.begin():
        # La emisión bloquea esta misma raíz en exclusivo. SHARE evita observar
        # lote ausente seguido de cuotas recién confirmadas en otra transacción.
        condominio = await session.scalar(
            select(Condominio).where(Condominio.id == cid).with_for_update(read=True)
        )
        if condominio is None:
            raise APIError(404, "CONDOMINIO_NO_ENCONTRADO", "No existe el condominio.")
        lote = await session.scalar(
            select(LoteCuotas).where(LoteCuotas.condominio_id == cid, LoteCuotas.periodo == periodo)
        )
        filas = (
            await session.execute(
                select(CuotaMantenimiento, Departamento, Edificio)
                .join(Departamento, CuotaMantenimiento.departamento_id == Departamento.id)
                .join(Edificio, Departamento.edificio_id == Edificio.id)
                .where(Edificio.condominio_id == cid, CuotaMantenimiento.periodo == periodo)
                .order_by(Edificio.nombre_bloque, Departamento.numero, Departamento.id)
            )
        ).all()
        return CuotasPeriodoResponse(
            condominio_id=cid,
            periodo=periodo,
            moneda=condominio.moneda,
            emitido=lote is not None or bool(filas),
            lote_id=lote.id if lote else None,
            fecha_emision=lote.fecha_emision if lote else None,
            total_cuotas=len(filas),
            cuotas=[
                CuotaPeriodoItem(
                    cuota_id=c.id,
                    departamento_id=d.id,
                    departamento_numero=d.numero,
                    edificio_id=e.id,
                    edificio_nombre=e.nombre_bloque,
                    coeficiente=f"{d.coeficiente_participacion:.4f}",
                    monto_total_exigible=f"{c.monto_total_exigible:.2f}",
                    monto_pagado=f"{c.monto_pagado:.2f}",
                    monto_pendiente=f"{c.monto_pendiente:.2f}",
                    estado=c.estado,
                )
                for c, d, e in filas
                if departamento_id is None or d.id == departamento_id
            ],
        )
