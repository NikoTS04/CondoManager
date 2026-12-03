"""Contratos Pydantic del cierre mensual y el balance PDF."""

from datetime import date, datetime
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


class FilaMorosidad(BaseModel):
    cuota_id: UUID
    departamento_id: UUID
    unidad: str
    periodo: Periodo
    fecha_vencimiento: date
    exigible: str
    pagado: str
    pendiente: str
    mora_emitida: str
    mora_pendiente: str
    capital_pendiente: str
    antiguedad: str
    estado: Literal["AL_DIA", "DEUDOR", "EN_MORA"]


class ReporteMorosidad(BaseModel):
    moneda: Moneda
    fecha_corte: date
    generado_en: datetime
    total_filas: int
    totales: dict[str, str]
    items: list[FilaMorosidad]
    hay_mas: bool


class Indicadores(BaseModel):
    periodo: Periodo
    moneda: Moneda
    generado_en: datetime
    fecha_corte: date
    fecha_deuda: date
    morosidad_porcentaje: str | None
    deuda_vencida: str
    ingresos: str
    egresos: str
    flujo_neto: str
    saldo_caja: str
    fondo_moras_disponible: str
    fondo_reserva: str | None
    fondo_reserva_motivo: str


class BalancePublicado(BaseModel):
    periodo: Periodo
    publicado_en: datetime


class ListaPublicados(BaseModel):
    items: list[BalancePublicado]
    hay_mas: bool


class PresupuestoResumen(BaseModel):
    estado: Literal["BORRADOR", "APROBADO"]
    monto_total: str
    moneda: Moneda


class CierreResumen(BaseModel):
    periodo: Periodo
    estado: EstadoCierre
    publicado_en: datetime | None


class DashboardResumen(BaseModel):
    indicadores: Indicadores
    comprobantes_pendientes: int
    comprobantes_observados: int
    unidades_activas: int
    unidades_inactivas: int
    unidades_deudoras: int
    presupuesto: PresupuestoResumen | None
    cuotas_emitidas: int
    ultimo_cierre: CierreResumen | None
