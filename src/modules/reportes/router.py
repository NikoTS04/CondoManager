"""Endpoints de cierre mensual y balance PDF (REP-03/REP-04)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db_session
from src.core.errors import APIError
from src.core.security import get_current_user
from src.modules.reportes import consultas, publicaciones, reserva
from src.modules.reportes.schemas import (
    BalancePublicado,
    CierreMensualDetalle,
    DashboardResumen,
    EjecutarCierreRequest,
    Indicadores,
    ListaCierres,
    ListaPublicados,
    ReporteMorosidad,
)
from src.modules.reportes.service import ReportesService

router = APIRouter(tags=["Reportes"])

Session = Annotated[AsyncSession, Depends(get_db_session)]
SessionCierre = Annotated[AsyncSession, Depends(get_db_session, use_cache=False)]
UsuarioActual = Annotated[dict, Depends(get_current_user)]
RUTA_CIERRES = "/condominios/{condominio_id}/reportes/cierres"
RUTA_REPORTES = "/condominios/{condominio_id}/reportes"


@router.get(RUTA_REPORTES + "/resumen", response_model=DashboardResumen)
async def consultar_resumen(
    condominio_id: UUID,
    periodo: str,
    actor: UsuarioActual,
    session: SessionCierre,
    response: Response,
):
    response.headers["Cache-Control"] = "private, no-store"
    return await consultas.resumen(session, actor, condominio_id, periodo)


@router.get(RUTA_REPORTES + "/fondo-reserva", response_model=reserva.FondoDTO)
async def consultar_reserva(
    condominio_id: UUID,
    actor: UsuarioActual,
    session: SessionCierre,
    response: Response,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    response.headers["Cache-Control"] = "private, no-store"
    await session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    return await reserva.consultar(session, actor, condominio_id, offset, limit)


@router.post(RUTA_REPORTES + "/fondo-reserva", response_model=reserva.MovimientoDTO)
async def registrar_reserva(
    condominio_id: UUID,
    datos: reserva.AltaReserva,
    actor: UsuarioActual,
    session: Session,
):
    return await reserva.registrar(session, actor, condominio_id, datos)


@router.post(
    RUTA_REPORTES + "/fondo-reserva/{movimiento_id}/reversos", response_model=reserva.MovimientoDTO
)
async def revertir_reserva(
    condominio_id: UUID,
    movimiento_id: UUID,
    datos: reserva.ReversoReserva,
    actor: UsuarioActual,
    session: Session,
):
    return await reserva.registrar(session, actor, condominio_id, datos, movimiento_id)


@router.get(RUTA_REPORTES + "/morosidad", response_model=ReporteMorosidad)
async def consultar_morosidad(
    condominio_id: UUID,
    actor: UsuarioActual,
    session: SessionCierre,
    response: Response,
    periodo: str | None = None,
    edificio_id: UUID | None = None,
    estado: Literal["TODOS", "AL_DIA", "DEUDOR", "EN_MORA"] = "TODOS",
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await consultas.morosidad(
        session,
        actor,
        condominio_id,
        periodo=periodo,
        edificio_id=edificio_id,
        estado=estado,
        offset=offset,
        limit=limit,
    )


@router.get(RUTA_REPORTES + "/indicadores", response_model=Indicadores)
async def consultar_indicadores(
    condominio_id: UUID,
    periodo: str,
    actor: UsuarioActual,
    session: SessionCierre,
    response: Response,
):
    response.headers["Cache-Control"] = "private, no-store"
    return await consultas.indicadores(session, actor, condominio_id, periodo)


@router.post(RUTA_CIERRES + "/{periodo}/publicar", response_model=BalancePublicado)
async def publicar_balance(
    condominio_id: UUID,
    periodo: str,
    actor: UsuarioActual,
    session: Session,
):
    return await publicaciones.publicar(session, actor, condominio_id, periodo)


@router.get(RUTA_REPORTES + "/publicados", response_model=ListaPublicados)
async def listar_publicados(
    condominio_id: UUID,
    actor: UsuarioActual,
    session: Session,
    response: Response,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await publicaciones.listar_publicados(session, actor, condominio_id, offset, limit)


@router.get(RUTA_REPORTES + "/publicados/{periodo}/balance.pdf")
async def descargar_publicado(
    condominio_id: UUID,
    periodo: str,
    actor: UsuarioActual,
    session: Session,
):
    pdf = await publicaciones.pdf_publicado(session, actor, condominio_id, periodo)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="Balance_Publicado_{periodo}.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )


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
