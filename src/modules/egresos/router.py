"""Endpoints de registro, aprobación y pago de egresos."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db_session
from src.core.security import get_current_user
from src.modules.egresos.caja import CajaService
from src.modules.egresos.flujo import FlujoEgresosService
from src.modules.egresos.schemas import (
    ActualizarEgresoRequest,
    AperturaCajaResponse,
    CajaResponse,
    CambiarEstadoEgresoRequest,
    ConfiguracionAprobacionResponse,
    ConfigurarAprobacionRequest,
    ConfirmarPagoRequest,
    CrearEgresoRequest,
    DocumentoFinancieroResponse,
    EgresoListaResponse,
    EgresoResponse,
    EstadoEgreso,
    PagoEgresoResponse,
    RegistrarAperturaCajaRequest,
    RegistrarAprobacionRequest,
    RegistrarIntentoPagoFallidoRequest,
    RevertirPagoRequest,
    VersionEgresoRequest,
)
from src.modules.egresos.service import EgresosService

router = APIRouter(tags=["Egresos y caja"])

Session = Annotated[AsyncSession, Depends(get_db_session)]
UsuarioActual = Annotated[dict, Depends(get_current_user)]
ClaveOperacion = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_-]{1,100}$")]
RUTA_EGRESO = "/condominios/{condominio_id}/egresos/{egreso_id}"
RUTA_CAJA = "/condominios/{condominio_id}/caja"
RUTA_POLITICA = "/condominios/{condominio_id}/egresos/configuracion-aprobacion"


@router.get(RUTA_POLITICA, response_model=ConfiguracionAprobacionResponse)
async def consultar_politica(condominio_id: UUID, actor: UsuarioActual, session: Session):
    return await CajaService(session).consultar_politica(actor, condominio_id)


@router.put(RUTA_POLITICA, response_model=ConfiguracionAprobacionResponse)
async def configurar_politica(
    condominio_id: UUID,
    request: ConfigurarAprobacionRequest,
    actor: UsuarioActual,
    session: Session,
):
    return await CajaService(session).configurar(actor, condominio_id, request)


@router.get(RUTA_CAJA, response_model=CajaResponse)
async def consultar_caja(
    condominio_id: UUID,
    actor: UsuarioActual,
    session: Session,
    response: Response,
    cuenta_id: UUID | None = None,
    offset: Annotated[int, Query(ge=0, le=2_147_483_647)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    response.headers["Cache-Control"] = "private, no-store"
    return await CajaService(session).consultar_caja(actor, condominio_id, cuenta_id, offset, limit)


@router.post(RUTA_CAJA + "/documentos", response_model=DocumentoFinancieroResponse, status_code=201)
async def adjuntar_documento_caja(
    condominio_id: UUID,
    actor: UsuarioActual,
    session: Session,
    archivo: UploadFile = File(...),
):
    return await CajaService(session).adjuntar_documento(
        actor, condominio_id, None, archivo, "APERTURA_CAJA"
    )


@router.get(RUTA_CAJA + "/documentos/{documento_id}", response_class=Response)
async def consultar_documento_caja(
    condominio_id: UUID,
    documento_id: UUID,
    actor: UsuarioActual,
    session: Session,
):
    return _descarga_documento(
        *await CajaService(session).consultar_documento(
            actor,
            condominio_id,
            None,
            documento_id,
        )
    )


@router.post(RUTA_CAJA + "/aperturas", response_model=AperturaCajaResponse, status_code=201)
async def abrir_caja(
    condominio_id: UUID,
    request: RegistrarAperturaCajaRequest,
    actor: UsuarioActual,
    session: Session,
    clave: ClaveOperacion,
):
    return await CajaService(session).abrir_caja(actor, condominio_id, request, clave)


@router.post(
    "/condominios/{condominio_id}/egresos",
    response_model=EgresoResponse,
    status_code=201,
)
async def registrar_egreso(
    condominio_id: UUID,
    request: CrearEgresoRequest,
    response: Response,
    actor: UsuarioActual,
    session: Session,
):
    response.headers["Cache-Control"] = "private, no-store"
    return await EgresosService(session).registrar(actor, condominio_id, request)


@router.get(
    "/condominios/{condominio_id}/egresos",
    response_model=EgresoListaResponse,
)
async def listar_egresos(
    condominio_id: UUID,
    response: Response,
    actor: UsuarioActual,
    session: Session,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    estado: EstadoEgreso | None = None,
    proveedor_id: UUID | None = None,
    concepto_id: UUID | None = None,
    offset: Annotated[int, Query(ge=0, le=2_147_483_647)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    response.headers["Cache-Control"] = "private, no-store"
    return await EgresosService(session).listar(
        actor,
        condominio_id,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        estado=estado,
        proveedor_id=proveedor_id,
        concepto_id=concepto_id,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/condominios/{condominio_id}/egresos/{egreso_id}",
    response_model=EgresoResponse,
)
async def consultar_egreso(
    condominio_id: UUID,
    egreso_id: UUID,
    response: Response,
    actor: UsuarioActual,
    session: Session,
):
    response.headers["Cache-Control"] = "private, no-store"
    return await EgresosService(session).consultar(actor, condominio_id, egreso_id)


@router.patch(
    "/condominios/{condominio_id}/egresos/{egreso_id}",
    response_model=EgresoResponse,
)
async def actualizar_egreso(
    condominio_id: UUID,
    egreso_id: UUID,
    request: ActualizarEgresoRequest,
    response: Response,
    actor: UsuarioActual,
    session: Session,
):
    response.headers["Cache-Control"] = "private, no-store"
    return await EgresosService(session).actualizar(actor, condominio_id, egreso_id, request)


@router.post(
    "/condominios/{condominio_id}/egresos/{egreso_id}/documentos",
    response_model=DocumentoFinancieroResponse,
    status_code=201,
)
async def adjuntar_documento_egreso(
    condominio_id: UUID,
    egreso_id: UUID,
    actor: UsuarioActual,
    session: Session,
    tipo: Annotated[Literal["SUSTENTO", "EVIDENCIA_PAGO"], Form(...)],
    archivo: UploadFile = File(...),
):
    return await EgresosService(session).adjuntar_documento(
        actor, condominio_id, egreso_id, archivo, tipo
    )


@router.get(
    "/condominios/{condominio_id}/egresos/{egreso_id}/documentos/{documento_id}",
    response_class=Response,
    responses={
        200: {
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in ("application/pdf", "image/jpeg", "image/png")
            }
        }
    },
)
async def consultar_documento_egreso(
    condominio_id: UUID,
    egreso_id: UUID,
    documento_id: UUID,
    actor: UsuarioActual,
    session: Session,
):
    contenido, mime, nombre = await EgresosService(session).consultar_documento(
        actor, condominio_id, egreso_id, documento_id
    )
    return _descarga_documento(contenido, mime, nombre)


def _descarga_documento(contenido: bytes, mime: str, nombre: str) -> Response:
    nombre_seguro = nombre.replace('"', "")
    return Response(
        content=contenido,
        media_type=mime,
        headers={
            "Content-Disposition": f'inline; filename="{nombre_seguro}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(RUTA_EGRESO + "/presentar", response_model=EgresoResponse)
async def presentar_egreso(
    condominio_id: UUID,
    egreso_id: UUID,
    request: VersionEgresoRequest,
    actor: UsuarioActual,
    session: Session,
):
    return await FlujoEgresosService(session).presentar(actor, condominio_id, egreso_id, request)


@router.post(RUTA_EGRESO + "/aprobaciones", response_model=EgresoResponse)
async def decidir_egreso(
    condominio_id: UUID,
    egreso_id: UUID,
    request: RegistrarAprobacionRequest,
    actor: UsuarioActual,
    session: Session,
):
    return await FlujoEgresosService(session).decidir(actor, condominio_id, egreso_id, request)


@router.post(RUTA_EGRESO + "/reabrir", response_model=EgresoResponse)
async def reabrir_egreso(
    condominio_id: UUID,
    egreso_id: UUID,
    request: CambiarEstadoEgresoRequest,
    actor: UsuarioActual,
    session: Session,
):
    return await FlujoEgresosService(session).reabrir(actor, condominio_id, egreso_id, request)


@router.post(RUTA_EGRESO + "/cancelar", response_model=EgresoResponse)
async def cancelar_egreso(
    condominio_id: UUID,
    egreso_id: UUID,
    request: CambiarEstadoEgresoRequest,
    actor: UsuarioActual,
    session: Session,
):
    return await FlujoEgresosService(session).cancelar(actor, condominio_id, egreso_id, request)


@router.post(RUTA_EGRESO + "/pagos", response_model=PagoEgresoResponse, status_code=201)
async def confirmar_pago(
    condominio_id: UUID,
    egreso_id: UUID,
    request: ConfirmarPagoRequest,
    actor: UsuarioActual,
    session: Session,
    clave: ClaveOperacion,
):
    return await FlujoEgresosService(session).registrar_pago(
        actor,
        condominio_id,
        egreso_id,
        request,
        clave,
    )


@router.post(
    RUTA_EGRESO + "/pagos/intentos-fallidos", response_model=PagoEgresoResponse, status_code=201
)
async def registrar_intento_fallido(
    condominio_id: UUID,
    egreso_id: UUID,
    request: RegistrarIntentoPagoFallidoRequest,
    actor: UsuarioActual,
    session: Session,
    clave: ClaveOperacion,
):
    return await FlujoEgresosService(session).registrar_pago(
        actor,
        condominio_id,
        egreso_id,
        request,
        clave,
        confirmar=False,
    )


@router.post(RUTA_EGRESO + "/pagos/{pago_id}/reversos", status_code=201)
async def revertir_pago(
    condominio_id: UUID,
    egreso_id: UUID,
    pago_id: UUID,
    request: RevertirPagoRequest,
    actor: UsuarioActual,
    session: Session,
    clave: ClaveOperacion,
):
    return await FlujoEgresosService(session).revertir(
        actor,
        condominio_id,
        egreso_id,
        pago_id,
        request,
        clave,
    )
