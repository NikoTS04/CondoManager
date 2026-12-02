"""Contratos Pydantic del cierre mensual y el balance PDF."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

Moneda = Literal["PEN", "USD"]
EstadoCierre = Literal["EN_REVISION", "CERRADO"]
Periodo = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")]
Dinero = Annotated[str, StringConstraints(pattern=r"^(?:0|[1-9][0-9]{0,9})\.[0-9]{2}$")]
Saldo = Annotated[str, StringConstraints(pattern=r"^-?(?:0|[1-9][0-9]{0,9})\.[0-9]{2}$")]
Hash = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class EjecutarCierreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    periodo: Periodo


class DiferenciaCierre(BaseModel):
    codigo: str
    mensaje: str
    referencia: str | None = None


class CierreMensualResumen(BaseModel):
    id: UUID
    condominio_id: UUID
    periodo: Periodo
    estado: EstadoCierre
    moneda: Moneda
    total_ingresos: Dinero
    total_egresos: Saldo
    total_cuentas_por_cobrar: Dinero
    saldo_caja: Saldo
    diferencias: list[DiferenciaCierre]
    ejecutado_por: UUID
    ejecutado_en: datetime
    cerrado_en: datetime | None
    hash_contenido: Hash


class CierreMensualDetalle(CierreMensualResumen):
    contenido: dict


class ListaCierres(BaseModel):
    items: list[CierreMensualResumen]
    hay_mas: bool
