"""Emisión manual persistente de CON-11, con identidad y contexto obligatorios."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.authorization import contexto_consulta
from src.core.database import get_db_session
from src.core.errors import APIError
from src.core.security import get_current_user
from src.modules.cuotas.consulta import consultar_periodo
from src.modules.cuotas.emision import EmisionCuotasService
from src.modules.cuotas.presupuestos.router import require_presupuesto_user
from src.modules.cuotas.saldos.service import ActorSaldoFavor
from src.modules.cuotas.schemas import (
    CuotasPeriodoResponse,
    EmitirLoteCuotasResponse,
    EmitirLoteRequest,
)
from src.modules.usuarios.departamentos import get_departamentos_portal_repository
from src.modules.usuarios.schemas import DepartamentoPortalDTO

router = APIRouter(prefix="/cuotas", tags=["Cuotas de Mantenimiento"])


@router.get("/departamentos", response_model=list[DepartamentoPortalDTO])
async def departamentos_del_portal(
    user: Annotated[dict[str, Any], Depends(get_current_user)],
    condominio_id: UUID | None = None,
    repository=Depends(get_departamentos_portal_repository),
):
    cid = contexto_consulta(user, condominio_id)
    return await repository.listar(cid, user)


@router.get("/por-periodo", response_model=CuotasPeriodoResponse)
async def cuotas_por_periodo(
    user: Annotated[dict[str, Any], Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session, use_cache=False)],
    response: Response,
    periodo: Annotated[str, Query(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")],
    condominio_id: UUID | None = None,
    departamento_id: UUID | None = None,
):
    cid = contexto_consulta(user, condominio_id)
    if user.get("rol") not in {"SUPERADMIN", "ADMIN_JUNTA", "AUDITOR"}:
        raise APIError(403, "ACCESO_DENEGADO", "La consulta de cuotas del periodo es administrativa.")
    if periodo.startswith("0000-"):
        raise APIError(422, "PERIODO_INVALIDO", "Indique un periodo válido.")
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    return await consultar_periodo(session, cid, periodo, departamento_id)


@router.post("/emitir-lote", response_model=EmitirLoteCuotasResponse, status_code=201)
async def emitir_lote_cuotas(
    request: EmitirLoteRequest,
    user: Annotated[dict[str, Any], Depends(require_presupuesto_user)],
    session: Annotated[AsyncSession, Depends(get_db_session, use_cache=False)],
):
    if not user.get("sub") or not user.get("rol"):
        raise APIError(401, "TOKEN_INVALIDO", "Faltan identidad o rol en el token.")
    if user["rol"] not in {"SUPERADMIN", "ADMIN_JUNTA"}:
        raise APIError(403, "EMISION_ACCESO_DENEGADO", "El rol no puede emitir cuotas.")
    try:
        cid = (
            request.condominio_id
            if user["rol"] == "SUPERADMIN"
            else UUID(str(user.get("condominio_id")))
        )
    except ValueError as exc:
        raise APIError(403, "EMISION_ACCESO_DENEGADO", "Contexto de condominio inválido.") from exc
    return await EmisionCuotasService(session).emitir(
        request, ActorSaldoFavor(str(user["sub"]), user["rol"], cid)
    )
