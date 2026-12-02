"""Esquemas Pydantic para el Dominio de Pagos, Conciliación y Moras (Tarqui - PROC-02).

Alineados formalmente con OpenAPI 3.1: specs/03-contracts/openapi/condomanager.openapi.yaml
"""

import uuid
from datetime import date, time
from decimal import Decimal
from typing import Annotated, Literal, Optional

from fastapi import UploadFile
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from src.modules.pagos.canales import validar_operacion

DineroPendiente = Annotated[str, Field(pattern=r"^\d+\.\d{2}$")]


class CuotaPendienteDTO(BaseModel):
    cuota_id: uuid.UUID
    periodo: str
    concepto: str
    fecha_emision: date
    fecha_vencimiento: date
    estado: Literal["EMITIDA", "PENDIENTE", "PAGO_PARCIAL", "PAGADA", "VENCIDA", "EN_MORA"]
    monto_total_exigible: DineroPendiente
    monto_pagado: DineroPendiente
    monto_pendiente: DineroPendiente
    monto_pagable: DineroPendiente


class CuotasPendientesDTO(BaseModel):
    departamento_id: uuid.UUID
    condominio_id: uuid.UUID
    moneda: Literal["PEN", "USD"]
    total_pendiente: DineroPendiente
    total_pagable: DineroPendiente
    cuotas: list[CuotaPendienteDTO]


class DatosPagoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    departamento_id: uuid.UUID
    cargos_incidencia_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    reserva_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)

    @field_validator("cargos_incidencia_ids", "reserva_ids")
    @classmethod
    def destinos_unicos(cls, valor):
        if len(valor) != len(set(valor)):
            raise ValueError("No repita destinos.")
        return sorted(valor, key=str)

    @model_validator(mode="after")
    def grupo_unico(self):
        if self.cargos_incidencia_ids and self.reserva_ids:
            raise ValueError("No mezcle incidencias y reservas en un comprobante.")
        return self

    banco: str = Field(..., min_length=1, max_length=50, json_schema_extra={"example": "YAPE"})
    fecha_operacion: date = Field(..., json_schema_extra={"example": "2026-10-15"})
    monto: Decimal = Field(
        ...,
        gt=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
        json_schema_extra={"example": "150.00"},
    )

    @field_validator("monto", mode="before")
    @classmethod
    def monto_decimal(cls, valor):
        import re

        if isinstance(valor, str) and not re.fullmatch(r"(?:0|[1-9][0-9]{0,9})\.[0-9]{2}", valor):
            raise ValueError("Use un importe de dos decimales sin notación exponencial")
        if not isinstance(valor, (str, Decimal)):
            raise ValueError("Use una cadena decimal")
        return valor

    @field_validator("banco")
    @classmethod
    def banco_canonico(cls, valor: str) -> str:
        banco = "".join(valor.split()).upper()
        if banco not in {"YAPE", "PLIN", "BCP", "INTERBANK", "BBVA", "SCOTIABANK"}:
            raise ValueError("Banco no permitido")
        return banco


class PagoEnLineaRequest(DatosPagoRequest):
    pass


class ReportarPagoRequest(DatosPagoRequest):
    numero_operacion: str = Field(..., min_length=1, max_length=50)

    @field_validator("numero_operacion")
    @classmethod
    def operacion_no_vacia(cls, valor: str) -> str:
        if not valor.strip():
            raise ValueError("Indique el número de operación")
        return "".join(valor.split())


class ReportarPagoFormulario(ReportarPagoRequest):
    archivo_voucher: UploadFile

    @field_validator("numero_operacion", mode="before")
    @classmethod
    def operacion_manual(cls, valor, info):
        return validar_operacion(info.data.get("banco", ""), valor)


class ReportarPagoSimuladoRequest(ReportarPagoRequest):
    @field_validator("numero_operacion")
    @classmethod
    def operacion_simulada(cls, valor):
        if not valor.upper().startswith("SIM-"):
            raise ValueError("Use una operación SIM-UUID estable para reintentos.")
        try:
            return f"SIM-{uuid.UUID(valor[4:])}"
        except ValueError as exc:
            raise ValueError("Use una operación SIM-UUID válida.") from exc


class ReservaPendienteDTO(BaseModel):
    reserva_id: uuid.UUID
    concepto: str
    fecha_reserva: date
    hora_inicio: time
    hora_fin: time
    moneda: Literal["PEN", "USD"]
    pendiente: DineroPendiente


class SubsanarVoucherRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    archivo_voucher: UploadFile


class RespuestaMonetaria(BaseModel):
    @field_serializer(
        "monto",
        "monto_imputado",
        "nuevo_saldo_departamento",
        "saldo_a_favor_generado",
        check_fields=False,
        when_used="json",
    )
    def dinero(self, valor: Decimal):
        return f"{valor:.2f}"


class ComprobanteRecibidoResponse(BaseModel):
    comprobante_id: uuid.UUID
    estado: Literal["EN_REVISION", "APROBADO", "OBSERVADO", "RECHAZADO"] = "EN_REVISION"
    mensaje: str = "Comprobante recibido. En proceso de conciliación por la Junta Directiva."
    idempotency_hash: str
    numero_operacion: str | None = None
    codigo: Literal["COMPROBANTE_RECIBIDO", "VOUCHER_EN_EVALUACION", "PAGO_YA_REGISTRADO"] = "COMPROBANTE_RECIBIDO"


class ComprobantePagoDTO(RespuestaMonetaria):
    id: uuid.UUID
    departamento_id: uuid.UUID
    cargos_incidencia_ids: list[uuid.UUID] = Field(default_factory=list)
    reserva_ids: list[uuid.UUID] = Field(default_factory=list)
    origen: Literal["REPORTE_MANUAL", "PASARELA_SIMULADA"] = "REPORTE_MANUAL"
    banco: str
    numero_operacion: str
    fecha_operacion: date
    monto: Decimal
    estado: Literal["EN_REVISION", "APROBADO", "OBSERVADO", "RECHAZADO"]
    idempotency_hash: str
    url_voucher: str
    motivo_rechazo: Optional[str] = None


class ConciliarPagoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str = Field(
        ..., pattern=r"^(APROBADO|RECHAZADO|OBSERVADO)$", json_schema_extra={"example": "APROBADO"}
    )
    motivo_rechazo: Optional[str] = Field(default=None, min_length=1, max_length=2000)
    notas_internas: Optional[str] = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def motivo_publico(self):
        if self.decision != "APROBADO" and not (self.motivo_rechazo or "").strip():
            raise ValueError("Indique el motivo público de observación o rechazo")
        return self


class ConciliacionResultResponse(RespuestaMonetaria):
    comprobante_id: uuid.UUID
    estado_final: Literal["APROBADO", "OBSERVADO", "RECHAZADO"]
    monto_imputado: Decimal = Field(ge=0)
    nuevo_saldo_departamento: Decimal = Field(ge=0)
    saldo_a_favor_generado: Decimal = Field(ge=0)
    departamento_habilitado_reservas: bool
    motivo_rechazo: Optional[str] = None


class SolvenciaResponse(BaseModel):
    departamento_id: uuid.UUID
    saldo_vencido: Decimal
    habilitado_reservas: bool


class CoberturaPagoDTO(BaseModel):
    tipo: Literal["CUOTAS", "INCIDENCIAS", "RESERVAS"]
    obligacion_id: uuid.UUID
    comprobante_id: uuid.UUID
    estado: Literal["EN_REVISION", "OBSERVADO"]
    conflicto: bool = False


class CoberturasPagoResponse(BaseModel):
    departamento_id: uuid.UUID
    coberturas: list[CoberturaPagoDTO]


class CanalPagoDTO(BaseModel):
    codigo: str
    nombre: str
    longitudes: list[int]
    patron: str
    ayuda: str


class EvaluarMorasRequest(BaseModel):
    condominio_id: uuid.UUID
    fecha_corte: date = Field(default_factory=date.today)


class EvaluarMorasResponse(BaseModel):
    cuotas_evaluadas: int
    moras_aplicadas: int
    cuotas_postergadas_por_revision: int
    monto_total_moras: Decimal
