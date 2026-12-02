"""Fuente de contratos para las alertas de vencimiento (CON-50 sobre CON-49)."""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.proveedores.models import ContratoProveedor


class ContratoVigente(Protocol):
    """Una vigencia activa de un contrato. Una renovación cambia `vigencia` y `fecha_fin`."""

    @property
    def id(self) -> UUID: ...

    @property
    def condominio_id(self) -> UUID: ...

    @property
    def fecha_fin(self) -> date: ...

    @property
    def numero_contrato(self) -> str: ...

    @property
    def vigencia(self) -> str: ...


class FuenteContratos(Protocol):
    async def contratos_vigentes(self, db: AsyncSession) -> Sequence[ContratoVigente]: ...


class FuenteContratosDB:
    """Contratos no cancelados con término vigente; el evaluador aplica los umbrales."""

    async def contratos_vigentes(self, db: AsyncSession) -> Sequence[ContratoVigente]:
        hoy = datetime.now(UTC).date()
        return list(
            await db.scalars(
                select(ContratoProveedor).where(
                    ContratoProveedor.estado != "CANCELADO",
                    ContratoProveedor.fecha_fin >= hoy,
                )
            )
        )


def obtener_fuente_contratos() -> FuenteContratos:
    return FuenteContratosDB()
