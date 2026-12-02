"""API de comunicaciones: confirmar cola no equivale a entregar un mensaje."""

import os
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import Depends
from sqlalchemy import select, update

from src.core.authorization import autorizar_condominio, contexto_consulta
from src.core.config import settings
from src.core.database import get_db_session
from src.core.errors import APIError
from src.core.security import validar_sesion
from src.modules.condominios.models import Departamento
from src.modules.notificaciones.models import AlertaNotificacion, Notificacion
from src.modules.notificaciones.repository import NotificacionesRepository
from src.modules.notificaciones.schemas import AlertaNotificacionDTO, NotificacionLogDTO
from src.modules.notificaciones.templates import PlantillaIncompletaError
from src.modules.pagos.repository import SQLAlchemyPagosRepository
from src.modules.usuarios.repository import SQLAlchemyUsuariosRepository


class NotificacionesPersistentesService:
    def __init__(self, session):
        self.session = session
        self.repo = NotificacionesRepository(session)

    @staticmethod
    def dto(log):
        return NotificacionLogDTO.model_validate(
            {
                **{k: getattr(log, k) for k in NotificacionLogDTO.model_fields},
                "condominio_id": str(log.condominio_id),
                "departamento_id": str(log.departamento_id) if log.departamento_id else None,
            }
        )

    async def listar(self, usuario, cid=None, did=None, estado=None, canal=None):
        async with self.session.begin():
            return [self.dto(n) for n in await self.repo.listar(usuario, cid, did, estado, canal)]

    async def despachar(self, request, usuario):
        if (
            settings.APP_ENV == "production" or os.getenv("VERCEL_ENV") == "production"
        ) and request.canal.value != "EMAIL":
            raise APIError(422, "CANAL_NO_DISPONIBLE", "Solo EMAIL tiene proveedor productivo.")
        try:
            cid, did = UUID(request.condominio_id), UUID(request.departamento_id)
        except ValueError:
            raise APIError(
                422, "CONTEXTO_INVALIDO", "Use UUID de condominio y departamento."
            ) from None
        autorizar_condominio(usuario, cid, escritura=True)
        async with self.session.begin():
            await SQLAlchemyPagosRepository(self.session).departamento(
                did, usuario, escritura=True, bloquear=True
            )
            await validar_sesion(usuario, SQLAlchemyUsuariosRepository(self.session))
            destinatarios = await self.repo.destinatarios(cid, did, request.canal.value)
            destino = next(
                ((u, d, c) for u, d, c in destinatarios if c == request.destinatario), None
            )
            if destino is None:
                raise APIError(
                    422, "DESTINATARIO_NO_AUTORIZADO", "Seleccione un contacto activo de la unidad."
                )
            u, d, contacto = destino
            evento = uuid4()
            try:
                log = await self.repo.encolar(
                    cid=cid,
                    did=did,
                    usuario=u,
                    contacto=contacto,
                    evento=evento,
                    operacion=evento,
                    tipo=request.tipo_evento,
                    canal=request.canal.value,
                    contexto={**request.contexto, "nombre": u.nombre, "dpto": d.numero},
                )
            except PlantillaIncompletaError:
                raise APIError(
                    422,
                    "CONTEXTO_PLANTILLA_INCOMPLETO",
                    "El tipo de evento o el contexto no completan la plantilla.",
                ) from None
            return self.dto(log)

    async def comunicado(self, request, usuario):
        if settings.APP_ENV == "production" or os.getenv("VERCEL_ENV") == "production":
            raise APIError(
                409, "PREVISUALIZACION_REQUERIDA", "Previsualice y confirme el comunicado."
            )
        try:
            cid = UUID(request.condominio_id)
        except ValueError:
            raise APIError(422, "CONTEXTO_INVALIDO", "Use un UUID de condominio.") from None
        autorizar_condominio(usuario, cid, escritura=True)
        async with self.session.begin():
            identidad = SQLAlchemyUsuariosRepository(self.session)
            if await identidad.contexto(cid, bloquear=True) is None:
                raise APIError(404, "CONDOMINIO_NO_ENCONTRADO", "No existe el condominio activo.")
            await validar_sesion(usuario, identidad)
            destinos = await self.repo.destinatarios(cid, canal=request.canal.value)
            evento = uuid4()
            for u, d, contacto in destinos:
                await self.repo.encolar(
                    cid=cid,
                    did=d.id,
                    usuario=u,
                    contacto=contacto,
                    evento=evento,
                    operacion=d.id,
                    tipo="NOTIF_COMUNICADO_GENERAL",
                    canal=request.canal.value,
                    contexto={
                        "titulo": request.titulo,
                        "mensaje": request.mensaje,
                        "remitente": request.remitente,
                    },
                )
        return {"condominio_id": str(cid), "generadas": len(destinos), "estado_general": "EN_COLA"}

    async def reenviar(self, id, request, usuario):
        async with self.session.begin():
            log = await self.session.get(Notificacion, id)
            if log is None:
                raise APIError(404, "NOTIFICACION_NO_HALLADA", "No existe la notificación.")
            autorizar_condominio(usuario, log.condominio_id, escritura=True)
            identidad = SQLAlchemyUsuariosRepository(self.session)
            await identidad.contexto(log.condominio_id, bloquear=True)
            await validar_sesion(usuario, identidad)
            log = await self.session.scalar(
                select(Notificacion)
                .where(Notificacion.id == id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            return await self.reencolar_bajo_bloqueo(log, request, usuario)

    async def reencolar_bajo_bloqueo(self, log, request, usuario):
        """Reutiliza las reglas de correo con el aviso y su condominio bloqueados."""
        if log.estado != "FALLIDO_PERMANENTE":
            return self.dto(log)
        if (log.error_mensaje or "").startswith("ACEPTACION_INCIERTA"):
            raise APIError(409, "ACEPTACION_INCIERTA", "Verifique el proveedor antes de reenviar.")
        if log.finalidad not in ("OPERATIVA", "ADMINISTRATIVA"):
            if request and request.nuevo_destinatario:
                raise APIError(
                    422,
                    "DESTINATARIO_NO_AUTORIZADO",
                    "El aviso de identidad no permite cambiar su destinatario.",
                )
            from src.modules.usuarios.comunicaciones import destinatario_identidad_valido

            if not await destinatario_identidad_valido(self.session, log, datetime.now(UTC)):
                raise APIError(409, "DESTINATARIO_NO_AUTORIZADO", "El aviso ya no es elegible.")
            nuevo = log.destinatario
        elif log.destinatario_externo_id is not None:
            # CON-55: el contacto del proveedor se corrige dentro del mismo
            # destinatario externo; no existe un vínculo de usuario que validar.
            nuevo = request.nuevo_destinatario if request else None
            if not nuevo or nuevo == log.destinatario or "@" not in nuevo:
                raise APIError(
                    409,
                    "INTENTOS_AGOTADOS",
                    "Corrija el contacto del proveedor antes de iniciar otro ciclo.",
                )
        else:
            nuevo = request.nuevo_destinatario if request else None
            destinos = await self.repo.destinatarios_operativos(log)
            if not nuevo or nuevo == log.destinatario:
                raise APIError(
                    409,
                    "INTENTOS_AGOTADOS",
                    "Corrija el contacto autorizado antes de iniciar otro ciclo.",
                )
            if not any(u.id == log.usuario_destinatario_id and c == nuevo for u, _, c in destinos):
                raise APIError(
                    422,
                    "DESTINATARIO_NO_AUTORIZADO",
                    "El contacto no pertenece al destinatario activo.",
                )
        anterior = {"ciclo": log.ciclo, "estado": log.estado}
        ahora = datetime.now(UTC)
        await self.session.execute(
            update(AlertaNotificacion)
            .where(
                AlertaNotificacion.notificacion_id == log.id,
                AlertaNotificacion.atendida_en.is_(None),
            )
            .values(atendida_en=ahora, atendida_por=UUID(str(usuario["sub"])))
        )
        log.destinatario = nuevo
        log.ciclo += 1
        log.intentos = 0
        log.estado = "EN_COLA"
        log.proximo_reintento = None
        log.bloqueado_hasta = None
        log.error_mensaje = None
        log.proveedor_message_id = None
        log.fecha_actualizacion = ahora
        await SQLAlchemyPagosRepository(self.session).auditar(
            usuario,
            log.condominio_id,
            log.departamento_id,
            "NOTIFICACION_REENVIO_MANUAL",
            "REENVIO_IDENTIDAD_AUTORIZADO"
            if log.finalidad not in ("OPERATIVA", "ADMINISTRATIVA")
            else "CONTACTO_AUTORIZADO_CORREGIDO",
            anterior,
            {"ciclo": log.ciclo, "estado": log.estado},
        )
        return self.dto(log)

    @staticmethod
    def alerta_dto(alerta, numero, tipo_evento):
        return AlertaNotificacionDTO(
            id=alerta.id,
            notificacion_id=alerta.notificacion_id,
            origen_tipo=alerta.origen_tipo,
            origen_id=alerta.origen_id,
            referencia_correlacion=alerta.referencia_correlacion,
            condominio_id=str(alerta.condominio_id) if alerta.condominio_id else None,
            departamento_id=str(alerta.departamento_id) if alerta.departamento_id else None,
            departamento_numero=numero or "Identidad",
            tipo_evento=tipo_evento or alerta.origen_id,
            ciclo=alerta.ciclo,
            tipo=alerta.tipo,
            mensaje=alerta.mensaje,
            estado="ATENDIDA" if alerta.atendida_en else "ABIERTA",
            creada_en=alerta.creada_en,
            atendida_en=alerta.atendida_en,
            atendida_por=alerta.atendida_por,
        )

    def _consulta_alertas(self):
        return (
            select(AlertaNotificacion, Departamento.numero, Notificacion.tipo_evento)
            .outerjoin(Departamento, Departamento.id == AlertaNotificacion.departamento_id)
            .outerjoin(Notificacion, Notificacion.id == AlertaNotificacion.notificacion_id)
        )

    async def listar_alertas(self, usuario, cid=None, estado="ABIERTA"):
        cid = contexto_consulta(usuario, cid)
        consulta = self._consulta_alertas().where(AlertaNotificacion.condominio_id == cid)
        if estado == "ATENDIDA":
            consulta = consulta.where(AlertaNotificacion.atendida_en.is_not(None))
        else:
            consulta = consulta.where(AlertaNotificacion.atendida_en.is_(None))
        async with self.session.begin():
            filas = (
                await self.session.execute(
                    consulta.order_by(AlertaNotificacion.creada_en.desc(), AlertaNotificacion.id)
                )
            ).all()
            return [self.alerta_dto(*fila) for fila in filas]

    async def atender_alerta(self, alerta_id, usuario):
        async with self.session.begin():
            alerta = await self.session.get(AlertaNotificacion, alerta_id)
            if alerta is None or alerta.condominio_id is None:
                # Las alertas de job no tienen condominio; su gestión pertenece a CON-66/68.
                raise APIError(404, "ALERTA_NO_HALLADA", "No existe la alerta.")
            autorizar_condominio(usuario, alerta.condominio_id, escritura=True)
            identidad = SQLAlchemyUsuariosRepository(self.session)
            await identidad.contexto(alerta.condominio_id, bloquear=True)
            await validar_sesion(usuario, identidad)
            alerta = await self.session.scalar(
                select(AlertaNotificacion)
                .where(AlertaNotificacion.id == alerta_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if alerta.atendida_en is None:
                alerta.atendida_en = datetime.now(UTC)
                alerta.atendida_por = UUID(str(usuario["sub"]))
                await SQLAlchemyPagosRepository(self.session).auditar(
                    usuario,
                    alerta.condominio_id,
                    alerta.departamento_id,
                    "NOTIFICACION_ALERTA_ATENDIDA",
                    "ALERTA_ATENDIDA_MANUALMENTE",
                    {"alerta_id": str(alerta.id), "tipo": alerta.tipo, "estado": "ABIERTA"},
                    {"alerta_id": str(alerta.id), "tipo": alerta.tipo, "estado": "ATENDIDA"},
                )
                await self.session.flush()
            fila = (
                await self.session.execute(
                    self._consulta_alertas().where(AlertaNotificacion.id == alerta_id)
                )
            ).one()
            return self.alerta_dto(*fila)


def get_notificaciones_service(session=Depends(get_db_session, use_cache=False)):
    return NotificacionesPersistentesService(session)
