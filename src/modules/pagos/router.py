"""API compatible de pagos con PostgreSQL y evidencia local privada."""

from datetime import date
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Header, Query, Response
from fastapi.responses import FileResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.authorization import autorizar_condominio
from src.core.database import get_db_session
from src.core.errors import APIError, ErrorResponse
from src.core.security import get_current_user, require_role
from src.modules.incidencias.reparto import CargoDTO, RepartosService
from src.modules.pagos.canales import catalogo_canales
from src.modules.pagos.coberturas import consultar_coberturas
from src.modules.pagos.cuotas_pendientes import consultar_cuotas_pendientes
from src.modules.pagos.persistencia import get_pagos_service
from src.modules.pagos.reservas import consultar_reservas_pendientes
from src.modules.pagos.schemas import (
    CanalPagoDTO,
    CoberturasPagoResponse,
    ComprobantePagoDTO,
    ComprobanteRecibidoResponse,
    ConciliacionResultResponse,
    ConciliarPagoRequest,
    CuotasPendientesDTO,
    EvaluarMorasRequest,
    PagoEnLineaRequest,
    ReportarPagoFormulario,
    ReportarPagoSimuladoRequest,
    ReservaPendienteDTO,
    SolvenciaResponse,
    SubsanarVoucherRequest,
)
from src.modules.pagos.solvencia import get_solvencia_service

router = APIRouter(tags=["Pagos y Conciliación"])

ESTADOS_COMPROBANTE_VALIDOS = {"EN_REVISION", "APROBADO", "OBSERVADO", "RECHAZADO"}


@router.get("/pagos/canales", response_model=list[CanalPagoDTO])
async def listar_canales_pago(user: dict = Depends(get_current_user)):
    return catalogo_canales()


@router.get("/pagos/coberturas", response_model=CoberturasPagoResponse)
async def cobertura_pagos(
    departamento_id: UUID, response: Response,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session, use_cache=False),
):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    return await consultar_coberturas(session, user, departamento_id)


@router.post("/pagos/en-linea", response_model=ComprobanteRecibidoResponse, status_code=202,
             responses={200: {"model": ComprobanteRecibidoResponse}, 503: {"model": ErrorResponse}})
async def pago_en_linea(
    request: PagoEnLineaRequest, response: Response,
    clave: Annotated[UUID, Header(alias="Idempotency-Key")],
    user: dict = Depends(get_current_user), service=Depends(get_pagos_service),
):
    try:
        resultado, creado = await service.checkout(request, clave, user)
        response.status_code = 202 if creado else 200
        return resultado
    except SQLAlchemyError as exc:
        raise APIError(503, "PAGO_NO_DISPONIBLE", "No se pudo confirmar el pago. Reintenta con la misma clave.") from exc


@router.get("/pagos/cuotas-pendientes", response_model=CuotasPendientesDTO)
async def listar_cuotas_pendientes(
    departamento_id: UUID,
    response: Response,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session, use_cache=False),
):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    return await consultar_cuotas_pendientes(session, user, departamento_id)


@router.get("/pagos/cargos-incidencias", response_model=list[CargoDTO])
async def listar_cargos_incidencias(
    departamento_id: UUID,
    response: Response,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session, use_cache=False),
):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    return await RepartosService(session).cargos(user, departamento_id)


@router.get("/pagos/comprobantes", response_model=list[ComprobantePagoDTO])
async def listar_comprobantes(
    response: Response,
    user: dict = Depends(get_current_user),
    condominio_id: UUID | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    departamento_id: UUID | None = None,
    banco: str | None = Query(None, min_length=1, max_length=30),
    estado: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service=Depends(get_pagos_service),
):
    if banco is not None:
        banco = banco.strip()
        if not banco:
            raise APIError(422, "BANCO_INVALIDO", "Indique un banco.")
    if fecha_desde is not None and fecha_hasta is not None and fecha_desde > fecha_hasta:
        raise APIError(
            422,
            "RANGO_FECHAS_INVALIDO",
            "La fecha_desde no puede ser posterior a fecha_hasta.",
        )
    if estado is not None:
        estado_normalizado = estado.strip().upper()
        if estado_normalizado not in ESTADOS_COMPROBANTE_VALIDOS:
            raise APIError(
                422,
                "ESTADO_INVALIDO",
                f"El estado debe ser uno de: {', '.join(sorted(ESTADOS_COMPROBANTE_VALIDOS))}.",
            )
        estado = estado_normalizado
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    return await service.listar(
        user,
        condominio_id=condominio_id,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        departamento_id=departamento_id,
        banco=banco,
        estado=estado,
        limit=limit,
        offset=offset,
    )


@router.get("/pagos/reservas-pendientes", response_model=list[ReservaPendienteDTO])
async def listar_reservas_pendientes(
    departamento_id: UUID,
    response: Response,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session, use_cache=False),
):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    return await consultar_reservas_pendientes(session, user, departamento_id)


@router.post(
    "/pagos/pasarela-simulada",
    response_model=ComprobanteRecibidoResponse,
    status_code=202,
    responses={200: {"model": ComprobanteRecibidoResponse}, 503: {"model": ErrorResponse}},
)
async def reportar_pago_simulado(
    request: ReportarPagoSimuladoRequest,
    response: Response,
    user: dict = Depends(get_current_user),
    service=Depends(get_pagos_service),
):
    try:
        resultado, creado = await service.reportar_simulado(request, user)
        response.status_code = 202 if creado else 200
        return resultado
    except SQLAlchemyError as exc:
        raise APIError(
            503, "PAGO_NO_DISPONIBLE", "No se pudo confirmar el reporte de pago."
        ) from exc


@router.get("/pagos/solvencia/{departamento_id}", response_model=SolvenciaResponse)
async def consultar_solvencia(
    departamento_id: UUID,
    user: dict = Depends(get_current_user),
    service=Depends(get_solvencia_service),
):
    return await service.consultar(departamento_id, user)


@router.post(
    "/pagos/reportar",
    response_model=ComprobanteRecibidoResponse,
    status_code=202,
    responses={200: {"model": ComprobanteRecibidoResponse}, 503: {"model": ErrorResponse}},
)
async def reportar_pago(
    request: Annotated[ReportarPagoFormulario, Form(media_type="multipart/form-data")],
    response: Response,
    user: dict = Depends(get_current_user),
    service=Depends(get_pagos_service),
):
    try:
        resultado, creado = await service.reportar(request, request.archivo_voucher, user)
        response.status_code = 202 if creado else 200
        return resultado
    finally:
        await request.archivo_voucher.close()


@router.put(
    "/pagos/{comprobante_id}/voucher",
    response_model=ComprobanteRecibidoResponse,
    status_code=202,
    responses={503: {"model": ErrorResponse}},
)
async def subsanar_voucher(
    comprobante_id: UUID,
    request: Annotated[SubsanarVoucherRequest, Form(media_type="multipart/form-data")],
    user: dict = Depends(get_current_user),
    service=Depends(get_pagos_service),
):
    try:
        return await service.subsanar(comprobante_id, request.archivo_voucher, user)
    finally:
        await request.archivo_voucher.close()


@router.get(
    "/pagos/{comprobante_id}/voucher",
    response_class=FileResponse,
    responses={
        200: {
            "description": "Evidencia privada de la unidad autorizada",
            "headers": {"Cache-Control": {"schema": {"type": "string", "const": "no-store"}}},
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in ("image/png", "image/jpeg", "application/pdf")
            },
        },
    },
)
async def descargar_voucher(
    comprobante_id: UUID,
    user: dict = Depends(get_current_user),
    service=Depends(get_pagos_service),
    disposicion: Literal["inline", "attachment"] = "attachment",
    evidencia_id: UUID | None = None,
):
    if evidencia_id is None:
        ruta, nombre = await service.voucher(comprobante_id, user)
    else:
        ruta, nombre = await service.voucher(comprobante_id, user, evidencia_id)
    if isinstance(ruta, bytes):
        return Response(
            content=ruta,
            media_type={".png": "image/png", ".jpg": "image/jpeg", ".pdf": "application/pdf"}[
                Path(nombre).suffix
            ],
            headers={
                "Cache-Control": "private, no-store",
                "Content-Disposition": f'{disposicion}; filename="{nombre}"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    return FileResponse(
        ruta,
        filename=nombre,
        content_disposition_type=disposicion,
        media_type={".png": "image/png", ".jpg": "image/jpeg", ".pdf": "application/pdf"}[
            ruta.suffix
        ],
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/pagos/{comprobante_id}/evidencias")
async def listar_evidencias(
    comprobante_id: UUID,
    user: dict = Depends(get_current_user),
    service=Depends(get_pagos_service),
):
    return await service.evidencias(comprobante_id, user)


@router.get("/pagos/{comprobante_id}/resultado", response_model=ConciliacionResultResponse)
async def consultar_resultado(
    comprobante_id: UUID,
    response: Response,
    user: dict = Depends(get_current_user),
    service=Depends(get_pagos_service),
):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    return await service.resultado(comprobante_id, user)


@router.post("/pagos/{comprobante_id}/conciliar", response_model=ConciliacionResultResponse)
async def conciliar_pago(
    comprobante_id: UUID,
    request: ConciliarPagoRequest,
    response: Response,
    user: dict = Depends(require_role(["ADMIN_JUNTA", "SUPERADMIN"])),
    service=Depends(get_pagos_service),
):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    return await service.revisar(comprobante_id, request, user)


@router.post(
    "/moras/evaluar",
    deprecated=True,
    responses={410: {"model": ErrorResponse, "description": "Evaluación manual retirada."}},
)
async def evaluar_moras(
    request: EvaluarMorasRequest,
    user: dict = Depends(require_role(["ADMIN_JUNTA", "SUPERADMIN"])),
):
    autorizar_condominio(user, request.condominio_id, escritura=True)
    raise APIError(
        410,
        "EVALUACION_MANUAL_RETIRADA",
        "La evaluación manual fue retirada. La mora diaria se procesa mediante el worker de pagos.",
    )
