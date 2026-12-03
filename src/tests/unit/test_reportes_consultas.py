"""Componentes de deuda y privacidad sin dependencia de PostgreSQL."""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.modules.reportes.consultas import mora_pendiente
from src.modules.reportes.publicaciones import contenido_publico


@pytest.mark.parametrize(
    "diaria,pagado,cobrada,esperado",
    [
        (False, "5.00", "0.00", "15.00"),
        (False, "30.00", "0.00", "0.00"),
        (True, "30.00", "5.00", "15.00"),
        (True, "30.00", "25.00", "0.00"),
    ],
)
def test_mora_pendiente_respeta_componente_y_prelacion(diaria, pagado, cobrada, esperado):
    cuota = SimpleNamespace(
        monto_mora=Decimal("20.00"),
        monto_pagado=Decimal(pagado),
        monto_pendiente=Decimal("50.00"),
        politica_mora_aplicada={"modalidad": "MONTO_DIARIO"} if diaria else None,
    )
    assert mora_pendiente(cuota, Decimal(cobrada)) == Decimal(esperado)


def test_resumen_publico_no_muta_snapshot():
    datos = {
        "ingresos": {"detalle": ["privado"]},
        "egresos": {"detalle": ["proveedor"], "reversos": ["referencia"]},
        "cuentas_por_cobrar": {"detalle": ["deuda"]},
        "recaudacion": {"detalle_unidades": ["unidad"]},
        "caja": {"cuentas": ["cuenta privada"]},
    }
    publico = contenido_publico(datos)
    assert publico["cuentas_por_cobrar"]["detalle"] == []
    assert datos["cuentas_por_cobrar"]["detalle"] == ["deuda"]
