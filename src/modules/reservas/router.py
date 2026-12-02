"""Router FastAPI para el Dominio de Reservas de Áreas Comunes (Brandon - PROC-04)."""

import logging
import uuid
from datetime import date, time
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import SQLAlchemyError

from src.core.authorization import (
    autorizar_departamento,
    contexto_consulta,
)
from src.core.errors import APIError
from src.core.security import get_current_user
from src.modules.pagos.solvencia import get_solvencia_service
from src.modules.reservas.areas.repository import AreasRepository, get_areas_repository
from src.modules.reservas.areas.service import AreasService
from src.modules.reservas.cancelaciones import get_cancelaciones_service
from src.modules.reservas.disponibilidad import DisponibilidadService, get_disponibilidad_repository
from src.modules.reservas.persistencia import ReservasPersistentesService
from src.modules.reservas.repository import ReservasRepository
from src.modules.reservas.schemas import (
    AreaComunDTO,
    CancelarReservaRequest,
    CancelarReservaResponse,
    CrearReservaRequest,
    ErrorResponse,
    HorarioOcupado,
    ReservaAgendaItem,
    ReservaResponseDTO,
)
from src.modules.reservas.service import (
    AreaInactivaException,
    ConflictoHorarioException,
    DeudaMoraActivaException,
    HorarioInvalidoException,
    ReservasService,
)
from src.modules.usuarios.departamentos import get_departamentos_portal_repository

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Reservas de Áreas Comunes"])

# ============================================================================
# Endpoints de Áreas Comunes
# ============================================================================


@router.get(
    "/areas",
    response_model=List[AreaComunDTO],
    status_code=status.HTTP_200_OK,
    summary="Catálogo de áreas comunes activas",
)
async def listar_areas(
    user: dict = Depends(get_current_user),
    condominio_id: uuid.UUID | None = None,
    areas_repository=Depends(get_areas_repository),
):
    """Retorna las áreas comunes disponibles para reserva en el condominio."""
    return await AreasService(areas_repository).catalogo(user, condominio_id)


@router.get(
    "/areas/{area_id}/disponibilidad",
    response_model=List[HorarioOcupado],
    summary="Horarios ocupados del área sin datos de otros residentes",
    responses={503: {"model": ErrorResponse, "description": "Calendario no disponible."}},
)
async def disponibilidad_area(
    area_id: uuid.UUID,
    fecha: date,
    response: Response,
    user: dict = Depends(get_current_user),
    areas_repository=Depends(get_areas_repository),
    disponibilidad=Depends(get_disponibilidad_repository),
):
    DisponibilidadService.validar_fecha(fecha)
    area = await AreasService(areas_repository).publica(area_id, user)
    persistidas = await disponibilidad.reservas_confirmadas(area_id, area.condominio_id, fecha)
    response.headers["Cache-Control"] = "no-store"
    return DisponibilidadService.horarios_ocupados(
        fecha, persistidas, area.hora_apertura, area.hora_cierre
    )


# ============================================================================
# Endpoints de Reservas
# ============================================================================


@router.get(
    "/reservas",
    response_model=List[ReservaResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Consultar reservas y disponibilidad por área y fecha",
    responses={503: {"model": ErrorResponse, "description": "Historial SQL no disponible."}},
)
async def listar_reservas(
    area_id: Optional[uuid.UUID] = Query(None, description="ID del área común a consultar"),
    fecha: Optional[date] = Query(None, description="Fecha específica para filtrar reservas"),
    condominio_id: uuid.UUID | None = None,
    user: dict = Depends(get_current_user),
    areas_repository=Depends(get_areas_repository),
    cancelaciones=Depends(get_cancelaciones_service),
):
    """Permite a los residentes ver los horarios ocupados de un área común."""
    cid = contexto_consulta(user, condominio_id)
    if area_id is not None:
        await AreasService(areas_repository).verificar_historial(area_id, user)
    return await cancelaciones.historial(cid, user, area_id, fecha)


@router.get(
    "/reservas/agenda",
    response_model=List[ReservaAgendaItem],
    status_code=status.HTTP_200_OK,
    summary="Agenda compartida de horarios reservados y bloqueados del condominio",
    responses={503: {"model": ErrorResponse, "description": "Agenda no disponible."}},
)
async def listar_agenda_reservas(
    response: Response,
    area_id: Optional[uuid.UUID] = Query(None, description="Filtrar por un área común específica"),
    fecha_desde: Optional[date] = Query(
        None, description="Fecha inicial de consulta en hora de Lima (por defecto hoy)"
    ),
    fecha_hasta: Optional[date] = Query(
        None, description="Fecha final de consulta en hora de Lima (por defecto +30 días)"
    ),
    condominio_id: uuid.UUID | None = None,
    user: dict = Depends(get_current_user),
    areas_repository=Depends(get_areas_repository),
    disponibilidad=Depends(get_disponibilidad_repository),
):
    """Muestra a todos los residentes autorizados las reservas confirmadas y bloqueos sin datos privados."""
    cid = contexto_consulta(user, condominio_id)
    desde, hasta = DisponibilidadService.resolver_rango_agenda(fecha_desde, fecha_hasta)
    areas_service = AreasService(areas_repository)
    if area_id is not None:
        areas = [await areas_service.publica(area_id, user, condominio_id=cid)]
    else:
        areas = await areas_service.catalogo(user, cid)
    reservas, bloqueos = await disponibilidad.ocupaciones_rango(
        cid, [area.id for area in areas], desde, hasta
    )
    departamentos_propios = {
        str(v["departamento_id"])
        for v in user.get("departamentos", [])
        if v.get("es_activo", True) and v.get("departamento_id") is not None
    }
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    return DisponibilidadService.construir_agenda(
        areas, reservas, bloqueos, desde, hasta, departamentos_propios
    )


def get_areas_reserva_repository(solvencia=Depends(get_solvencia_service)):
    # Catalogo y solvencia comparten los locks de una sola transaccion financiera.
    return AreasRepository(solvencia.session)


def get_creacion_reservas_repository(solvencia=Depends(get_solvencia_service)):
    # CON-41/43 y CON-46 comparten transacción y orden de locks.
    return ReservasRepository(solvencia.session)


@router.post(
    "/reservas",
    response_model=ReservaResponseDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Solicitud de reserva de área común (con filtro de solvencia)",
    responses={503: {"model": ErrorResponse, "description": "Creación SQL no disponible."}},
)
async def crear_reserva(
    request: CrearReservaRequest,
    user: dict = Depends(get_current_user),
    solvencia=Depends(get_solvencia_service),
    repository=Depends(get_departamentos_portal_repository),
    areas_repository=Depends(get_areas_reserva_repository),
    reservas_repository=Depends(get_creacion_reservas_repository),
):
    """Crea una reserva validando la solvencia financiera del departamento y la disponibilidad de horario."""
    autorizar_departamento(user, request.departamento_id, request.condominio_id, escritura=True)
    try:
        async with solvencia.para_reserva(request, user) as evaluacion:
            # 1. Comprobar existencia del área
            area = (
                await AreasService(areas_repository).publica(
                    request.area_id,
                    user,
                    bloquear=True,
                    condominio_id=request.condominio_id,
                )
            ).model_dump()
            area["hora_apertura"] = time.fromisoformat(area["hora_apertura"])
            area["hora_cierre"] = time.fromisoformat(area["hora_cierre"])

            # 2. Validar la unidad activa y su edificio; la solvencia usa deuda real.
            depto = await repository.obtener(request.departamento_id)
            if not depto:
                raise HTTPException(404, detail={"error_code": "DEPARTAMENTO_NO_ENCONTRADO"})
            if depto["condominio_id"] != request.condominio_id or not depto["activo"]:
                raise HTTPException(403, detail={"error_code": "ACCESO_DENEGADO"})
            if area["edificio_id"] is not None and area["edificio_id"] != depto["edificio_id"]:
                raise HTTPException(
                    403,
                    detail={
                        "error_code": "ACCESO_DENEGADO",
                        "mensaje": "La unidad no pertenece al edificio del área.",
                    },
                )
            persistidas = await areas_repository.ocupaciones(
                request.area_id, request.condominio_id, request.fecha_reserva
            )
            ocupados = DisponibilidadService.horarios_ocupados(
                request.fecha_reserva,
                persistidas,
                area["hora_apertura"].isoformat(),
                area["hora_cierre"].isoformat(),
            )
            existentes = [
                {
                    "area_id": request.area_id,
                    "fecha_reserva": request.fecha_reserva,
                    "estado": "CONFIRMADA",
                    "hora_inicio": time.fromisoformat(h.hora_inicio),
                    "hora_fin": time.fromisoformat(h.hora_fin),
                }
                for h in ocupados
            ]

            async def auditor(a):
                await solvencia.repo.auditar(
                    user,
                    request.condominio_id,
                    request.departamento_id,
                    a.accion_ejecutada,
                    a.motivo,
                    a.estado_anterior,
                    a.estado_posterior,
                )

            reserva_dto = await ReservasService.procesar_reserva_persistente(
                request=request,
                area=area,
                estado_financiero_depto="AL_DIA",
                saldo_mora_depto=evaluacion.saldo_vencido,
                repository=reservas_repository,
                usuario_id=uuid.UUID(user["sub"]),
                reservas_existentes=existentes,
                auditor=auditor,
            )
            # Evento durable en la misma transacción que la reserva y su auditoría.
            guardada = await reservas_repository.obtener_por_id(reserva_dto.id)
            ReservasPersistentesService(solvencia).evento(
                guardada, "ReservaConfirmadaEvent", reserva_dto.area_nombre
            )
            await solvencia.session.flush()
        return reserva_dto

    except DeudaMoraActivaException as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error_code": exc.error_code,
                "mensaje": exc.mensaje,
                "detalles": {
                    "departamento_id": exc.departamento_id,
                    "saldo_vencido": str(exc.saldo_vencido),
                },
            },
        )
    except ConflictoHorarioException as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error_code": exc.error_code,
                "mensaje": exc.mensaje,
                "detalles": {"area_id": exc.area_id, "fecha": str(exc.fecha)},
            },
        )
    except HorarioInvalidoException as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": exc.error_code, "mensaje": exc.mensaje},
        )
    except AreaInactivaException as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error_code": exc.error_code, "mensaje": exc.mensaje},
        )
    except SQLAlchemyError as exc:
        logger.exception("Fallo SQL al confirmar la reserva")
        raise APIError(
            503,
            "RESERVA_NO_DISPONIBLE",
            "No se pudo confirmar la reserva. Intente nuevamente más tarde.",
        ) from exc


@router.post(
    "/reservas/{reserva_id}/cancelar",
    response_model=CancelarReservaResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancelar una reserva confirmada",
    responses={503: {"model": ErrorResponse, "description": "Cancelación no disponible."}},
)
async def cancelar_reserva(
    reserva_id: uuid.UUID,
    request: Optional[CancelarReservaRequest] = None,
    user: dict = Depends(get_current_user),
    cancelaciones=Depends(get_cancelaciones_service),
):
    """Permite al residente o administrador cancelar una reserva con al menos 24h de anticipación."""
    return await cancelaciones.cancelar(reserva_id, request or CancelarReservaRequest(), user)
