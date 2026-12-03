"""Publicación explícita y acceso a un balance sin datos individuales."""

from copy import deepcopy
from uuid import UUID

from sqlalchemy import select, text
from starlette.concurrency import run_in_threadpool

from src.core.authorization import autorizar_condominio, denegar
from src.core.errors import APIError
from src.modules.condominios.models import Departamento, Edificio
from src.modules.reportes.models import CierreMensual, PublicacionBalance
from src.modules.reportes.pdf import generar_balance_pdf
from src.modules.reportes.service import _auditar, _autorizar, _validar_periodo, _verificar_hash
from src.modules.usuarios.models import UsuarioDepartamento


async def autorizar_publicado(db, actor, cid):
    cid = autorizar_condominio(actor, cid)
    if actor["rol"] == "RESIDENTE":
        propietario = await db.scalar(
            select(UsuarioDepartamento.id)
            .join(Departamento, UsuarioDepartamento.departamento_id == Departamento.id)
            .join(Edificio, Departamento.edificio_id == Edificio.id)
            .where(
                UsuarioDepartamento.usuario_id == UUID(actor["sub"]),
                UsuarioDepartamento.es_activo.is_(True),
                UsuarioDepartamento.tipo_relacion.in_(("PROPIETARIO_TITULAR", "COPROPIETARIO")),
                Edificio.condominio_id == cid,
            )
            .limit(1)
        )
        if propietario is None:
            denegar("Solo propietarios activos pueden consultar balances publicados.")
    else:
        _autorizar(actor, cid, escritura=False)
    return cid


def contenido_publico(contenido):
    datos = deepcopy(contenido)
    datos["ingresos"]["detalle"] = []
    datos["egresos"]["detalle"] = []
    datos["egresos"]["reversos"] = []
    datos["cuentas_por_cobrar"]["detalle"] = []
    datos["recaudacion"]["detalle_unidades"] = []
    datos["caja"]["cuentas"] = []
    return datos


async def publicar(db, actor, cid, periodo):
    cid = _autorizar(actor, cid, escritura=True)
    _validar_periodo(periodo, solo_formato=True)
    # Comparte el bloqueo de cierres para no bifurcar su cadena de auditoría.
    await db.execute(text("LOCK TABLE cierres_mensuales IN SHARE ROW EXCLUSIVE MODE"))
    cierre = await db.scalar(
        select(CierreMensual).where(
            CierreMensual.condominio_id == cid, CierreMensual.periodo == periodo
        )
    )
    if cierre is None:
        raise APIError(404, "CIERRE_NO_ENCONTRADO", "No existe el cierre.")
    _verificar_hash(cierre)
    if cierre.estado != "CERRADO":
        raise APIError(409, "CIERRE_EN_REVISION", "Solo se publican cierres cerrados.")
    publicacion = await db.get(PublicacionBalance, cierre.id)
    if publicacion is None:
        publicacion = PublicacionBalance(cierre_id=cierre.id, publicado_por=UUID(actor["sub"]))
        db.add(publicacion)
        await db.flush()
        await _auditar(
            db,
            actor,
            cid,
            "BALANCE_PUBLICADO",
            {},
            {"periodo": periodo, "hash_contenido": cierre.hash_contenido},
            "Publicación del balance agregado a propietarios",
        )
    return {"periodo": periodo, "publicado_en": publicacion.publicado_en}


async def listar_publicados(db, actor, cid, offset, limit):
    cid = await autorizar_publicado(db, actor, cid)
    filas = (
        await db.execute(
            select(CierreMensual.periodo, PublicacionBalance.publicado_en)
            .join(PublicacionBalance, PublicacionBalance.cierre_id == CierreMensual.id)
            .where(CierreMensual.condominio_id == cid, CierreMensual.estado == "CERRADO")
            .order_by(CierreMensual.periodo.desc())
            .offset(offset)
            .limit(limit + 1)
        )
    ).all()
    return {"items": [dict(f._mapping) for f in filas[:limit]], "hay_mas": len(filas) > limit}


async def pdf_publicado(db, actor, cid, periodo):
    cid = await autorizar_publicado(db, actor, cid)
    _validar_periodo(periodo, solo_formato=True)
    cierre = await db.scalar(
        select(CierreMensual)
        .join(PublicacionBalance, PublicacionBalance.cierre_id == CierreMensual.id)
        .where(
            CierreMensual.condominio_id == cid,
            CierreMensual.periodo == periodo,
            CierreMensual.estado == "CERRADO",
        )
    )
    if cierre is None:
        raise APIError(404, "BALANCE_NO_PUBLICADO", "No existe un balance publicado.")
    _verificar_hash(cierre)
    try:
        return await run_in_threadpool(
            generar_balance_pdf,
            condominio_nombre=cierre.contenido["condominio"]["nombre"],
            contenido=contenido_publico(cierre.contenido),
            hash_contenido=cierre.hash_contenido,
            cerrado_en=cierre.cerrado_en,
            solo_resumen=True,
        )
    except Exception as exc:
        raise APIError(503, "EXPORTACION_NO_DISPONIBLE", "No se pudo generar el balance.") from exc
