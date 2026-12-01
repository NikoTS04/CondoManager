"""Aprobaciones y registro de transferencias bancarias confirmadas (CON-52)."""

from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from uuid import UUID

from sqlalchemy import select

from src.core.errors import APIError
from src.modules.egresos.models import (
    AprobacionEgreso,
    HistorialEgreso,
    MovimientoCaja,
    PagoEgreso,
    ReversoPago,
)
from src.modules.egresos.schemas import PagoEgresoResponse
from src.modules.egresos.service import EgresosService, _snapshot
from src.shared.fechas import fecha_lima

CERO = Decimal("0.00")


def _huella(request, recurso=None):
    return sha256(f"{recurso}:{request.model_dump_json()}".encode()).hexdigest()


def _verificar_reintento(registro, huella):
    if registro.request_hash != huella:
        raise APIError(409, "IDEMPOTENCIA_CONFLICTO", "La clave ya identifica otra operación.")


def _estado_pago(egreso):
    if egreso.monto_pagado == egreso.monto_aprobado:
        return "PAGADO"
    return "PAGO_PARCIAL" if egreso.monto_pagado else "APROBADO"


class FlujoEgresosService(EgresosService):
    async def _egreso_mutable(self, actor, cid, egreso_id):
        self._autorizar(actor, cid, escritura=True)
        await self._bloquear_contexto(cid, escritura=True)
        egreso = await self.repository.obtener_egreso(cid, egreso_id, bloquear=True)
        if egreso is None:
            raise APIError(404, "EGRESO_NO_ENCONTRADO", "No existe el egreso en este condominio.")
        return egreso

    @staticmethod
    def _verificar_version(egreso, version):
        if egreso.version != version:
            raise APIError(
                409,
                "EGRESO_VERSION_OBSOLETA",
                "Recargue el egreso antes de continuar.",
                {"version_actual": egreso.version},
            )

    @staticmethod
    def _exigir_estado(egreso, estados):
        if egreso.estado not in estados:
            raise APIError(
                409,
                "EGRESO_ESTADO_INVALIDO",
                "El estado del egreso no permite esta acción.",
                {"estado": egreso.estado},
            )

    async def _politica(self, cid):
        politica = await self.repository.configuracion_aprobacion(cid)
        if politica is None:
            raise APIError(
                409, "APROBACION_CONFIGURACION_REQUERIDA", "Configure el umbral de aprobación."
            )
        return politica

    @staticmethod
    def _aprobaciones_requeridas(egreso, politica):
        supera_pactado = (
            egreso.monto_pactado is not None and egreso.monto_solicitado > egreso.monto_pactado
        )
        if supera_pactado or egreso.monto_solicitado > politica.umbral:
            return politica.aprobaciones_sobre_umbral
        return politica.aprobaciones_hasta_umbral

    async def _registrar_transicion(self, actor, egreso, accion, motivo, anterior, extra=None):
        egreso.actualizado_en = datetime.now(UTC)
        posterior = {**_snapshot(egreso), **(extra or {})}
        await self.repository.agregar_historial(
            HistorialEgreso(
                condominio_id=egreso.condominio_id,
                egreso_id=egreso.id,
                accion=accion,
                estado_anterior=anterior["estado"],
                estado_nuevo=egreso.estado,
                monto_revisado=egreso.monto_solicitado,
                version_egreso=egreso.version,
                motivo=motivo,
                resultado="EXITOSO",
                actor_id=UUID(actor["sub"]),
                estado_anterior_snapshot=anterior,
                estado_posterior_snapshot=posterior,
            )
        )
        await self._auditar(actor, egreso.condominio_id, accion, motivo, anterior, posterior)

    async def _resultado_egreso(self, egreso):
        resultado = self._serializar(
            await self.repository.obtener_egreso(egreso.condominio_id, egreso.id),
            incluir_historial=True,
        )
        await self._commit_or_conflict()
        return resultado

    async def presentar(self, actor, cid, egreso_id, request):
        egreso = await self._egreso_mutable(actor, cid, egreso_id)
        self._verificar_version(egreso, request.version_esperada)
        self._exigir_estado(egreso, {"BORRADOR"})
        politica = await self._politica(cid)
        sustentos = [str(d.id) for d in egreso.documentos if d.tipo == "SUSTENTO"]
        if not sustentos:
            raise APIError(409, "EGRESO_SIN_SUSTENTO", "Adjunte el sustento antes de presentar.")
        anterior = _snapshot(egreso)
        egreso.estado = "PENDIENTE_APROBACION"
        await self._registrar_transicion(
            actor,
            egreso,
            "EGRESO_PRESENTADO",
            "REVISION_JUNTA",
            anterior,
            {
                "sustentos": sustentos,
                "aprobaciones_requeridas": self._aprobaciones_requeridas(egreso, politica),
                "politica_version": politica.version,
            },
        )
        return await self._resultado_egreso(egreso)

    async def decidir(self, actor, cid, egreso_id, request):
        egreso = await self._egreso_mutable(actor, cid, egreso_id)
        self._verificar_version(egreso, request.version_esperada)
        self._exigir_estado(egreso, {"PENDIENTE_APROBACION"})
        actor_id = UUID(actor["sub"])
        if actor_id == egreso.creado_por:
            raise APIError(
                403,
                "REGISTRADOR_NO_PUEDE_APROBAR",
                "El registrador no puede decidir sobre su egreso.",
            )
        actuales = [a for a in egreso.aprobaciones if a.version_egreso == egreso.version]
        if any(a.actor_id == actor_id for a in actuales):
            raise APIError(409, "APROBACION_DUPLICADA", "Este actor ya decidió sobre la versión.")
        politica = await self._politica(cid)
        anterior = _snapshot(egreso)
        motivo = request.motivo or "IMPORTE_REVISADO"
        if request.decision == "RECHAZAR":
            egreso.estado = "RECHAZADO"
            accion = "EGRESO_RECHAZADO"
        else:
            historial = await self.repository.historial_egreso(cid, egreso_id)
            minimo_presentacion = next(
                (
                    h.estado_posterior_snapshot.get("aprobaciones_requeridas", 0)
                    for h in reversed(historial)
                    if h.accion == "EGRESO_PRESENTADO" and h.version_egreso == egreso.version
                ),
                0,
            )
            minimo = max(minimo_presentacion, self._aprobaciones_requeridas(egreso, politica))
            if 1 + sum(a.decision == "APROBAR" for a in actuales) >= minimo:
                egreso.estado = "APROBADO"
                egreso.monto_aprobado = egreso.monto_solicitado
            accion = "EGRESO_APROBACION_REGISTRADA"
        decision = await self.repository.agregar_aprobacion(
            AprobacionEgreso(
                condominio_id=cid,
                egreso_id=egreso_id,
                version_egreso=egreso.version,
                monto_revisado=egreso.monto_solicitado,
                decision=request.decision,
                motivo=request.motivo,
                estado_anterior=anterior["estado"],
                estado_nuevo=egreso.estado,
                resultado="EXITOSO",
                actor_id=actor_id,
            )
        )
        await self._registrar_transicion(
            actor,
            egreso,
            accion,
            motivo,
            anterior,
            {
                "aprobacion_id": str(decision.id),
                "sustentos": [str(d.id) for d in egreso.documentos if d.tipo == "SUSTENTO"],
            },
        )
        return await self._resultado_egreso(egreso)

    async def reabrir(self, actor, cid, egreso_id, request):
        egreso = await self._egreso_mutable(actor, cid, egreso_id)
        self._verificar_version(egreso, request.version_esperada)
        self._exigir_estado(egreso, {"PENDIENTE_APROBACION", "RECHAZADO", "APROBADO"})
        anterior = _snapshot(egreso)
        egreso.estado, egreso.monto_aprobado = "BORRADOR", None
        egreso.version += 1
        await self._registrar_transicion(
            actor, egreso, "EGRESO_REABIERTO", request.motivo, anterior
        )
        return await self._resultado_egreso(egreso)

    async def cancelar(self, actor, cid, egreso_id, request):
        egreso = await self._egreso_mutable(actor, cid, egreso_id)
        self._verificar_version(egreso, request.version_esperada)
        self._exigir_estado(egreso, {"BORRADOR", "PENDIENTE_APROBACION", "APROBADO", "RECHAZADO"})
        anterior = _snapshot(egreso)
        egreso.estado, egreso.monto_aprobado = "CANCELADO", None
        egreso.version += 1
        await self._registrar_transicion(
            actor, egreso, "EGRESO_CANCELADO", request.motivo, anterior
        )
        return await self._resultado_egreso(egreso)

    async def _movimiento_pago(self, cid, pago_id):
        return await self.session.scalar(
            select(MovimientoCaja.id).where(
                MovimientoCaja.condominio_id == cid, MovimientoCaja.pago_id == pago_id
            )
        )

    async def registrar_pago(self, actor, cid, egreso_id, request, clave, *, confirmar=True):
        egreso = await self._egreso_mutable(actor, cid, egreso_id)
        scope = "CONFIRMAR" if confirmar else "FALLIDO"
        huella = _huella(request, egreso_id)
        previo = await self.repository.obtener_pago_por_idempotencia(cid, scope, clave)
        if previo is not None:
            _verificar_reintento(previo, huella)
            return PagoEgresoResponse.model_validate(previo, from_attributes=True).model_copy(
                update={
                    "movimiento_caja_id": await self._movimiento_pago(cid, previo.id),
                    "estado": "CONFIRMADO" if confirmar else "FALLIDO",
                }
            )

        self._exigir_estado(egreso, {"APROBADO", "PAGO_PARCIAL"})
        politica = await self._politica(cid)
        cuenta = await self.repository.obtener_cuenta(cid, request.cuenta_id, bloquear=True)
        if cuenta is None or not cuenta.activa:
            raise APIError(
                409, "CAJA_NO_CONFIGURADA", "Seleccione una cuenta operativa de este condominio."
            )
        if cuenta.moneda != egreso.moneda:
            raise APIError(
                409, "CAJA_MONEDA_INCOMPATIBLE", "La cuenta y el egreso deben usar la misma moneda."
            )
        apertura = await self.repository.obtener_apertura(cid, cuenta.id)
        if apertura is None:
            raise APIError(409, "CAJA_NO_CONFIGURADA", "La cuenta requiere apertura conciliada.")
        if not apertura.fecha_corte <= request.fecha_pago <= fecha_lima():
            raise APIError(
                422, "FECHA_PAGO_INVALIDA", "Use una fecha bancaria desde la apertura hasta hoy."
            )
        pendiente = egreso.monto_aprobado - egreso.monto_pagado
        if request.monto > pendiente:
            raise APIError(
                409, "PAGO_EXCEDE_APROBADO", "El importe excede el saldo aprobado pendiente."
            )
        if confirmar and not politica.pagos_parciales_habilitados and request.monto != pendiente:
            raise APIError(
                409, "PAGO_PARCIAL_DESHABILITADO", "Consigne el saldo pendiente completo."
            )

        if request.documento_id is not None:
            documento = await self.repository.obtener_documento(
                cid, request.documento_id, egreso_id=egreso_id
            )
            if documento is None or documento.tipo != "EVIDENCIA_PAGO":
                raise APIError(
                    404, "EVIDENCIA_PAGO_NO_ENCONTRADA", "Adjunte la evidencia de este egreso."
                )
            usado = await self.session.scalar(
                select(PagoEgreso.id)
                .where(PagoEgreso.condominio_id == cid, PagoEgreso.documento_id == documento.id)
                .limit(1)
            )
            if usado:
                raise APIError(
                    409, "EVIDENCIA_PAGO_UTILIZADA", "La evidencia ya sustenta un registro."
                )
        if confirmar:
            duplicado = await self.session.scalar(
                select(PagoEgreso.id)
                .where(
                    PagoEgreso.condominio_id == cid,
                    PagoEgreso.cuenta_id == cuenta.id,
                    PagoEgreso.fecha_pago == request.fecha_pago,
                    PagoEgreso.referencia == request.referencia,
                    PagoEgreso.idempotency_scope == "CONFIRMAR",
                )
                .limit(1)
            )
            if duplicado:
                raise APIError(
                    409, "REFERENCIA_PAGO_DUPLICADA", "La transferencia ya fue registrada."
                )

        saldo = await self.repository.saldo_caja(cid, cuenta.id)
        if confirmar and saldo < request.monto:
            raise APIError(409, "CAJA_SALDO_INSUFICIENTE", "La cuenta no tiene saldo suficiente.")
        anterior = {**_snapshot(egreso), "saldo_caja": f"{saldo:.2f}"}
        pago = await self.repository.agregar_pago(
            PagoEgreso(
                condominio_id=cid,
                egreso_id=egreso_id,
                cuenta_id=cuenta.id,
                moneda=cuenta.moneda,
                documento_id=request.documento_id,
                monto=request.monto,
                fecha_pago=request.fecha_pago,
                referencia=request.referencia,
                estado="CONFIRMADO" if confirmar else "FALLIDO",
                actor_id=UUID(actor["sub"]),
                idempotency_scope=scope,
                idempotency_key=clave,
                request_hash=huella,
            )
        )
        movimiento_id = None
        if confirmar:
            movimiento = await self.repository.agregar_movimiento(
                MovimientoCaja(
                    condominio_id=cid,
                    cuenta_id=cuenta.id,
                    pago_id=pago.id,
                    tipo="PAGO_EGRESO",
                    importe=-request.monto,
                    fecha_operacion=request.fecha_pago,
                )
            )
            movimiento_id = movimiento.id
            saldo -= request.monto
            egreso.monto_pagado += request.monto
            egreso.estado = _estado_pago(egreso)
        await self._registrar_transicion(
            actor,
            egreso,
            "PAGO_EGRESO_CONFIRMADO" if confirmar else "PAGO_EGRESO_FALLIDO",
            "TRANSFERENCIA_DOCUMENTADA" if confirmar else request.motivo,
            anterior,
            {
                "pago_id": str(pago.id),
                "cuenta_id": str(cuenta.id),
                "documento_id": str(pago.documento_id) if pago.documento_id else None,
                "saldo_caja": f"{saldo:.2f}",
            },
        )
        resultado = PagoEgresoResponse.model_validate(pago).model_copy(
            update={"movimiento_caja_id": movimiento_id}
        )
        await self._commit_or_conflict()
        return resultado

    async def revertir(self, actor, cid, egreso_id, pago_id, request, clave):
        egreso = await self._egreso_mutable(actor, cid, egreso_id)
        pago = next((p for p in egreso.pagos if p.id == pago_id), None)
        if pago is None:
            raise APIError(404, "PAGO_EGRESO_NO_ENCONTRADO", "No existe el pago del egreso.")
        huella = _huella(request, pago_id)
        previo = await self.repository.obtener_reverso_por_idempotencia(cid, clave)
        if previo is not None:
            _verificar_reintento(previo, huella)
            return {
                "id": previo.id,
                "pago_id": pago.id,
                "estado": "REVERSADO",
                "monto": f"{previo.monto:.2f}",
            }
        if pago.estado != "CONFIRMADO":
            raise APIError(409, "PAGO_NO_REVERSABLE", "Solo se puede revertir un pago confirmado.")
        cuenta = await self.repository.obtener_cuenta(cid, pago.cuenta_id, bloquear=True)
        saldo = await self.repository.saldo_caja(cid, cuenta.id)
        anterior = {**_snapshot(egreso), "saldo_caja": f"{saldo:.2f}"}
        reverso = await self.repository.agregar_reverso(
            ReversoPago(
                condominio_id=cid,
                pago_id=pago_id,
                monto=pago.monto,
                motivo=request.motivo,
                actor_id=UUID(actor["sub"]),
                idempotency_key=clave,
                request_hash=huella,
            )
        )
        await self.repository.agregar_movimiento(
            MovimientoCaja(
                condominio_id=cid,
                cuenta_id=cuenta.id,
                reverso_id=reverso.id,
                tipo="REVERSO_PAGO",
                importe=pago.monto,
                fecha_operacion=fecha_lima(),
            )
        )
        pago.estado = "REVERSADO"
        egreso.monto_pagado -= pago.monto
        egreso.estado = _estado_pago(egreso)
        await self._registrar_transicion(
            actor,
            egreso,
            "PAGO_EGRESO_REVERSADO",
            request.motivo,
            anterior,
            {
                "pago_id": str(pago.id),
                "reverso_id": str(reverso.id),
                "saldo_caja": f"{saldo + pago.monto:.2f}",
            },
        )
        resultado = {
            "id": reverso.id,
            "pago_id": pago.id,
            "estado": "REVERSADO",
            "monto": f"{pago.monto:.2f}",
        }
        await self._commit_or_conflict()
        return resultado
