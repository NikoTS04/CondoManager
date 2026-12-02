"""Endpoints de cierre mensual y balance PDF (REP-03/REP-04)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db_session
from src.core.errors import APIError
from src.core.security import get_current_user
from src.modules.reportes.schemas import (
    CierreMensualDetalle,
    EjecutarCierreRequest,
    ListaCierres,
)
from src.modules.reportes.service import ReportesService

router = APIRouter(tags=["Reportes"])

Session = Annotated[AsyncSession, Depends(get_db_session)]
SessionCierre = Annotated[AsyncSession, Depends(get_db_session, use_cache=False)]
UsuarioActual = Annotated[dict, Depends(get_current_user)]
RUTA_CIERRES = "/condominios/{condominio_id}/reportes/cierres"


@router.get(RUTA_CIERRES, response_model=ListaCierres)
async def listar_cierres(
    condominio_id: UUID,
    actor: UsuarioActual,
    session: Session,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    return await ReportesService(session).listar(actor, condominio_id, offset=offset, limit=limit)


@router.post(RUTA_CIERRES, response_model=CierreMensualDetalle)
async def ejecutar_cierre(
    condominio_id: UUID,
    request: EjecutarCierreRequest,
    actor: UsuarioActual,
    session: SessionCierre,
):
    try:
        return await ReportesService(session).ejecutar(actor, condominio_id, request.periodo)
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) not in {"40001", "23505"}:
            raise
        await session.rollback()
        raise APIError(
            409, "CIERRE_CONCURRENTE", "Otra ejecución cambió el cierre. Consulte y reintente."
        ) from exc


@router.get(RUTA_CIERRES + "/{periodo}", response_model=CierreMensualDetalle)
async def consultar_cierre(
    condominio_id: UUID,
    periodo: str,
    actor: UsuarioActual,
    session: Session,
):
    return await ReportesService(session).consultar(actor, condominio_id, periodo)


@router.get(RUTA_CIERRES + "/{periodo}/balance.pdf")
async def descargar_balance(
    condominio_id: UUID,
    periodo: str,
    actor: UsuarioActual,
    session: Session,
):
    contenido, nombre = await ReportesService(session).pdf(actor, condominio_id, periodo)
    return Response(
        content=contenido,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{nombre}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
