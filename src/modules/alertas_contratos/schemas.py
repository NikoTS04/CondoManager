"""Esquemas de consulta de alertas de contratos (CON-50)."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class AvisoContratoDTO(BaseModel):
    id: UUID
    contrato_id: UUID
    numero_contrato: str
    proveedor_razon_social: str
    umbral_dias: int
    prioridad: Literal["INFORMATIVA", "PRIORITARIA"]
    fecha_fin: date
    dias_restantes: int
    fecha_evaluacion: date
