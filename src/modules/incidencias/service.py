"""Registro, asignación y revisión de incidencias con auditoría."""

import asyncio
import json
from datetime import UTC, datetime
from hashlib import sha256
from urllib.parse import urljoin
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from fastapi import UploadFile
from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from src.core.authorization import (
    autorizar_departamento,
    contexto_consulta,
    denegar,
    vinculos_activos,
)
from src.core.config import settings
from src.core.errors import APIError
from src.core.roles import RolUsuario
from src.core.security import validar_sesion
from src.modules.condominios.models import Departamento
from src.modules.incidencias.estados import ESTADOS_ASIGNABLES, transicion_permitida
from src.modules.incidencias.models import (
    ActualizacionIncidencia,
    AsignacionIncidencia,
    Incidencia,
)
from src.modules.incidencias.reparto_models import RepartoIncidencia
from src.modules.incidencias.schemas import (
    ActualizacionDTO,
    AlertaIncidenciaDTO,
    AsignarIncidencia,
    AvisoAsignacionDTO,
    CerrarAdministrativamente,
    ConfirmarIncidencia,
    CrearIncidencia,
    HistorialIncidenciasDTO,
    ReabrirIncidencia,
    RechazarIncidencia,
    RegistrarResolucion,
    RegistrarSeguimiento,
    RegularizarCosto,
    RevisarIncidencia,
)
from src.modules.notificaciones.avisos_contrato import (
    AVISO_ASIGNACION_PROVEEDOR,
    AVISO_ASIGNACION_RESIDENTE,
    RolAvisoAsignacion,
    clave_asignacion,
)
from src.modules.notificaciones.models import AlertaNotificacion, Notificacion
from src.modules.notificaciones.repository import AVISO_INCIDENCIA, NotificacionesRepository
from src.modules.pagos.repository import SQLAlchemyPagosRepository
from src.modules.pagos.storage import VoucherStorage
from src.modules.proveedores.models import Proveedor
from src.modules.usuarios.repository import SQLAlchemyUsuariosRepository
from src.shared.decimal_types import Decimal, redondear_moneda

MAX_EVIDENCIA = 3 * 1024 * 1024
ESTADOS_ABIERTOS = ("REGISTRADO", "ASIGNADO", "EN_PROCESO", "RESUELTO")


def contexto_junta(usuario: dict) -> UUID:
    if usuario["rol"] != RolUsuario.ADMIN_JUNTA:
        denegar("Solo Junta puede gestionar la bandeja de incidencias.")
    return contexto_consulta(usuario)


def estado_revision(incidencia: Incidencia) -> dict:
    return {
        "incidencia_id": str(incidencia.id),
        "estado_ticket": incidencia.estado,
        "alcance": incidencia.alcance,
        "categoria_confirmada": incidencia.categoria_confirmada,
        "prioridad": incidencia.prioridad,
        "motivo_rechazo": incidencia.motivo_rechazo,
        "version": incidencia.version,
        "asignacion_actual_id": str(incidencia.asignacion_actual_id)
        if incidencia.asignacion_actual_id
        else None,
        "responsable_usuario_id": str(incidencia.responsable_usuario_id)
        if incidencia.responsable_usuario_id
        else None,
        "responsable_proveedor_id": str(incidencia.responsable_proveedor_id)
        if incidencia.responsable_proveedor_id
        else None,
        "plazo": incidencia.plazo.isoformat() if incidencia.plazo else None,
        "calificacion": incidencia.calificacion,
        "motivo_reapertura": incidencia.motivo_reapertura,
        "fecha_cierre": incidencia.fecha_cierre.isoformat() if incidencia.fecha_cierre else None,
    }


def contexto_lectura(usuario: dict) -> UUID:
    if usuario["rol"] not in (RolUsuario.ADMIN_JUNTA, RolUsuario.AUDITOR):
        denegar("Solo Junta o Auditor puede consultar los avisos de asignación.")
    return contexto_consulta(usuario)


def reportes_propios(usuario: dict):
    return and_(
        Incidencia.reportante_id == UUID(usuario["sub"]),
        Incidencia.departamento_id.in_([UUID(did) for did in vinculos_activos(usuario)]),
    )


async def preparar_evidencia(
    archivo: UploadFile | None,
) -> tuple[bytes | None, str | None, str | None]:
    if archivo is None or not archivo.filename:
        return None, None, None
    limite = min(MAX_EVIDENCIA, settings.VOUCHER_MAX_BYTES)
    try:
        datos = await archivo.read(limite + 1)
    finally:
        await archivo.close()
    if len(datos) > limite:
        return None, None, "La foto excede el tamaño permitido."
    mensaje = "La foto no es un archivo JPEG o PNG válido."
    if not datos.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8")):
        return None, None, mensaje
    try:
        _, mime = await asyncio.to_thread(VoucherStorage.validar, datos)
    except APIError:
        return None, None, mensaje
    return datos, mime, None


async def evidencia_estricta(archivo):
    datos, mime, advertencia = await preparar_evidencia(archivo)
    if advertencia:
        raise APIError(422, "EVIDENCIA_INVALIDA", advertencia)
    return datos, mime


def huella_operacion(solicitud, evidencia):
    return sha256(json.dumps({
        **solicitud.model_dump(mode="json"),
        "evidencia_sha256": sha256(evidencia).hexdigest() if evidencia else None,
    }, sort_keys=True).encode()).hexdigest()


class IncidenciasService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _costo_unico(self, incidencia_id):
        return await self.session.scalar(select(ActualizacionIncidencia).where(
            ActualizacionIncidencia.incidencia_id == incidencia_id,
            ActualizacionIncidencia.monto_repuesto.is_not(None),
        ))

    async def _repartos(self, incidencia_id):
        return (await self.session.scalars(select(RepartoIncidencia).where(
            RepartoIncidencia.incidencia_id == incidencia_id
        ).order_by(RepartoIncidencia.creado_en, RepartoIncidencia.id))).all()

    async def consultar_costo(self, usuario, incidencia_id):
        contexto_lectura(usuario)
        incidencia = await self.consultar(usuario, incidencia_id)
        costo = await self._costo_unico(incidencia.id)
        repartos = await self._repartos(incidencia.id)
        return {
            "costo": ActualizacionDTO.model_validate(costo) if costo else None,
            "repartos": [{"id": r.id, **r.instantanea} for r in repartos],
            "requiere_regularizacion": costo is None and not repartos
            and incidencia.estado in ("ASIGNADO", "EN_PROCESO"),
        }

    def _nuevo_costo(self, incidencia, usuario, solicitud, evidencia, mime, **extras):
        costo = ActualizacionIncidencia(
            condominio_id=incidencia.condominio_id, incidencia_id=incidencia.id,
            actor_id=UUID(str(usuario["sub"])), tipo="COSTO",
            descripcion="Costo único de atención: repuesto y mano de obra.", publico=False,
            repuesto=solicitud.repuesto or None,
            monto_repuesto=redondear_moneda(solicitud.monto_repuesto),
            monto_mano_obra=redondear_moneda(solicitud.monto_mano_obra),
            monto=redondear_moneda(solicitud.monto_repuesto + solicitud.monto_mano_obra),
            evidencia=evidencia, evidencia_mime=mime, **extras,
        )
        self.session.add(costo)
        return costo

    async def regularizar_costo(self, usuario, incidencia_id, solicitud: RegularizarCosto, clave):
        vigente, incidencia = await self._incidencia_para_edicion(
            usuario, incidencia_id, solicitud.version, "RESUELTO", comprobar_version=False
        )
        evidencia, mime = await evidencia_estricta(solicitud.evidencia)
        huella = huella_operacion(solicitud, evidencia)
        costo = await self._costo_unico(incidencia.id)
        if costo:
            if costo.clave_idempotencia == clave and costo.hash_solicitud == huella:
                return incidencia
            raise APIError(409, "COSTO_YA_REGISTRADO", "La incidencia ya tiene un costo único.")
        if incidencia.version != solicitud.version:
            raise APIError(409, "VERSION_DESACTUALIZADA", "Consulta la última versión de la incidencia.")
        if await self._repartos(incidencia.id):
            raise APIError(
                409, "CARGOS_HISTORICOS_PUBLICADOS",
                "Los cargos históricos se conservan; resuelve sin registrar otro costo.",
            )
        anterior = estado_revision(incidencia)
        costo = self._nuevo_costo(
            incidencia, usuario, solicitud, evidencia, mime,
            clave_idempotencia=clave, hash_solicitud=huella,
        )
        incidencia.version += 1
        await self.session.flush()
        await SQLAlchemyPagosRepository(self.session).auditar(
            vigente, incidencia.condominio_id, incidencia.departamento_id,
            "REGULARIZACION_COSTO_INCIDENCIA", "COSTO_UNICO_CONFIRMADO_JUNTA", anterior,
            {**estado_revision(incidencia), "costo": ActualizacionDTO.model_validate(costo).model_dump(mode="json")},
        )
        await self.session.commit()
        return incidencia

    async def previsualizar_resolucion(self, usuario, incidencia_id, metodo):
        from src.modules.incidencias.reparto import RepartosService

        contexto_junta(usuario)
        incidencia = await self.consultar(usuario, incidencia_id)
        if incidencia.estado not in ("ASIGNADO", "EN_PROCESO"):
            raise APIError(409, "INCIDENCIA_NO_EDITABLE", "La incidencia no admite resolución.")
        repartos = await self._repartos(incidencia.id)
        if repartos:
            return {"id": repartos[0].id, **repartos[0].instantanea}
        costo = await self._costo_unico(incidencia.id)
        if costo is None:
            raise APIError(409, "COSTO_PENDIENTE", "Confirma el costo único antes de resolver.")
        return await RepartosService(self.session).preview_resolucion(incidencia, costo, metodo)

    def _consulta_alertas(self, cid, edificio_id, *, solo_general=False, categoria=None):
        alcance = Incidencia.alcance == "CONDOMINIO"
        if not solo_general:
            alcance = or_(alcance, and_(
                Incidencia.alcance == "EDIFICIO", Departamento.edificio_id == edificio_id
            ))
        consulta = select(Incidencia).join(
            Departamento, Incidencia.departamento_id == Departamento.id
        ).where(
            Incidencia.condominio_id == cid, Incidencia.estado.in_(ESTADOS_ABIERTOS), alcance
        )
        if categoria is not None:
            consulta = consulta.where(or_(
                Incidencia.categoria == categoria, Incidencia.categoria_confirmada == categoria
            ))
        return consulta.order_by(Incidencia.creado_en.desc(), Incidencia.id.desc())

    async def alertas(self, usuario, did, *, offset=0, limit=50):
        if usuario["rol"] != RolUsuario.RESIDENTE:
            denegar("Solo el residente puede consultar avisos de su torre.")
        cid = contexto_consulta(usuario)
        autorizar_departamento(usuario, did, cid)
        unidad = await SQLAlchemyUsuariosRepository(self.session).departamento(cid, did)
        if unidad is None or not unidad[0].activo:
            denegar("El departamento debe estar activo en tu condominio.")
        filas = list(await self.session.scalars(
            self._consulta_alertas(cid, unidad[1].id).offset(offset).limit(limit + 1)
        ))
        return {"items": [AlertaIncidenciaDTO.model_validate(i) for i in filas[:limit]],
                "hay_mas": len(filas) > limit}

    async def registrar(
        self, usuario: dict, formulario: CrearIncidencia, clave: UUID
    ) -> tuple[Incidencia, str | None, bool]:
        if usuario["rol"] != RolUsuario.RESIDENTE:
            denegar("Solo el residente puede reportar una incidencia.")
        cid = contexto_consulta(usuario)
        uid = UUID(usuario["sub"])
        did = formulario.departamento_id
        autorizar_departamento(usuario, did, cid, escritura=True)

        datos = formulario.model_dump(mode="json", exclude={"evidencia", "confirmar_duplicado"})
        if any("\x00" in datos[campo] for campo in ("categoria", "descripcion")):
            raise APIError(422, "DATOS_INVALIDOS", "Revise el texto ingresado.")
        evidencia, mime, advertencia = await preparar_evidencia(formulario.evidencia)
        huella = sha256(
            json.dumps(
                {
                    **datos,
                    "evidencia_sha256": sha256(evidencia).hexdigest() if evidencia else None,
                    "advertencia_evidencia": advertencia,
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()

        identidad = SQLAlchemyUsuariosRepository(self.session)
        # Comparte el lock de condominio que serializa la cadena de auditoría.
        if await identidad.contexto(cid, bloquear=True) is None:
            denegar()
        vigente = await validar_sesion(usuario, identidad)
        autorizar_departamento(vigente, did, cid, escritura=True)
        unidad = await identidad.departamento(cid, did, bloquear=True)
        if unidad is None or not unidad[0].activo:
            denegar("El departamento debe estar activo en tu condominio.")

        anterior = await self.session.scalar(
            select(Incidencia).where(
                Incidencia.condominio_id == cid,
                Incidencia.reportante_id == uid,
                Incidencia.clave_idempotencia == clave,
            )
        )
        if anterior is not None:
            if anterior.hash_solicitud != huella:
                raise APIError(
                    409, "CLAVE_IDEMPOTENCIA_REUTILIZADA", "La clave pertenece a otro reporte."
                )
            return anterior, advertencia, False

        duplicados = list(await self.session.scalars(self._consulta_alertas(
            cid, unidad[1].id, solo_general=formulario.alcance == "CONDOMINIO",
            categoria=formulario.categoria,
        ).limit(10)))
        if duplicados and not formulario.confirmar_duplicado:
            raise APIError(409, "INCIDENCIA_DUPLICADA",
                           "Ya existe un reporte abierto similar. Revísalo y confirma si deseas continuar.",
                           {"items": [AlertaIncidenciaDTO.model_validate(i).model_dump(mode="json")
                                      for i in duplicados]})
        departamento, edificio = unidad
        ubicacion = "Todo el condominio" if formulario.alcance == "CONDOMINIO" else (
            f"{edificio.nombre_bloque} · Piso {departamento.piso} · Dpto {departamento.numero}"
        )
        incidencia = Incidencia(
            condominio_id=cid,
            reportante_id=uid,
            departamento_id=did,
            clave_idempotencia=clave,
            hash_solicitud=huella,
            ubicacion=ubicacion,
            alcance=formulario.alcance,
            categoria=formulario.categoria,
            descripcion=formulario.descripcion,
            urgencia=formulario.urgencia,
            evidencia=evidencia,
            evidencia_mime=mime,
        )
        self.session.add(incidencia)
        await self.session.flush()
        avisos = await self.encolar_aviso(incidencia)
        await SQLAlchemyPagosRepository(self.session).auditar(
            vigente,
            cid,
            did,
            "CREACION_TICKET_INCIDENCIA",
            "REPORTE_RESIDENTE",
            {},
            {
                "incidencia_id": str(incidencia.id),
                "estado_ticket": incidencia.estado,
                "alcance": incidencia.alcance,
                "ubicacion": incidencia.ubicacion,
                "duplicado_confirmado": bool(duplicados) and formulario.confirmar_duplicado,
                "tiene_evidencia": incidencia.tiene_evidencia,
                "avisos_encolados": avisos,
            },
        )
        await self.session.commit()
        return incidencia, advertencia, True

    async def encolar_aviso(self, incidencia: Incidencia) -> int:
        cid = incidencia.condominio_id
        cola = NotificacionesRepository(self.session)
        destinatarios = await cola.destinatarios_junta(cid)
        enlace = urljoin(settings.ACTIVACION_WEB_URL, f"/incidencias/{incidencia.id}")
        for administrador in destinatarios:
            await cola.encolar(
                cid=cid,
                did=incidencia.departamento_id,
                usuario=administrador,
                contacto=administrador.email,
                evento=incidencia.id,
                operacion=incidencia.id,
                tipo=AVISO_INCIDENCIA,
                canal="EMAIL",
                contexto={"incidencia_id": str(incidencia.id), "enlace": enlace},
            )
        return len(destinatarios)

    async def listar(self, usuario: dict, *, offset: int, limit: int) -> dict:
        cid = contexto_junta(usuario)
        prioridad = func.coalesce(Incidencia.prioridad, Incidencia.urgencia)
        orden = case(
            (Incidencia.estado == "RECHAZADO", 2),
            (prioridad == "URGENTE", 0),
            else_=1,
        )
        consulta = select(Incidencia).where(Incidencia.condominio_id == cid).order_by(orden)
        return await self._paginar(consulta, offset=offset, limit=limit)

    async def listar_propias(self, usuario: dict, *, offset: int, limit: int) -> dict:
        if usuario["rol"] != RolUsuario.RESIDENTE:
            denegar("Solo el residente puede consultar sus reportes.")
        consulta = select(Incidencia).where(
            Incidencia.condominio_id == contexto_consulta(usuario),
            reportes_propios(usuario),
        )
        return await self._paginar(consulta, offset=offset, limit=limit)

    async def _paginar(
        self, consulta: Select[tuple[Incidencia]], *, offset: int, limit: int
    ) -> dict:
        registros = (
            await self.session.scalars(
                consulta.order_by(Incidencia.creado_en.desc(), Incidencia.id.desc())
                .offset(offset)
                .limit(limit + 1)
            )
        ).all()
        return {"items": registros[:limit], "hay_mas": len(registros) > limit}

    async def revisar(
        self, usuario: dict, incidencia_id: UUID, revision: RevisarIncidencia
    ) -> Incidencia:
        cid = contexto_junta(usuario)
        identidad = SQLAlchemyUsuariosRepository(self.session)
        if await identidad.contexto(cid, bloquear=True) is None:
            denegar()
        vigente = await validar_sesion(usuario, identidad)

        incidencia = await self.session.scalar(
            select(Incidencia)
            .where(Incidencia.id == incidencia_id, Incidencia.condominio_id == cid)
            .with_for_update()
        )
        if incidencia is None:
            raise APIError(404, "INCIDENCIA_NO_ENCONTRADA", "La incidencia no está disponible.")
        if incidencia.estado != "REGISTRADO":
            raise APIError(
                409, "INCIDENCIA_NO_EDITABLE", "La incidencia ya no está disponible para revisión."
            )
        if incidencia.version != revision.version:
            raise APIError(
                409, "VERSION_DESACTUALIZADA", "El reporte cambió. Consulta la última versión."
            )

        anterior = estado_revision(incidencia)
        if isinstance(revision, RechazarIncidencia):
            incidencia.estado = "RECHAZADO"
            incidencia.motivo_rechazo = revision.motivo
            accion, motivo = "RECHAZO_TICKET_INCIDENCIA", revision.motivo
        else:
            if (
                incidencia.categoria_confirmada == revision.categoria
                and incidencia.prioridad == revision.prioridad
            ):
                return incidencia
            incidencia.categoria_confirmada = revision.categoria
            incidencia.prioridad = revision.prioridad
            accion, motivo = "CLASIFICACION_TICKET_INCIDENCIA", "REVISION_JUNTA"

        incidencia.version += 1
        await SQLAlchemyPagosRepository(self.session).auditar(
            vigente,
            cid,
            incidencia.departamento_id,
            accion,
            motivo,
            anterior,
            estado_revision(incidencia),
        )
        await self.session.commit()
        return incidencia

    async def asignar(
        self,
        usuario: dict,
        incidencia_id: UUID,
        solicitud: AsignarIncidencia,
        clave: UUID,
    ) -> tuple[Incidencia, AsignacionIncidencia, int, bool]:
        cid = contexto_junta(usuario)
        identidad = SQLAlchemyUsuariosRepository(self.session)
        if await identidad.contexto(cid, bloquear=True) is None:
            denegar()
        vigente = await validar_sesion(usuario, identidad)

        incidencia = await self.session.scalar(
            select(Incidencia)
            .where(Incidencia.id == incidencia_id, Incidencia.condominio_id == cid)
            .with_for_update()
        )
        if incidencia is None:
            raise APIError(404, "INCIDENCIA_NO_ENCONTRADA", "La incidencia no está disponible.")

        evidencia, mime = await evidencia_estricta(solicitud.evidencia)
        huella = huella_operacion(solicitud, evidencia)
        previa = await self.session.scalar(
            select(AsignacionIncidencia).where(
                AsignacionIncidencia.condominio_id == cid,
                AsignacionIncidencia.incidencia_id == incidencia.id,
                AsignacionIncidencia.clave_idempotencia == clave,
            )
        )
        if previa is not None:
            if previa.hash_solicitud != huella:
                raise APIError(
                    409, "CLAVE_IDEMPOTENCIA_REUTILIZADA", "La clave pertenece a otra asignación."
                )
            return incidencia, previa, await self._contar_avisos(previa), False

        if incidencia.estado not in ESTADOS_ASIGNABLES or not transicion_permitida(
            incidencia.estado, "ASIGNADO"
        ):
            raise APIError(
                409, "INCIDENCIA_NO_ASIGNABLE", "El ticket ya no admite una nueva asignación."
            )
        if incidencia.version != solicitud.version:
            raise APIError(
                409, "VERSION_DESACTUALIZADA", "El reporte cambió. Consulta la última versión."
            )
        if solicitud.plazo <= datetime.now(UTC):
            raise APIError(422, "PLAZO_INVALIDO", "El plazo debe ser una fecha futura.")

        costo = await self._costo_unico(incidencia.id)
        if costo is None and incidencia.asignacion_actual_id is None:
            if solicitud.monto_repuesto is None:
                raise APIError(422, "COSTO_OBLIGATORIO", "Indica repuesto y mano de obra; usa 0.00 si no aplica.")
            costo = self._nuevo_costo(
                incidencia, usuario, solicitud, evidencia, mime,
                estado_anterior=incidencia.estado, estado_nuevo="ASIGNADO",
            )
        elif costo is not None:
            if evidencia is not None or (
                solicitud.repuesto is not None and (solicitud.repuesto or None) != costo.repuesto
            ) or (solicitud.monto_repuesto is not None and (
                solicitud.monto_repuesto != costo.monto_repuesto
                or solicitud.monto_mano_obra != costo.monto_mano_obra
                or (solicitud.repuesto or None) != costo.repuesto
            )):
                raise APIError(409, "COSTO_INMUTABLE", "Reasignar conserva el costo y su evidencia.")
        elif solicitud.monto_repuesto is not None or evidencia is not None or solicitud.repuesto:
            raise APIError(409, "COSTO_PENDIENTE", "Regulariza el costo del histórico desde su resumen.")

        if solicitud.responsable_usuario_id is not None:
            responsable = await identidad.por_id(solicitud.responsable_usuario_id)
            rol = await identidad.rol_usuario(solicitud.responsable_usuario_id, cid)
            if (
                responsable is None
                or not responsable.esta_activo
                or rol is None
                or not rol.es_activo
            ):
                raise APIError(
                    403,
                    "RESPONSABLE_NO_AUTORIZADO",
                    "El responsable no está activo en este condominio.",
                )

        proveedor = None
        if solicitud.responsable_proveedor_id is not None:
            proveedor = await self.session.scalar(
                select(Proveedor)
                .where(
                    Proveedor.id == solicitud.responsable_proveedor_id,
                    Proveedor.condominio_id == cid,
                    Proveedor.activo.is_(True),
                )
                .with_for_update()
            )
            if proveedor is None:
                raise APIError(
                    403,
                    "PROVEEDOR_NO_AUTORIZADO",
                    "Seleccione un proveedor activo del directorio de este condominio.",
                )
        anterior = estado_revision(incidencia)
        asignacion = AsignacionIncidencia(
            condominio_id=cid,
            incidencia_id=incidencia.id,
            reportante_id=incidencia.reportante_id,
            departamento_id=incidencia.departamento_id,
            actor_id=UUID(str(usuario["sub"])),
            clave_idempotencia=clave,
            hash_solicitud=huella,
            responsable_usuario_id=solicitud.responsable_usuario_id,
            responsable_proveedor_id=solicitud.responsable_proveedor_id,
            proveedor_nombre=(proveedor.nombre_comercial or proveedor.razon_social)
            if proveedor
            else None,
            correo_proveedor=proveedor.contacto_email if proveedor else None,
            plazo=solicitud.plazo,
            nota=solicitud.nota,
        )
        self.session.add(asignacion)
        await self.session.flush()

        incidencia.estado = "ASIGNADO"
        incidencia.asignacion_actual_id = asignacion.id
        incidencia.responsable_usuario_id = asignacion.responsable_usuario_id
        incidencia.responsable_proveedor_id = asignacion.responsable_proveedor_id
        incidencia.proveedor_nombre = asignacion.proveedor_nombre
        incidencia.correo_proveedor = asignacion.correo_proveedor
        incidencia.fecha_asignacion = asignacion.creado_en or datetime.now(UTC)
        incidencia.plazo = asignacion.plazo
        incidencia.version += 1

        avisos = await self.encolar_avisos_asignacion(incidencia, asignacion)
        await SQLAlchemyPagosRepository(self.session).auditar(
            vigente,
            cid,
            incidencia.departamento_id,
            "ASIGNACION_TICKET_INCIDENCIA",
            "ASIGNACION_JUNTA",
            anterior,
            {
                **estado_revision(incidencia),
                "asignacion_id": str(asignacion.id),
                "avisos_encolados": avisos,
                "costo": ActualizacionDTO.model_validate(costo).model_dump(mode="json") if costo else None,
            },
        )
        await self.session.commit()
        return incidencia, asignacion, avisos, True

    async def encolar_avisos_asignacion(
        self, incidencia: Incidencia, asignacion: AsignacionIncidencia
    ) -> int:
        cid = incidencia.condominio_id
        identidad = SQLAlchemyUsuariosRepository(self.session)
        reportante = await identidad.por_id(incidencia.reportante_id)
        departamento = await identidad.departamento(cid, incidencia.departamento_id)
        condominio = await identidad.contexto(cid)
        if reportante is None or departamento is None or condominio is None:
            raise APIError(409, "ASIGNACION_SIN_CONTEXTO", "No se puede encolar el aviso.")

        enlace = urljoin(settings.ACTIVACION_WEB_URL, f"/incidencias/{incidencia.id}")
        cola = NotificacionesRepository(self.session)
        residente = clave_asignacion(asignacion.id, RolAvisoAsignacion.RESIDENTE)
        await cola.encolar(
            cid=cid,
            did=incidencia.departamento_id,
            usuario=reportante,
            contacto=reportante.email,
            evento=residente.evento_id,
            operacion=residente.operacion_id,
            tipo=AVISO_ASIGNACION_RESIDENTE,
            canal="EMAIL",
            contexto={
                "codigo_ticket": str(incidencia.id),
                "estado": "ASIGNADO",
                "enlace": enlace,
                "nombre": reportante.nombre,
                "dpto": departamento[0].numero,
            },
        )
        avisos = 1
        if asignacion.responsable_proveedor_id is not None and asignacion.correo_proveedor:
            proveedor = clave_asignacion(asignacion.id, RolAvisoAsignacion.PROVEEDOR)
            await cola.encolar(
                cid=cid,
                did=incidencia.departamento_id,
                usuario=None,
                contacto=asignacion.correo_proveedor,
                evento=proveedor.evento_id,
                operacion=proveedor.operacion_id,
                tipo=AVISO_ASIGNACION_PROVEEDOR,
                canal="EMAIL",
                externo=asignacion.responsable_proveedor_id,
                contexto={
                    "codigo_ticket": str(incidencia.id),
                    "proveedor": asignacion.proveedor_nombre,
                    "condominio": condominio.nombre,
                    "ubicacion": incidencia.ubicacion,
                    "categoria": incidencia.categoria_confirmada or incidencia.categoria,
                    "prioridad": incidencia.prioridad or incidencia.urgencia,
                    "descripcion": incidencia.descripcion,
                    "plazo": asignacion.plazo.astimezone(ZoneInfo("America/Lima")).strftime(
                        "%Y-%m-%d %H:%M"
                    ),
                },
            )
            avisos += 1
        return avisos

    async def _contar_avisos(self, asignacion: AsignacionIncidencia) -> int:
        return await self.session.scalar(
            select(func.count())
            .select_from(Notificacion)
            .where(
                Notificacion.evento_id == asignacion.id,
                Notificacion.tipo_evento.in_(
                    (AVISO_ASIGNACION_RESIDENTE, AVISO_ASIGNACION_PROVEEDOR)
                ),
            )
        )

    async def listar_avisos(
        self, usuario: dict, incidencia_id: UUID, *, offset: int, limit: int
    ) -> dict:
        cid = contexto_lectura(usuario)
        incidencia = await self.session.scalar(
            select(Incidencia.id).where(
                Incidencia.id == incidencia_id, Incidencia.condominio_id == cid
            )
        )
        if incidencia is None:
            raise APIError(404, "INCIDENCIA_NO_ENCONTRADA", "La incidencia no está disponible.")
        asignaciones = (
            await self.session.scalars(
                select(AsignacionIncidencia)
                .where(
                    AsignacionIncidencia.condominio_id == cid,
                    AsignacionIncidencia.incidencia_id == incidencia_id,
                )
                .order_by(AsignacionIncidencia.creado_en.desc(), AsignacionIncidencia.id.desc())
                .offset(offset)
                .limit(limit + 1)
            )
        ).all()
        items: list[AvisoAsignacionDTO] = []
        for asignacion in asignaciones[:limit]:
            tipos = [
                (RolAvisoAsignacion.RESIDENTE, AVISO_ASIGNACION_RESIDENTE),
            ]
            if asignacion.responsable_proveedor_id is not None:
                tipos.append((RolAvisoAsignacion.PROVEEDOR, AVISO_ASIGNACION_PROVEEDOR))
            for rol, tipo in tipos:
                clave = clave_asignacion(asignacion.id, rol)
                aviso = await self.session.scalar(
                    select(Notificacion).where(
                        Notificacion.evento_id == clave.evento_id,
                        Notificacion.operacion_id == clave.operacion_id,
                        Notificacion.tipo_evento == tipo,
                    )
                )
                if aviso is None:
                    items.append(
                        AvisoAsignacionDTO(
                            asignacion_id=asignacion.id,
                            destinatario_tipo=rol.value,
                            estado="CONTACTO_FALTANTE",
                        )
                    )
                    continue
                alerta = await self.session.scalar(
                    select(AlertaNotificacion.id).where(
                        AlertaNotificacion.notificacion_id == aviso.id,
                        AlertaNotificacion.atendida_en.is_(None),
                    )
                )
                items.append(
                    AvisoAsignacionDTO(
                        asignacion_id=asignacion.id,
                        destinatario_tipo=rol.value,
                        estado=aviso.estado,
                        aviso_id=aviso.id,
                        intentos=aviso.intentos,
                        fecha_actualizacion=aviso.fecha_actualizacion,
                        alerta_abierta=alerta is not None,
                    )
                )
        return {"items": items, "hay_mas": len(asignaciones) > limit}

    async def _incidencia_para_edicion(
        self, usuario: dict, incidencia_id: UUID, version: int, destino: str,
        *, comprobar_version=True,
    ) -> tuple[dict, Incidencia]:
        cid = contexto_junta(usuario)
        identidad = SQLAlchemyUsuariosRepository(self.session)
        if await identidad.contexto(cid, bloquear=True) is None:
            denegar()
        vigente = await validar_sesion(usuario, identidad)
        incidencia = await self.session.scalar(
            select(Incidencia)
            .where(Incidencia.id == incidencia_id, Incidencia.condominio_id == cid)
            .with_for_update()
        )
        if incidencia is None:
            raise APIError(404, "INCIDENCIA_NO_ENCONTRADA", "La incidencia no está disponible.")
        if not transicion_permitida(incidencia.estado, destino):
            raise APIError(
                409, "INCIDENCIA_NO_EDITABLE", "El estado actual no permite esta actualización."
            )
        if comprobar_version and incidencia.version != version:
            raise APIError(
                409, "VERSION_DESACTUALIZADA", "El reporte cambió. Consulta la última versión."
            )
        return vigente, incidencia

    async def registrar_avance(
        self,
        usuario: dict,
        incidencia_id: UUID,
        solicitud: RegistrarSeguimiento,
        archivo=None,
    ) -> tuple[Incidencia, str | None]:
        vigente, incidencia = await self._incidencia_para_edicion(
            usuario, incidencia_id, solicitud.version, "EN_PROCESO"
        )
        if await self._costo_unico(incidencia.id) is not None:
            raise APIError(409, "COSTO_UNICO_REGISTRADO", "El costo ya está registrado. Continúa con la resolución.")
        if any("\x00" in campo for campo in (solicitud.comentario, solicitud.repuesto or "")):
            raise APIError(422, "DATOS_INVALIDOS", "Revise el texto ingresado.")
        evidencia, mime, advertencia = await preparar_evidencia(archivo)
        anterior = estado_revision(incidencia)
        estado_anterior = incidencia.estado
        if estado_anterior == "ASIGNADO":
            incidencia.estado = "EN_PROCESO"
        incidencia.version += 1
        actualizacion = ActualizacionIncidencia(
            condominio_id=incidencia.condominio_id,
            incidencia_id=incidencia.id,
            actor_id=UUID(str(usuario["sub"])),
            tipo="COSTO" if solicitud.monto is not None else "COMENTARIO",
            descripcion=solicitud.comentario,
            publico=solicitud.publico,
            repuesto=solicitud.repuesto,
            monto=redondear_moneda(solicitud.monto) if solicitud.monto is not None else None,
            estado_anterior=estado_anterior,
            estado_nuevo=incidencia.estado,
            evidencia=evidencia,
            evidencia_mime=mime,
        )
        self.session.add(actualizacion)
        await self.session.flush()
        await SQLAlchemyPagosRepository(self.session).auditar(
            vigente,
            incidencia.condominio_id,
            incidencia.departamento_id,
            "SEGUIMIENTO_TICKET_INCIDENCIA",
            "AVANCE_JUNTA",
            anterior,
            {
                **estado_revision(incidencia),
                "actualizacion_id": str(actualizacion.id),
                "monto": str(actualizacion.monto) if actualizacion.monto else None,
            },
        )
        await self.session.commit()
        return incidencia, advertencia

    async def registrar_resolucion(
        self,
        usuario: dict,
        incidencia_id: UUID,
        solicitud: RegistrarResolucion,
        archivo=None,
        clave: UUID | None = None,
    ) -> tuple[Incidencia, str | None]:
        from src.modules.incidencias.reparto import RepartosService

        cid = contexto_junta(usuario)
        identidad = SQLAlchemyUsuariosRepository(self.session)
        if await identidad.contexto(cid, bloquear=True) is None:
            denegar()
        vigente = await validar_sesion(usuario, identidad)
        incidencia = await self.session.scalar(select(Incidencia).where(
            Incidencia.id == incidencia_id, Incidencia.condominio_id == cid
        ).with_for_update())
        if incidencia is None:
            raise APIError(404, "INCIDENCIA_NO_ENCONTRADA", "La incidencia no está disponible.")
        evidencia, mime = await evidencia_estricta(archivo or solicitud.evidencia)
        clave = clave or uuid5(incidencia_id, f"resolucion:{solicitud.version}")
        huella = huella_operacion(solicitud, evidencia)
        previa = await self.session.scalar(select(ActualizacionIncidencia).where(
            ActualizacionIncidencia.incidencia_id == incidencia.id,
            ActualizacionIncidencia.clave_idempotencia == clave,
        ))
        if previa:
            if previa.hash_solicitud != huella or previa.estado_nuevo != "RESUELTO":
                raise APIError(409, "CLAVE_IDEMPOTENCIA_REUTILIZADA", "La clave pertenece a otra operación.")
            return incidencia, None
        if not transicion_permitida(incidencia.estado, "RESUELTO"):
            raise APIError(409, "INCIDENCIA_NO_EDITABLE", "El estado no admite resolución.")
        if incidencia.version != solicitud.version:
            raise APIError(409, "VERSION_DESACTUALIZADA", "El reporte cambió. Consulta la última versión.")
        if "\x00" in solicitud.descripcion:
            raise APIError(422, "DATOS_INVALIDOS", "Revise el texto ingresado.")
        costo = await self._costo_unico(incidencia.id)
        repartos = await self._repartos(incidencia.id)
        if costo is None and not repartos:
            raise APIError(409, "COSTO_PENDIENTE", "Confirma el costo único antes de resolver.")
        if repartos and solicitud.metodo and any(r.metodo != solicitud.metodo for r in repartos):
            raise APIError(409, "REPARTO_INMUTABLE", "La incidencia conserva su reparto publicado.")
        if costo is not None and costo.monto > Decimal("0.00") and not repartos:
            if solicitud.metodo is None or solicitud.huella is None:
                raise APIError(422, "REPARTO_OBLIGATORIO", "Elige el método y previsualiza el reparto.")
            servicio = RepartosService(self.session)
            preview = await servicio.preview_resolucion(incidencia, costo, solicitud.metodo)
            if preview["huella"] != solicitud.huella:
                raise APIError(409, "REPARTO_DESACTUALIZADO", "Previsualiza de nuevo antes de confirmar.")
            await servicio.guardar_reparto(
                vigente, incidencia.id, costo.id, preview, uuid5(incidencia.id, str(clave)), huella
            )
        anterior = estado_revision(incidencia)
        estado_anterior = incidencia.estado
        incidencia.estado = "RESUELTO"
        incidencia.version += 1
        actualizacion = ActualizacionIncidencia(
            condominio_id=incidencia.condominio_id,
            incidencia_id=incidencia.id,
            actor_id=UUID(str(usuario["sub"])),
            tipo="CAMBIO_ESTADO",
            descripcion=solicitud.descripcion,
            publico=solicitud.publico,
            clave_idempotencia=clave,
            hash_solicitud=huella,
            estado_anterior=estado_anterior,
            estado_nuevo=incidencia.estado,
            evidencia=evidencia,
            evidencia_mime=mime,
        )
        self.session.add(actualizacion)
        await self.session.flush()
        await SQLAlchemyPagosRepository(self.session).auditar(
            vigente,
            incidencia.condominio_id,
            incidencia.departamento_id,
            "RESOLUCION_TICKET_INCIDENCIA",
            "RESOLUCION_JUNTA",
            anterior,
            {
                **estado_revision(incidencia),
                "actualizacion_id": str(actualizacion.id),
                "costo_unico_id": str(costo.id) if costo else None,
                "total": str(costo.monto) if costo else None,
            },
        )
        await self.session.commit()
        return incidencia, None

    async def historial(
        self, usuario: dict, incidencia_id: UUID, *, offset: int, limit: int
    ) -> HistorialIncidenciasDTO:
        incidencia = await self.consultar(usuario, incidencia_id)
        consulta = select(ActualizacionIncidencia).where(
            ActualizacionIncidencia.incidencia_id == incidencia.id
        )
        if usuario["rol"] == RolUsuario.RESIDENTE:
            consulta = consulta.where(ActualizacionIncidencia.publico.is_(True))
        actualizaciones = (
            await self.session.scalars(
                consulta.order_by(
                    ActualizacionIncidencia.creado_en.desc(), ActualizacionIncidencia.id.desc()
                )
                .offset(offset)
                .limit(limit + 1)
            )
        ).all()
        return HistorialIncidenciasDTO(
            items=[ActualizacionDTO.model_validate(item) for item in actualizaciones[:limit]],
            hay_mas=len(actualizaciones) > limit,
        )

    async def evidencia_actualizacion(
        self, usuario: dict, incidencia_id: UUID, actualizacion_id: UUID
    ) -> ActualizacionIncidencia:
        await self.consultar(usuario, incidencia_id)
        actualizacion = await self.session.scalar(
            select(ActualizacionIncidencia)
            .where(
                ActualizacionIncidencia.id == actualizacion_id,
                ActualizacionIncidencia.incidencia_id == incidencia_id,
            )
            .options(undefer(ActualizacionIncidencia.evidencia))
        )
        if actualizacion is None or (
            usuario["rol"] == RolUsuario.RESIDENTE and not actualizacion.publico
        ):
            raise APIError(404, "EVIDENCIA_NO_ENCONTRADA", "La evidencia no está disponible.")
        return actualizacion

    async def _incidencia_residente(
        self, usuario: dict, incidencia_id: UUID, version: int, destino: str
    ) -> tuple[dict, Incidencia]:
        if usuario["rol"] != RolUsuario.RESIDENTE:
            denegar("Solo el reportante puede confirmar o reabrir su incidencia.")
        cid = contexto_consulta(usuario)
        identidad = SQLAlchemyUsuariosRepository(self.session)
        if await identidad.contexto(cid, bloquear=True) is None:
            denegar()
        vigente = await validar_sesion(usuario, identidad)
        incidencia = await self.session.scalar(
            select(Incidencia)
            .where(
                Incidencia.id == incidencia_id,
                Incidencia.condominio_id == cid,
                reportes_propios(vigente),
            )
            .with_for_update()
        )
        if incidencia is None:
            raise APIError(404, "INCIDENCIA_NO_ENCONTRADA", "La incidencia no está disponible.")
        if incidencia.estado != "RESUELTO" or not transicion_permitida(incidencia.estado, destino):
            raise APIError(
                409, "INCIDENCIA_NO_EDITABLE", "El ticket no está listo para esta decisión."
            )
        if incidencia.version != version:
            raise APIError(
                409, "VERSION_DESACTUALIZADA", "El reporte cambió. Consulta la última versión."
            )
        return vigente, incidencia

    async def _decidir(
        self,
        *,
        vigente: dict,
        incidencia: Incidencia,
        actor_id: UUID,
        destino: str,
        descripcion: str,
        publico: bool,
        accion: str,
        motivo: str,
        calificacion: int | None = None,
        reapertura: str | None = None,
    ) -> Incidencia:
        anterior = estado_revision(incidencia)
        ahora = datetime.now(UTC)
        estado_anterior = incidencia.estado
        incidencia.estado = destino
        incidencia.version += 1
        if destino == "CERRADO":
            incidencia.fecha_cierre = ahora
            incidencia.cerrado_por = actor_id
            if calificacion is not None:
                incidencia.calificacion = calificacion
        if destino == "EN_PROCESO":
            incidencia.motivo_reapertura = reapertura
        actualizacion = ActualizacionIncidencia(
            condominio_id=incidencia.condominio_id,
            incidencia_id=incidencia.id,
            actor_id=actor_id,
            tipo="CAMBIO_ESTADO",
            descripcion=descripcion,
            publico=publico,
            estado_anterior=estado_anterior,
            estado_nuevo=destino,
        )
        self.session.add(actualizacion)
        await self.session.flush()
        await SQLAlchemyPagosRepository(self.session).auditar(
            vigente,
            incidencia.condominio_id,
            incidencia.departamento_id,
            accion,
            motivo,
            anterior,
            {
                **estado_revision(incidencia),
                "actualizacion_id": str(actualizacion.id),
                "actor_id": str(actor_id),
            },
        )
        await self.session.commit()
        return incidencia

    async def confirmar(
        self, usuario: dict, incidencia_id: UUID, solicitud: ConfirmarIncidencia
    ) -> Incidencia:
        if "\x00" in (solicitud.comentario or ""):
            raise APIError(422, "DATOS_INVALIDOS", "Revise el texto ingresado.")
        vigente, incidencia = await self._incidencia_residente(
            usuario, incidencia_id, solicitud.version, "CERRADO"
        )
        descripcion = f"Confirmación del residente. Calificación: {solicitud.calificacion}/5."
        if solicitud.comentario:
            descripcion = f"{descripcion} {solicitud.comentario}"
        return await self._decidir(
            vigente=vigente,
            incidencia=incidencia,
            actor_id=UUID(str(usuario["sub"])),
            destino="CERRADO",
            descripcion=descripcion,
            publico=True,
            accion="CIERRE_CONFORME_TICKET",
            motivo="CONFIRMACION_RESIDENTE",
            calificacion=solicitud.calificacion,
        )

    async def reabrir(
        self, usuario: dict, incidencia_id: UUID, solicitud: ReabrirIncidencia
    ) -> Incidencia:
        if "\x00" in solicitud.motivo:
            raise APIError(422, "DATOS_INVALIDOS", "Revise el texto ingresado.")
        vigente, incidencia = await self._incidencia_residente(
            usuario, incidencia_id, solicitud.version, "EN_PROCESO"
        )
        return await self._decidir(
            vigente=vigente,
            incidencia=incidencia,
            actor_id=UUID(str(usuario["sub"])),
            destino="EN_PROCESO",
            descripcion=f"Reapertura del residente: {solicitud.motivo}",
            publico=True,
            accion="REAPERTURA_TICKET_INCIDENCIA",
            motivo=solicitud.motivo,
            reapertura=solicitud.motivo,
        )

    async def cerrar_administrativamente(
        self, usuario: dict, incidencia_id: UUID, solicitud: CerrarAdministrativamente
    ) -> Incidencia:
        if "\x00" in solicitud.motivo:
            raise APIError(422, "DATOS_INVALIDOS", "Revise el texto ingresado.")
        vigente, incidencia = await self._incidencia_para_edicion(
            usuario, incidencia_id, solicitud.version, "CERRADO"
        )
        return await self._decidir(
            vigente=vigente,
            incidencia=incidencia,
            actor_id=UUID(str(usuario["sub"])),
            destino="CERRADO",
            descripcion=f"Cierre administrativo: {solicitud.motivo}",
            publico=True,
            accion="CIERRE_ADMINISTRATIVO_TICKET",
            motivo=solicitud.motivo,
        )

    async def consultar(
        self, usuario: dict, incidencia_id: UUID, *, incluir_evidencia: bool = False
    ) -> Incidencia:
        rol = usuario["rol"]
        if rol not in (RolUsuario.RESIDENTE, RolUsuario.ADMIN_JUNTA, RolUsuario.AUDITOR):
            denegar()
        query = select(Incidencia).where(
            Incidencia.id == incidencia_id,
            Incidencia.condominio_id == contexto_consulta(usuario),
        )
        if rol == RolUsuario.RESIDENTE:
            query = query.where(reportes_propios(usuario))
        if incluir_evidencia:
            query = query.options(undefer(Incidencia.evidencia))
        incidencia = await self.session.scalar(query)
        if incidencia is None:
            raise APIError(404, "INCIDENCIA_NO_ENCONTRADA", "La incidencia no está disponible.")
        return incidencia
