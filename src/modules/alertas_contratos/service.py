"""Revisión diaria de contratos: genera, omite y audita avisos por vigencia."""

import logging
from collections import defaultdict
from datetime import UTC, date, datetime
from urllib.parse import urljoin
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from src.core.config import settings
from src.core.database import AsyncSessionLocal
from src.modules.alertas_contratos.contratos import FuenteContratos, obtener_fuente_contratos
from src.modules.alertas_contratos.evaluacion import evaluar_umbrales
from src.modules.alertas_contratos.models import AvisoContrato
from src.modules.alertas_contratos.schemas import AvisoContratoDTO
from src.modules.condominios.models import Condominio
from src.modules.notificaciones.repository import NotificacionesRepository
from src.modules.pagos.repository import SQLAlchemyPagosRepository
from src.modules.proveedores.models import ContratoProveedor, Proveedor

logger = logging.getLogger(__name__)

ACTOR = {"sub": "ALERTAS_CONTRATOS_WORKER", "rol": "SISTEMA_AUTOMATICO"}
ACCION = "ALERTA_VENCIMIENTO_CONTRATO"
DESTINATARIO = "ADMIN_JUNTA"
TIPO_AVISO = "NOTIF_CONTRATO_POR_VENCER"


async def evaluar_contratos(
    fuente: FuenteContratos | None = None,
    session_factory=AsyncSessionLocal,
    hoy: date | None = None,
    estricto: bool = False,
) -> dict:
    """Idempotente: repetir la ejecución no duplica avisos ni auditorías."""
    fuente = fuente or obtener_fuente_contratos()
    hoy = hoy or datetime.now(UTC).date()
    async with session_factory() as db:
        contratos = list(await fuente.contratos_vigentes(db))
    por_condominio = defaultdict(list)
    for contrato in contratos:
        por_condominio[contrato.condominio_id].append(contrato)
    resumen = {"generados": 0, "omitidos": 0}
    for cid in sorted(por_condominio):
        try:
            async with session_factory() as db, db.begin():
                # El lock de condominio también serializa la cadena de auditoría.
                condominio = await db.scalar(
                    select(Condominio)
                    .where(Condominio.id == cid, Condominio.activo.is_(True))
                    .with_for_update()
                )
                if condominio is None:
                    continue
                for contrato in sorted(por_condominio[cid], key=lambda c: str(c.id)):
                    await _evaluar_contrato(db, contrato, hoy, resumen)
        except Exception:
            if estricto:
                raise
            logger.exception("Alertas de contratos pendientes: condominio=%s", cid)
    return resumen


async def listar_avisos(
    db,
    condominio_id: UUID,
    hoy: date | None = None,
) -> list[AvisoContratoDTO]:
    """Avisos generados de la vigencia actual que todavía no vencen."""
    hoy = hoy or datetime.now(UTC).date()
    filas = (
        await db.execute(
            select(AvisoContrato, ContratoProveedor, Proveedor)
            .join(ContratoProveedor, ContratoProveedor.id == AvisoContrato.contrato_id)
            .join(Proveedor, Proveedor.id == ContratoProveedor.proveedor_id)
            .where(
                AvisoContrato.condominio_id == condominio_id,
                AvisoContrato.estado == "GENERADO",
                AvisoContrato.fecha_fin >= hoy,
                AvisoContrato.fecha_fin == ContratoProveedor.fecha_fin,
                ContratoProveedor.estado != "CANCELADO",
            )
            .order_by(AvisoContrato.fecha_fin, AvisoContrato.umbral_dias)
        )
    ).all()
    return [
        AvisoContratoDTO(
            id=aviso.id,
            contrato_id=contrato.id,
            numero_contrato=contrato.numero_contrato,
            proveedor_razon_social=proveedor.razon_social,
            umbral_dias=aviso.umbral_dias,
            prioridad=aviso.prioridad,
            fecha_fin=aviso.fecha_fin,
            dias_restantes=(aviso.fecha_fin - hoy).days,
            fecha_evaluacion=aviso.fecha_evaluacion,
        )
        for aviso, contrato, proveedor in filas
    ]


async def _evaluar_contrato(db, contrato, hoy, resumen):
    cid = contrato.condominio_id
    vigencia = str(contrato.vigencia)
    registrados = list(
        await db.scalars(
            select(AvisoContrato.umbral_dias).where(
                AvisoContrato.contrato_id == contrato.id, AvisoContrato.vigencia == vigencia
            )
        )
    )
    auditor = SQLAlchemyPagosRepository(db)
    for decision in evaluar_umbrales(contrato.fecha_fin, hoy, registrados):
        creado = await db.scalar(
            insert(AvisoContrato)
            .values(
                condominio_id=cid,
                contrato_id=contrato.id,
                vigencia=vigencia,
                umbral_dias=decision.umbral_dias,
                estado=decision.estado,
                prioridad=decision.prioridad,
                destinatario_rol=DESTINATARIO,
                fecha_fin=contrato.fecha_fin,
                dias_restantes=decision.dias_restantes,
                motivo=decision.motivo,
                omitido_por_umbral=decision.omitido_por_umbral,
                fecha_evaluacion=hoy,
            )
            .on_conflict_do_nothing(constraint="uq_aviso_contrato_umbral")
            .returning(AvisoContrato.id)
        )
        if creado is None:
            continue
        resumen["generados" if decision.estado == "GENERADO" else "omitidos"] += 1
        await auditor.auditar(
            ACTOR,
            cid,
            None,
            ACCION,
            decision.motivo,
            {},
            {
                "aviso_id": str(creado),
                "contrato_id": str(contrato.id),
                "vigencia": vigencia,
                "umbral_dias": decision.umbral_dias,
                "estado": decision.estado,
                "prioridad": decision.prioridad,
                "destinatario_rol": DESTINATARIO,
                "fecha_fin": contrato.fecha_fin.isoformat(),
                "dias_restantes": decision.dias_restantes,
                "omitido_por_umbral": decision.omitido_por_umbral,
                "fecha_evaluacion": hoy.isoformat(),
            },
        )
        if decision.estado == "GENERADO":
            await _encolar_aviso(db, contrato, decision, creado)


async def _encolar_aviso(db, contrato, decision, aviso_id):
    """Un correo por integrante activo de la Junta; reintentar el job no duplica."""
    contexto = {
        "numero_contrato": contrato.numero_contrato,
        "fecha_fin": contrato.fecha_fin.isoformat(),
        "dias_restantes": decision.dias_restantes,
        "prioridad": decision.prioridad,
        "enlace": urljoin(settings.ACTIVACION_WEB_URL, "/junta"),
    }
    cola = NotificacionesRepository(db)
    for administrador in await cola.destinatarios_junta(contrato.condominio_id):
        if not administrador.email:
            continue
        await cola.encolar(
            cid=contrato.condominio_id,
            did=None,
            usuario=administrador,
            contacto=administrador.email,
            evento=aviso_id,
            operacion=aviso_id,
            tipo=TIPO_AVISO,
            canal="EMAIL",
            contexto=contexto,
            finalidad="ADMINISTRATIVA",
        )
