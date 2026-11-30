"""Bloqueos preventivos con los mismos locks de las reservas."""

from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from urllib.parse import urljoin
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Response
from pydantic import UUID4, AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select

from src.core.authorization import autorizar_condominio
from src.core.config import settings
from src.core.errors import APIError
from src.core.models_audit import AuditoriaLogORM
from src.core.security import get_current_user
from src.modules.condominios.models import Departamento, Edificio
from src.modules.notificaciones.avisos_contrato import (
    AVISO_RESERVA_AFECTADA,
    clave_reserva_afectada,
)
from src.modules.notificaciones.models import Notificacion
from src.modules.notificaciones.repository import NotificacionesRepository
from src.modules.pagos.repository import SQLAlchemyPagosRepository
from src.modules.reservas.areas.repository import get_areas_repository
from src.modules.reservas.areas.service import AreasService
from src.modules.reservas.cancelaciones import CancelacionesService
from src.modules.reservas.models import BloqueoArea, Reserva
from src.modules.reservas.schemas import CancelarReservaRequest
from src.modules.usuarios.models import Usuario

router = APIRouter(prefix="/condominios/{cid}/areas/{aid}/bloqueos", tags=["Bloqueos"])


class CrearBloqueo(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    inicio: AwareDatetime
    fin: AwareDatetime
    motivo: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def intervalo(self):
        if self.fin <= self.inicio or self.inicio <= datetime.now(UTC):
            raise ValueError("Seleccione un intervalo futuro con fin posterior al inicio.")
        return self


class BloqueoDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    area_id: UUID
    inicio: datetime
    fin: datetime
    activo: bool


async def contexto(repo, cid, aid, actor, escritura=False):
    areas = AreasService(repo)
    await areas._contexto(cid, actor, escritura)
    return await areas._area(cid, aid, escritura)


async def auditar(repo, cid, actor, accion, motivo, anterior, bloqueo, resultado=None):
    await SQLAlchemyPagosRepository(repo.session).auditar(
        actor,
        cid,
        None,
        accion,
        motivo,
        anterior,
        {**BloqueoDTO.model_validate(bloqueo).model_dump(mode="json"), **(resultado or {})},
    )


@router.get("", response_model=list[BloqueoDTO])
async def listar(
    cid: UUID, aid: UUID, actor=Depends(get_current_user), repo=Depends(get_areas_repository)
):
    await contexto(repo, cid, aid, actor)
    return list(
        await repo.session.scalars(
            select(BloqueoArea)
            .where(BloqueoArea.area_id == aid)
            .order_by(BloqueoArea.inicio.desc(), BloqueoArea.id)
            .limit(100)
        )
    )


@router.post("", response_model=BloqueoDTO, status_code=201)
async def crear(
    cid: UUID,
    aid: UUID,
    request: CrearBloqueo,
    actor=Depends(get_current_user),
    repo=Depends(get_areas_repository),
):
    await contexto(repo, cid, aid, actor, True)
    inicio = func.timezone(Reserva.zona_horaria, Reserva.fecha_reserva + Reserva.hora_inicio)
    fin = func.timezone(Reserva.zona_horaria, Reserva.fecha_reserva + Reserva.hora_fin)
    if await repo.session.scalar(
        select(Reserva.id)
        .where(
            Reserva.area_id == aid,
            Reserva.estado == "CONFIRMADA",
            inicio < request.fin,
            fin > request.inicio,
        )
        .limit(1)
    ):
        raise APIError(
            409, "BLOQUEO_AFECTA_RESERVAS", "Reprograme o cancele las reservas antes de bloquear."
        )
    bloqueo = BloqueoArea(
        id=uuid4(),
        area_id=aid,
        inicio=request.inicio.astimezone(UTC),
        fin=request.fin.astimezone(UTC),
        activo=True,
    )
    repo.session.add(bloqueo)
    await repo.session.flush()
    await auditar(repo, cid, actor, "AREA_BLOQUEADA", request.motivo, {}, bloqueo)
    return bloqueo


@router.delete("/{bid}", response_model=BloqueoDTO)
async def liberar(
    cid: UUID,
    aid: UUID,
    bid: UUID,
    actor=Depends(get_current_user),
    repo=Depends(get_areas_repository),
):
    await contexto(repo, cid, aid, actor, True)
    bloqueo = await repo.session.scalar(
        select(BloqueoArea)
        .where(
            BloqueoArea.id == bid,
            BloqueoArea.area_id == aid,
        )
        .with_for_update()
    )
    if bloqueo is None:
        raise APIError(404, "BLOQUEO_NO_ENCONTRADO", "No existe ese bloqueo en el área.")
    if bloqueo.activo:
        anterior = BloqueoDTO.model_validate(bloqueo).model_dump(mode="json")
        bloqueo.activo = False
        await auditar(
            repo, cid, actor, "BLOQUEO_LEVANTADO", "LIBERACION_ADMINISTRATIVA", anterior, bloqueo
        )
    return bloqueo


class SolicitudCierre(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    inicio: AwareDatetime | None = None
    fin: AwareDatetime
    motivo: str = Field(min_length=1, max_length=500)

    def intervalo(self, ahora):
        inicio = self.inicio or ahora
        if self.fin <= inicio or (self.inicio is not None and inicio <= ahora):
            raise APIError(422, "INTERVALO_INVALIDO", "Elija un cierre vigente con fin posterior.")
        return inicio, self.fin


class ConfirmarCierre(SolicitudCierre):
    operacion_id: UUID4
    reservas_ids: list[UUID]

    def huella(self):
        datos = SolicitudCierre(
            inicio=self.inicio.astimezone(UTC) if self.inicio else None,
            fin=self.fin.astimezone(UTC),
            motivo=self.motivo,
        )
        contenido = datos.model_dump_json() + "|" + ",".join(sorted(map(str, self.reservas_ids)))
        return sha256(contenido.encode()).hexdigest()


class ReservaAfectada(BaseModel):
    id: UUID
    titular: str | None
    departamento: str
    edificio: str
    inicio: datetime
    fin: datetime
    en_curso: bool


class VistaCierre(BaseModel):
    operacion_id: UUID
    inicio: datetime
    fin: datetime
    reservas: list[ReservaAfectada]


class AvisoCierre(BaseModel):
    reserva_id: UUID
    estado: str


class AvisosCierre(BaseModel):
    reservas_canceladas: int
    avisos_por_estado: dict[str, int]
    items: list[AvisoCierre]


class CierreConfirmado(AvisosCierre):
    bloqueo: BloqueoDTO
    reservas_en_curso: list[UUID]


async def consultar_afectadas(session, cid, aid, inicio, fin, *, bloquear=False):
    inicio_turno = func.timezone(Reserva.zona_horaria, Reserva.fecha_reserva + Reserva.hora_inicio)
    fin_turno = func.timezone(Reserva.zona_horaria, Reserva.fecha_reserva + Reserva.hora_fin)
    consulta = (
        select(
            Reserva, Departamento.numero, Edificio.nombre_bloque, Usuario, inicio_turno, fin_turno
        )
        .join(Departamento, Departamento.id == Reserva.departamento_id)
        .join(Edificio, Edificio.id == Departamento.edificio_id)
        .outerjoin(Usuario, Usuario.id == Reserva.usuario_id)
        .where(
            Reserva.condominio_id == cid,
            Reserva.area_id == aid,
            Reserva.estado == "CONFIRMADA",
            inicio_turno < fin,
            fin_turno > inicio,
        )
        .order_by(inicio_turno, Reserva.id)
    )
    if bloquear:
        consulta = consulta.with_for_update(of=Reserva)
    return (await session.execute(consulta)).all()


def vista_cierre(operacion_id, inicio, fin, filas, ahora):
    return VistaCierre(
        operacion_id=operacion_id,
        inicio=inicio,
        fin=fin,
        reservas=[
            ReservaAfectada(
                id=reserva.id,
                titular=f"{usuario.nombre} {usuario.apellido}" if usuario else None,
                departamento=numero,
                edificio=edificio,
                inicio=desde,
                fin=hasta,
                en_curso=desde <= ahora < hasta,
            )
            for reserva, numero, edificio, usuario, desde, hasta in filas
        ],
    )


async def encolar_aviso_mantenimiento(cola, cid, bid, reserva, titular, desde, hasta, motivo):
    if titular is None:
        return
    destinos = await cola.destinatarios(cid, reserva.departamento_id)
    contacto = next((item for item in destinos if item[0].id == titular.id), None)
    if contacto is None:
        return
    usuario, departamento, correo = contacto
    clave = clave_reserva_afectada(bid, reserva.id)
    lima = ZoneInfo("America/Lima")
    inicio = desde.astimezone(lima)
    fin = hasta.astimezone(lima)
    await cola.encolar(
        cid=cid,
        did=reserva.departamento_id,
        usuario=usuario,
        contacto=correo,
        evento=clave.evento_id,
        operacion=clave.operacion_id,
        tipo=AVISO_RESERVA_AFECTADA,
        canal="EMAIL",
        contexto={
            "nombre": usuario.nombre,
            "dpto": departamento.numero,
            "area": reserva.area_nombre,
            "fecha": inicio.strftime("%d/%m/%Y"),
            "horario": f"{inicio:%H:%M}–{fin:%H:%M}",
            "motivo": motivo,
            "enlace": urljoin(settings.ACTIVACION_WEB_URL, "/residente?seccion=reservas"),
        },
    )


async def estado_cierre(session, cid, bid):
    return await session.scalar(
        select(AuditoriaLogORM.estado_posterior).where(
            AuditoriaLogORM.condominio_id == cid,
            AuditoriaLogORM.accion_ejecutada == "AREA_BLOQUEADA",
            AuditoriaLogORM.estado_posterior["id"].astext == str(bid),
        )
    )


async def resumen_avisos(session, cid, bid, reservas_ids):
    estados = dict(
        (
            await session.execute(
                select(Notificacion.operacion_id, Notificacion.estado).where(
                    Notificacion.condominio_id == cid,
                    Notificacion.evento_id == bid,
                    Notificacion.tipo_evento == AVISO_RESERVA_AFECTADA,
                )
            )
        ).all()
    )
    items = [
        AvisoCierre(reserva_id=rid, estado=estados.get(rid, "CONTACTO_FALTANTE"))
        for rid in map(UUID, reservas_ids)
    ]
    return AvisosCierre(
        reservas_canceladas=len(items),
        avisos_por_estado=dict(Counter(item.estado for item in items)),
        items=items,
    )


@router.post("/previsualizar", response_model=VistaCierre)
async def previsualizar(
    cid: UUID,
    aid: UUID,
    request: SolicitudCierre,
    response: Response,
    actor=Depends(get_current_user),
    repo=Depends(get_areas_repository),
):
    autorizar_condominio(actor, cid, escritura=True)
    await contexto(repo, cid, aid, actor)
    await repo.validar_actor(actor)
    ahora = datetime.now(UTC)
    inicio, fin = request.intervalo(ahora)
    filas = await consultar_afectadas(repo.session, cid, aid, inicio, fin)
    response.headers["Cache-Control"] = "private, no-store"
    return vista_cierre(uuid4(), inicio, fin, filas, ahora)


@router.post("/confirmar", response_model=CierreConfirmado)
async def confirmar(
    cid: UUID,
    aid: UUID,
    request: ConfirmarCierre,
    response: Response,
    actor=Depends(get_current_user),
    repo=Depends(get_areas_repository),
):
    area = await contexto(repo, cid, aid, actor, True)
    session = repo.session
    bid = uuid5(NAMESPACE_URL, f"condomanager:bloqueo:{cid}:{aid}:{request.operacion_id}")
    huella = request.huella()
    bloqueo = await session.get(BloqueoArea, bid)
    if bloqueo is None:
        ahora = datetime.now(UTC)
        inicio, fin = request.intervalo(ahora)
        filas = await consultar_afectadas(session, cid, aid, inicio, fin, bloquear=True)
        vista = vista_cierre(request.operacion_id, inicio, fin, filas, ahora)
        if set(request.reservas_ids) != {fila.id for fila in vista.reservas}:
            raise APIError(
                409,
                "RESERVAS_AFECTADAS_CAMBIARON",
                "Revise la lista actualizada y confirme de nuevo.",
                {"vista": vista.model_dump(mode="json")},
            )
        bloqueo = BloqueoArea(
            id=bid, area_id=aid, inicio=inicio.astimezone(UTC), fin=fin.astimezone(UTC), activo=True
        )
        session.add(bloqueo)
        await session.flush()
        cancelaciones = CancelacionesService(session)
        cola = NotificacionesRepository(session)
        solicitud = CancelarReservaRequest(motivo=request.motivo)
        for reserva, _, _, titular, desde, hasta in filas:
            await cancelaciones.cancelar_en_transaccion(
                reserva,
                area,
                solicitud,
                actor,
                publicar_aviso_ordinario=False,
            )
            await encolar_aviso_mantenimiento(
                cola,
                cid,
                bid,
                reserva,
                titular,
                desde,
                hasta,
                request.motivo,
            )
        resultado = {
            "huella_confirmacion": huella,
            "reservas_ids": [str(fila.id) for fila in vista.reservas],
            "reservas_en_curso": [str(fila.id) for fila in vista.reservas if fila.en_curso],
        }
        await auditar(repo, cid, actor, "AREA_BLOQUEADA", request.motivo, {}, bloqueo, resultado)
    else:
        resultado = await estado_cierre(session, cid, bid)
        if not resultado or resultado.get("huella_confirmacion") != huella:
            raise APIError(409, "IDEMPOTENCIA_CONFLICTO", "Esta operación ya confirmó otro cierre.")
    resumen = await resumen_avisos(session, cid, bid, resultado["reservas_ids"])
    response.headers["Cache-Control"] = "private, no-store"
    return CierreConfirmado(
        bloqueo=BloqueoDTO.model_validate(bloqueo),
        reservas_en_curso=resultado["reservas_en_curso"],
        **resumen.model_dump(),
    )


@router.get("/{bid}/avisos", response_model=AvisosCierre)
async def avisos(
    cid: UUID,
    aid: UUID,
    bid: UUID,
    response: Response,
    actor=Depends(get_current_user),
    repo=Depends(get_areas_repository),
):
    await contexto(repo, cid, aid, actor)
    await repo.validar_actor(actor)
    bloqueo = await repo.session.get(BloqueoArea, bid)
    if bloqueo is None or bloqueo.area_id != aid:
        raise APIError(404, "BLOQUEO_NO_ENCONTRADO", "No existe ese bloqueo en el área.")
    resultado = await estado_cierre(repo.session, cid, bid) or {}
    response.headers["Cache-Control"] = "private, no-store"
    return await resumen_avisos(repo.session, cid, bid, resultado.get("reservas_ids", []))
