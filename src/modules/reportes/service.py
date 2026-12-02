"""Servicio de cierre mensual y balance PDF (REP-03/REP-04)."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from src.core.audit import AuditoriaPayload
from src.core.authorization import autorizar_condominio, denegar
from src.core.errors import APIError
from src.core.models_audit import AuditoriaLogORM
from src.core.roles import RolUsuario
from src.modules.condominios.models import Condominio
from src.modules.reportes.models import CierreMensual
from src.modules.reportes.pdf import generar_balance_pdf
from src.modules.reportes.snapshot import construir_snapshot, rango_periodo
from src.shared.fechas import fecha_lima

ROLES_LECTURA = {
    RolUsuario.SUPERADMIN.value,
    RolUsuario.ADMIN_JUNTA.value,
    RolUsuario.AUDITOR.value,
}
ROLES_ESCRITURA = {RolUsuario.SUPERADMIN.value, RolUsuario.ADMIN_JUNTA.value}


def _hash_contenido(contenido: dict) -> str:
    canonico = json.dumps(contenido, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(canonico.encode("utf-8")).hexdigest()


def _autorizar(actor: dict, cid: UUID, *, escritura: bool) -> UUID:
    if actor.get("rol") not in ROLES_LECTURA:
        denegar()
    if escritura and actor.get("rol") not in ROLES_ESCRITURA:
        denegar("El auditor y los residentes no pueden ejecutar el cierre.")
    return autorizar_condominio(actor, cid, escritura=escritura)


def _validar_periodo(periodo: str, *, solo_formato: bool = False) -> None:
    try:
        rango_periodo(periodo)
    except ValueError as exc:
        raise APIError(422, "PERIODO_INVALIDO", str(exc)) from exc
    if not solo_formato and periodo >= fecha_lima().strftime("%Y-%m"):
        raise APIError(
            422,
            "PERIODO_NO_CERRADO",
            "Solo se puede cerrar un mes ya terminado.",
        )


def _verificar_hash(cierre: CierreMensual) -> None:
    resumen = {
        "ingresos": f"{cierre.total_ingresos:.2f}",
        "egresos": f"{cierre.total_egresos:.2f}",
        "cuentas_por_cobrar": f"{cierre.total_cuentas_por_cobrar:.2f}",
        "saldo_caja": f"{cierre.saldo_caja:.2f}",
    }
    contenido = cierre.contenido
    if (
        _hash_contenido(contenido) != cierre.hash_contenido
        or any(contenido.get("resumen", {}).get(k) != v for k, v in resumen.items())
        or contenido.get("diferencias") != cierre.diferencias
        or contenido.get("periodo") != cierre.periodo
        or contenido.get("moneda") != cierre.moneda
        or contenido.get("condominio", {}).get("id") != str(cierre.condominio_id)
    ):
        raise APIError(
            409,
            "CIERRE_ALTERADO",
            "El snapshot del cierre no coincide con su hash de integridad.",
        )


def _resumen(cierre: CierreMensual) -> dict:
    return {
        "id": cierre.id,
        "condominio_id": cierre.condominio_id,
        "periodo": cierre.periodo,
        "estado": cierre.estado,
        "moneda": cierre.moneda,
        "total_ingresos": f"{cierre.total_ingresos:.2f}",
        "total_egresos": f"{cierre.total_egresos:.2f}",
        "total_cuentas_por_cobrar": f"{cierre.total_cuentas_por_cobrar:.2f}",
        "saldo_caja": f"{cierre.saldo_caja:.2f}",
        "diferencias": cierre.diferencias,
        "ejecutado_por": cierre.ejecutado_por,
        "ejecutado_en": cierre.ejecutado_en,
        "cerrado_en": cierre.cerrado_en,
        "hash_contenido": cierre.hash_contenido,
    }


def _detalle(cierre: CierreMensual) -> dict:
    return {**_resumen(cierre), "contenido": cierre.contenido}


async def _auditar(
    session: AsyncSession,
    actor: dict,
    cid: UUID,
    accion: str,
    anterior: dict,
    posterior: dict,
    motivo: str,
) -> None:
    previo = await session.scalar(
        select(AuditoriaLogORM.hash_actual)
        .where(AuditoriaLogORM.condominio_id == cid)
        .order_by(AuditoriaLogORM.timestamp.desc(), AuditoriaLogORM.id.desc())
        .limit(1)
    )
    payload = AuditoriaPayload(
        condominio_id=str(cid),
        departamento_id=None,
        accion_ejecutada=accion,
        motivo=motivo,
        resultado="EXITOSO",
        actor_tipo=actor["rol"],
        actor_id=str(actor["sub"]),
        estado_anterior=anterior,
        estado_posterior=posterior,
        hash_previo=previo,
    )
    session.add(
        AuditoriaLogORM(
            condominio_id=cid,
            departamento_id=None,
            timestamp=payload.timestamp,
            accion_ejecutada=accion,
            motivo=motivo,
            resultado=payload.resultado,
            actor_tipo=payload.actor_tipo,
            actor_id=payload.actor_id,
            estado_anterior=anterior,
            estado_posterior=posterior,
            hash_previo=previo,
            hash_actual=payload.calcular_hash(),
        )
    )
    await session.flush()


async def _bloquear_contexto(session: AsyncSession, cid: UUID) -> Condominio:
    condominio = await session.scalar(
        select(Condominio).where(Condominio.id == cid).with_for_update()
    )
    if condominio is None:
        raise APIError(404, "CONDOMINIO_NO_ENCONTRADO", "No existe el condominio.")
    return condominio


class ReportesService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def listar(self, actor: dict, cid: UUID, *, offset: int, limit: int) -> dict:
        cid = _autorizar(actor, cid, escritura=False)
        filas = (
            await self.session.scalars(
                select(CierreMensual)
                .where(CierreMensual.condominio_id == cid)
                .order_by(CierreMensual.periodo.desc())
                .offset(offset)
                .limit(limit + 1)
            )
        ).all()
        items = []
        for cierre in filas[:limit]:
            _verificar_hash(cierre)
            items.append(_resumen(cierre))
        return {"items": items, "hay_mas": len(filas) > limit}

    async def consultar(self, actor: dict, cid: UUID, periodo: str) -> dict:
        cid = _autorizar(actor, cid, escritura=False)
        _validar_periodo(periodo, solo_formato=True)
        cierre = await self.session.scalar(
            select(CierreMensual).where(
                CierreMensual.condominio_id == cid,
                CierreMensual.periodo == periodo,
            )
        )
        if cierre is None:
            raise APIError(404, "CIERRE_NO_ENCONTRADO", "No existe el cierre del periodo.")
        _verificar_hash(cierre)
        return _detalle(cierre)

    async def ejecutar(self, actor: dict, cid: UUID, periodo: str) -> dict:
        cid = _autorizar(actor, cid, escritura=True)
        _validar_periodo(periodo)
        # Sesión independiente de autenticación: todas las fuentes ven el mismo instante.
        await self.session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        # LOCK precede al primer SELECT para que un cierre en espera vea el anterior.
        await self.session.execute(text("LOCK TABLE cierres_mensuales IN SHARE ROW EXCLUSIVE MODE"))
        condominio = await _bloquear_contexto(self.session, cid)
        cierre = await self.session.scalar(
            select(CierreMensual)
            .where(
                CierreMensual.condominio_id == cid,
                CierreMensual.periodo == periodo,
            )
            .with_for_update()
        )
        if cierre is not None and cierre.estado == "CERRADO":
            raise APIError(
                409,
                "CIERRE_YA_CERRADO",
                "El periodo ya está cerrado y su snapshot es inmutable.",
            )

        ahora = datetime.now(UTC)
        snapshot = await construir_snapshot(self.session, condominio, periodo, ahora)
        diferencias = snapshot["diferencias"]
        estado = "CERRADO" if not diferencias else "EN_REVISION"
        hash_contenido = _hash_contenido(snapshot["contenido"])
        actor_id = UUID(str(actor["sub"]))

        anterior = {}
        if cierre is None:
            cierre = CierreMensual(
                condominio_id=cid,
                periodo=periodo,
                estado=estado,
                moneda=condominio.moneda,
                contenido=snapshot["contenido"],
                hash_contenido=hash_contenido,
                diferencias=diferencias,
                total_ingresos=snapshot["total_ingresos"],
                total_egresos=snapshot["total_egresos"],
                total_cuentas_por_cobrar=snapshot["total_cuentas_por_cobrar"],
                saldo_caja=snapshot["saldo_caja"],
                ejecutado_por=actor_id,
                ejecutado_en=ahora,
                cerrado_por=actor_id if estado == "CERRADO" else None,
                cerrado_en=ahora if estado == "CERRADO" else None,
            )
            self.session.add(cierre)
        else:
            anterior = {
                "periodo": cierre.periodo,
                "estado": cierre.estado,
                "hash_contenido": cierre.hash_contenido,
                "total_ingresos": f"{cierre.total_ingresos:.2f}",
                "total_egresos": f"{cierre.total_egresos:.2f}",
                "total_cuentas_por_cobrar": f"{cierre.total_cuentas_por_cobrar:.2f}",
                "saldo_caja": f"{cierre.saldo_caja:.2f}",
            }
            cierre.estado = estado
            cierre.moneda = condominio.moneda
            cierre.contenido = snapshot["contenido"]
            cierre.hash_contenido = hash_contenido
            cierre.diferencias = diferencias
            cierre.total_ingresos = snapshot["total_ingresos"]
            cierre.total_egresos = snapshot["total_egresos"]
            cierre.total_cuentas_por_cobrar = snapshot["total_cuentas_por_cobrar"]
            cierre.saldo_caja = snapshot["saldo_caja"]
            cierre.ejecutado_por = actor_id
            cierre.ejecutado_en = ahora
            cierre.actualizado_en = ahora
            cierre.cerrado_por = actor_id if estado == "CERRADO" else None
            cierre.cerrado_en = ahora if estado == "CERRADO" else None
        await self.session.flush()

        posterior = {
            "periodo": periodo,
            "estado": estado,
            "hash_contenido": hash_contenido,
            "total_ingresos": f"{snapshot['total_ingresos']:.2f}",
            "total_egresos": f"{snapshot['total_egresos']:.2f}",
            "total_cuentas_por_cobrar": f"{snapshot['total_cuentas_por_cobrar']:.2f}",
            "saldo_caja": f"{snapshot['saldo_caja']:.2f}",
        }
        await _auditar(
            self.session,
            actor,
            cid,
            "CIERRE_MENSUAL_CERRADO" if estado == "CERRADO" else "CIERRE_MENSUAL_EN_REVISION",
            anterior,
            posterior,
            (
                f"Consolidación del periodo {periodo}"
                if estado == "CERRADO"
                else f"Periodo {periodo} con {len(diferencias)} diferencias pendientes"
            ),
        )
        return _detalle(cierre)

    async def pdf(self, actor: dict, cid: UUID, periodo: str) -> tuple[bytes, str]:
        cid = _autorizar(actor, cid, escritura=False)
        _validar_periodo(periodo, solo_formato=True)
        cierre = await self.session.scalar(
            select(CierreMensual).where(
                CierreMensual.condominio_id == cid,
                CierreMensual.periodo == periodo,
            )
        )
        if cierre is None:
            raise APIError(404, "CIERRE_NO_ENCONTRADO", "No existe el cierre del periodo.")
        _verificar_hash(cierre)
        if cierre.estado != "CERRADO":
            raise APIError(
                409,
                "CIERRE_EN_REVISION",
                "El periodo aún tiene diferencias y no puede publicarse.",
            )
        try:
            contenido = await run_in_threadpool(
                generar_balance_pdf,
                condominio_nombre=str(cierre.contenido["condominio"]["nombre"]),
                contenido=cierre.contenido,
                hash_contenido=cierre.hash_contenido,
                cerrado_en=cierre.cerrado_en,
            )
        except Exception as exc:
            raise APIError(
                503, "EXPORTACION_NO_DISPONIBLE", "No se pudo generar el balance. Reintente."
            ) from exc
        return contenido, f"Balance_Mensual_{periodo}.pdf"
