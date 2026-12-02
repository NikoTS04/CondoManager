"""Reglas puras y contrato formal de REP-03/REP-04."""

from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from jsonschema import Draft202012Validator, FormatChecker
from pypdf import PdfReader

from src.core.errors import APIError
from src.modules.reportes.pdf import generar_balance_pdf
from src.modules.reportes.service import _hash_contenido, _validar_periodo
from src.modules.reportes.snapshot import _antiguedad, rango_periodo

CONTRATO = yaml.safe_load(
    (
        Path(__file__).resolve().parents[3] / "specs/03-contracts/openapi/reportes.schemas.yaml"
    ).read_text()
)


def validar_contrato(datos, nombre):
    Draft202012Validator(
        {"$ref": f"#/schemas/{nombre}", **CONTRATO}, format_checker=FormatChecker()
    ).validate(datos)


@pytest.mark.parametrize("periodo, ultimo", [("2024-02", 29), ("2025-02", 28), ("2025-12", 31)])
def test_rango_calendario(periodo, ultimo):
    inicio, fin = rango_periodo(periodo)
    assert inicio.day == 1 and fin.day == ultimo
    assert fin.strftime("%Y-%m") == periodo


@pytest.mark.parametrize("periodo", ["2025-00", "2025-13", "0000-01", "2025-1", "٢٠٢٥-01"])
def test_periodos_invalidos(periodo):
    with pytest.raises(APIError):
        _validar_periodo(periodo, solo_formato=True)


@pytest.mark.parametrize(
    "dias, tramo",
    [
        (-1, "POR_VENCER"),
        (0, "0-30"),
        (30, "0-30"),
        (31, "31-60"),
        (60, "31-60"),
        (61, "61-90"),
        (90, "61-90"),
        (91, ">90"),
    ],
)
def test_limites_antiguedad(dias, tramo):
    corte = date(2025, 1, 31)
    assert _antiguedad(corte - timedelta(days=dias), corte) == tramo


def test_hash_canonico_y_contrato_admite_egresos_negativos():
    assert _hash_contenido({"b": "0.10", "a": "á"}) == _hash_contenido({"a": "á", "b": "0.10"})
    assert _hash_contenido({"a": "0.10"}) != _hash_contenido({"a": "0.11"})
    resumen = {
        "id": str(uuid4()),
        "condominio_id": str(uuid4()),
        "periodo": "2025-01",
        "estado": "CERRADO",
        "moneda": "PEN",
        "total_ingresos": "0.00",
        "total_egresos": "-50.00",
        "total_cuentas_por_cobrar": "0.00",
        "saldo_caja": "0.00",
        "diferencias": [],
        "ejecutado_por": str(uuid4()),
        "ejecutado_en": datetime.now(UTC).isoformat(),
        "cerrado_en": datetime.now(UTC).isoformat(),
        "hash_contenido": "a" * 64,
    }
    validar_contrato(resumen, "CierreMensualResumen")
    validar_contrato({**resumen, "contenido": {}}, "CierreMensualDetalle")
    validar_contrato({"items": [resumen], "hay_mas": False}, "ListaCierres")


def test_pdf_pagina_detalle_y_escapa_texto():
    contenido = {
        "moneda": "PEN",
        "periodo": "2025-01",
        "fecha_corte": "2025-01-31",
        "resumen": {
            "ingresos": "123.45",
            "egresos": "0.00",
            "flujo_neto": "123.45",
            "saldo_caja": "0.00",
            "cuentas_por_cobrar": "0.00",
        },
        "recaudacion": {
            "emitido": "0.00",
            "cobrado": "123.45",
            "pendiente": "0.00",
            "unidades_al_dia": 1,
            "unidades_deudoras": 0,
        },
        "ingresos": {
            "detalle": [
                {"unidad": f"Torre <A> & B - {i}", "fecha": "2025-01-01", "monto": "123.45"}
                for i in range(200)
            ]
        },
        "egresos": {"detalle": [], "reversos": []},
        "caja": {"cuentas": []},
        "cuentas_por_cobrar": {"detalle": []},
    }
    pdf = generar_balance_pdf(
        condominio_nombre="Torre <A> & B",
        contenido=contenido,
        hash_contenido="a" * 64,
        cerrado_en=datetime.now(UTC),
    )
    lector = PdfReader(BytesIO(pdf))
    assert len(lector.pages) > 1
    texto = "\n".join(p.extract_text() for p in lector.pages)
    assert "Torre <A> & B - 199" in texto
    assert "123.45" in texto and "2025-01" in texto
