"""Consulta autorizada de obligaciones; no devenga ni concilia pagos."""

from src.modules.pagos.contabilidad import CERO, plan_imputacion
from src.modules.pagos.repository import SQLAlchemyPagosRepository
from src.modules.pagos.schemas import CuotaPendienteDTO, CuotasPendientesDTO
from src.shared.decimal_types import Decimal
from src.shared.fechas import fecha_lima


async def consultar_cuotas_pendientes(session, usuario, departamento_id):
    async with session.begin():
        repo = SQLAlchemyPagosRepository(session)
        _, condominio = await repo.departamento(departamento_id, usuario)
        cuotas = await repo.cuotas(departamento_id)
        # Un plan por cuota evita limitar la consulta al máximo de UN voucher.
        items = []
        hoy = fecha_lima()
        for c in sorted(cuotas, key=lambda c: (c.fecha_vencimiento, c.periodo, c.id)):
            if c.monto_pendiente <= CERO:
                continue
            pagable = plan_imputacion([c], c.monto_pendiente, hoy)["aplicaciones"].get(c.id, CERO)
            if pagable <= CERO:
                continue
            items.append(CuotaPendienteDTO(
                cuota_id=c.id, periodo=c.periodo, concepto=f"Cuota de mantenimiento {c.periodo}",
                fecha_emision=c.fecha_emision, fecha_vencimiento=c.fecha_vencimiento,
                estado=c.estado, monto_total_exigible=f"{c.monto_total_exigible:.2f}",
                monto_pagado=f"{c.monto_pagado:.2f}", monto_pendiente=f"{c.monto_pendiente:.2f}",
                monto_pagable=f"{pagable:.2f}",
            ))
        return CuotasPendientesDTO(
            departamento_id=departamento_id, condominio_id=condominio.id,
            moneda=condominio.moneda,
            total_pendiente=f"{sum((Decimal(c.monto_pendiente) for c in items), CERO):.2f}",
            total_pagable=f"{sum((Decimal(c.monto_pagable) for c in items), CERO):.2f}",
            cuotas=items,
        )
