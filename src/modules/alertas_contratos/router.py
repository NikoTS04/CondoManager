"""Rutas de consulta de alertas de contratos (CON-50)."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.authorization import autorizar_condominio, denegar
from src.core.database import get_db_session
from src.core.security import get_current_user
from src.modules.alertas_contratos.schemas import AvisoContratoDTO
from src.modules.alertas_contratos.service import listar_avisos

router = APIRouter(tags=["Proveedores y Contratos"])

ROLES_LECTURA = {"SUPERADMIN", "ADMIN_JUNTA", "AUDITOR"}


@router.get(
    "/condominios/{cid}/avisos-contratos",
    response_model=list[AvisoContratoDTO],
    summary="Listar alertas vigentes de vencimiento de contratos (CON-50)",
)
async def listar_avisos_contratos(
    cid: UUID,
    actor: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    cid = autorizar_condominio(actor, cid)
    if actor.get("rol") not in ROLES_LECTURA:
        denegar("Solo administración y auditoría consultan alertas de contratos.")
    return await listar_avisos(db, cid)
