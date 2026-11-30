"""Configuración de aprobación y caja operativa, con apertura conciliada."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select

from src.core.errors import APIError
from src.modules.egresos.flujo import _huella, _verificar_reintento
from src.modules.egresos.models import (
    AperturaCaja,
    ConfiguracionAprobacionEgreso,
    CuentaCaja,
    MovimientoCaja,
)
from src.modules.egresos.schemas import (
    AperturaCajaResponse,
    CajaResponse,
    ConfiguracionAprobacionResponse,
    CuentaCajaResponse,
)
from src.modules.egresos.service import EgresosService
from src.shared.fechas import fecha_lima


def _configuracion(cid, politica):
    return ConfiguracionAprobacionResponse(
        condominio_id=cid,
        umbral=politica.umbral if politica else None,
        pagos_parciales_habilitados=politica.pagos_parciales_habilitados if politica else False,
        version=politica.version if politica else 0,
        configurada=politica is not None,
    )


class CajaService(EgresosService):
    async def _consultar_contexto(self, actor, cid):
        self._autorizar(actor, cid, escritura=False)
        if await self.repository.obtener_condominio(cid) is None:
            raise APIError(404, "CONDOMINIO_NO_ENCONTRADO", "No existe el condominio.")

    async def consultar_politica(self, actor, cid):
        await self._consultar_contexto(actor, cid)
        return _configuracion(cid, await self.repository.configuracion_aprobacion(cid))

    async def configurar(self, actor, cid, request):
        self._autorizar(actor, cid, escritura=True)
        await self._bloquear_contexto(cid, escritura=True)
        politica = await self.repository.configuracion_aprobacion(cid, bloquear=True)
        anterior = _configuracion(cid, politica)
        if request.version_esperada != anterior.version:
            raise APIError(
                409, "CONFIGURACION_VERSION_OBSOLETA", "Recargue la política antes de guardar."
            )
        if politica is None:
            politica = ConfiguracionAprobacionEgreso(condominio_id=cid)
        politica.umbral = request.umbral
        politica.pagos_parciales_habilitados = request.pagos_parciales_habilitados
        politica.version = anterior.version + 1
        politica.actualizado_por = UUID(actor["sub"])
        politica.actualizado_en = datetime.now(UTC)
        await self.repository.guardar_configuracion(politica)
        posterior = _configuracion(cid, politica)
        await self._auditar(
            actor,
            cid,
            "POLITICA_EGRESOS_CONFIGURADA",
            "UMBRAL_Y_PAGOS_PARCIALES",
            anterior.model_dump(mode="json"),
            posterior.model_dump(mode="json"),
        )
        await self._commit_or_conflict()
        return posterior

    async def consultar_caja(self, actor, cid, cuenta_id, offset, limit):
        await self._consultar_contexto(actor, cid)
        cuentas = await self.repository.listar_cuentas_caja(cid)
        if cuenta_id is not None and not any(cuenta.id == cuenta_id for cuenta in cuentas):
            raise APIError(404, "CUENTA_CAJA_NO_ENCONTRADA", "No existe la cuenta del condominio.")
        query = select(MovimientoCaja).where(MovimientoCaja.condominio_id == cid)
        if cuenta_id is not None:
            query = query.where(MovimientoCaja.cuenta_id == cuenta_id)
        movimientos = (
            await self.session.scalars(
                query.order_by(MovimientoCaja.reconocido_en.desc(), MovimientoCaja.id)
                .offset(offset)
                .limit(limit)
            )
        ).all()
        return CajaResponse(
            cuentas=[
                CuentaCajaResponse(
                    id=c.id,
                    cuenta_referencia=c.cuenta_referencia,
                    moneda=c.moneda,
                    activa=c.activa,
                    saldo=await self.repository.saldo_caja(cid, c.id),
                )
                for c in cuentas
            ],
            movimientos=list(movimientos),
        )

    async def abrir_caja(self, actor, cid, request, clave):
        self._autorizar(actor, cid, escritura=True)
        await self._bloquear_contexto(cid, escritura=True)
        huella = _huella(request)
        previo = await self.repository.obtener_apertura_por_idempotencia(cid, clave)
        if previo is not None:
            _verificar_reintento(previo, huella)
            return AperturaCajaResponse.model_validate(previo)
        if request.fecha_corte > fecha_lima():
            raise APIError(
                422, "FECHA_APERTURA_INVALIDA", "La fecha de corte debe ser hoy o anterior."
            )
        documento = await self.repository.obtener_documento(cid, request.documento_id)
        if (
            documento is None
            or documento.tipo != "APERTURA_CAJA"
            or documento.egreso_id is not None
        ):
            raise APIError(
                404, "EVIDENCIA_APERTURA_NO_ENCONTRADA", "Adjunte el sustento de apertura."
            )
        usado = await self.session.scalar(
            select(AperturaCaja.id).where(
                AperturaCaja.condominio_id == cid, AperturaCaja.documento_id == documento.id
            )
        )
        if usado is not None:
            raise APIError(
                409, "EVIDENCIA_APERTURA_UTILIZADA", "El documento ya sustenta otra apertura."
            )
        cuenta = await self.session.scalar(
            select(CuentaCaja)
            .where(
                CuentaCaja.condominio_id == cid,
                CuentaCaja.moneda == request.moneda,
                func.lower(CuentaCaja.cuenta_referencia) == request.cuenta_referencia.lower(),
            )
            .limit(1)
        )
        if cuenta is None:
            cuenta = CuentaCaja(
                condominio_id=cid,
                moneda=request.moneda,
                cuenta_referencia=request.cuenta_referencia,
            )
            self.session.add(cuenta)
            await self.session.flush()
        if not cuenta.activa or await self.repository.obtener_apertura(cid, cuenta.id) is not None:
            raise APIError(
                409, "APERTURA_CAJA_EXISTENTE", "La cuenta ya tiene apertura o está inactiva."
            )
        apertura = await self.repository.agregar_apertura(
            AperturaCaja(
                condominio_id=cid,
                cuenta_id=cuenta.id,
                documento_id=documento.id,
                saldo=request.saldo,
                fecha_corte=request.fecha_corte,
                referencia=request.referencia,
                actor_id=UUID(actor["sub"]),
                idempotency_key=clave,
                request_hash=huella,
            )
        )
        movimiento = await self.repository.agregar_movimiento(
            MovimientoCaja(
                condominio_id=cid,
                cuenta_id=cuenta.id,
                apertura_id=apertura.id,
                tipo="APERTURA",
                importe=request.saldo,
                fecha_operacion=request.fecha_corte,
            )
        )
        resultado = AperturaCajaResponse.model_validate(apertura)
        await self._auditar(
            actor,
            cid,
            "CAJA_APERTURA_REGISTRADA",
            "SALDO_BANCARIO_CONCILIADO",
            {},
            {
                **resultado.model_dump(mode="json"),
                "moneda": cuenta.moneda,
                "movimiento_id": str(movimiento.id),
            },
        )
        await self._commit_or_conflict()
        return resultado
