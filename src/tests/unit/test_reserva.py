"""Validación monetaria del historial de reserva por fecha."""
from datetime import date
from decimal import Decimal

import pytest

from src.core.errors import APIError
from src.modules.reportes.reserva import validar_historia


def test_neto_del_dia_y_decimales_exactos():
    dia = date(2025, 1, 1)
    assert validar_historia([(dia, Decimal("0.10"))], dia, Decimal("0.20")) == Decimal("0.30")
    assert validar_historia([(dia, Decimal("-10.00"))], dia, Decimal("10.00")) == Decimal("0.00")


def test_saldo_final_positivo_no_oculta_saldo_historico_negativo():
    with pytest.raises(APIError) as error:
        validar_historia([(date(2025, 1, 1), Decimal("10.00")),
                          (date(2025, 2, 1), Decimal("100.00"))],
                         date(2025, 1, 2), Decimal("-20.00"))
    assert error.value.error_code == "RESERVA_SALDO_INSUFICIENTE"


def test_tope_monetario():
    with pytest.raises(APIError):
        validar_historia([(date(2025, 1, 1), Decimal("9999999999.99"))],
                         date(2025, 1, 1), Decimal("0.01"))
