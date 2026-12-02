"""Contrato de simulación y compatibilidad del PNG con el almacén real de vouchers."""

from datetime import date
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.modules.pagos.pasarela_simulada import generar_voucher_simulado
from src.modules.pagos.schemas import ReportarPagoSimuladoRequest
from src.modules.pagos.storage import VoucherStorage


def datos(**extra):
    return {
        "departamento_id": uuid4(),
        "banco": "YAPE",
        "numero_operacion": f"SIM-{uuid4()}",
        "fecha_operacion": date(2026, 12, 2),
        "monto": "25.01",
        **extra,
    }


@pytest.mark.parametrize("canal", ["YAPE", "PLIN", "BCP", "INTERBANK", "BBVA", "SCOTIABANK"])
def test_canal_genera_png_aceptado_por_storage_privado(tmp_path, canal):
    request = ReportarPagoSimuladoRequest(**datos(banco=canal))
    png = generar_voucher_simulado(request, "PEN")
    storage = VoucherStorage(tmp_path)
    nombre, content_type = storage.guardar(png)
    assert content_type == "image/png" and storage.ruta(nombre).read_bytes() == png


@pytest.mark.parametrize(
    "extra",
    [
        {"numero_operacion": "12345"},
        {"numero_operacion": "SIM-invalido"},
        {"monto": 25.01},
        {"monto": "25.001"},
        {"archivo_voucher": "inventado"},
        {"reserva_ids": [str(uuid4())], "cargos_incidencia_ids": [str(uuid4())]},
    ],
)
def test_rechaza_contratos_ambiguos_o_importes_no_decimales(extra):
    with pytest.raises(ValidationError):
        ReportarPagoSimuladoRequest(**datos(**extra))
