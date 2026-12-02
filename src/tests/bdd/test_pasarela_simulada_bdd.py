"""Aceptación ejecutable: pasarela, aprobación y compensación en PostgreSQL real."""

import asyncio
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pytest_bdd import given, scenarios, then, when
from sqlalchemy import func, select

from src.core.models_audit import AuditoriaLogORM
from src.main import app
from src.modules.condominios.models import Departamento
from src.modules.pagos.models import ImputacionPago
from src.modules.pagos.models_persistencia import ArchivoVoucher, EventoPagoOutbox
from src.modules.reservas.models import CobroReserva
from src.shared.fechas import fecha_lima
from src.tests.integration.test_catalogo_areas_db import turno
from src.tests.pagos_db import did

pytestmark = pytest.mark.postgres
scenarios("../../../specs/02-domains/02-pagos-y-moras/features/pasarela_simulada.feature")


@pytest.fixture
def flujo_reservas(db_pagos):
    with TestClient(app) as client:

        def login(email, password):
            r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
            assert r.status_code == 200, r.text
            return {"Authorization": "Bearer " + r.json()["access_token"]}

        yield {
            "client": client,
            "base": db_pagos,
            "residente": login("residente102@villabonita3.pe", "Residente123!"),
            "junta": login("admin@villabonita3.pe", "Admin123!"),
        }


@given("dos reservas pagables de mi unidad")
def reservas_pagables(flujo_reservas):
    f = flujo_reservas
    f["reservas"] = []
    for area in ("11111111-1111-1111-1111-111111111101", "11111111-1111-1111-1111-111111111102"):
        r = f["client"].post(
            "/api/v1/reservas", headers=f["residente"], json=turno(f["base"], area)
        )
        assert r.status_code == 201, r.text
        f["reservas"].append(r.json()["id"])


@when("reporto un pago simulado por Yape dos veces")
def simular(flujo_reservas):
    f = flujo_reservas
    body = {
        "departamento_id": str(did("102")),
        "banco": "YAPE",
        "numero_operacion": f"SIM-{uuid4()}",
        "fecha_operacion": fecha_lima().isoformat(),
        "monto": "50.00",
        "reserva_ids": f["reservas"],
    }
    f["reportes"] = [
        f["client"].post("/api/v1/pagos/pasarela-simulada", headers=f["residente"], json=body)
        for _ in range(2)
    ]


@then("recibo el mismo comprobante en revisión con plantilla privada")
def mismo_comprobante(flujo_reservas):
    f = flujo_reservas
    a, b = f["reportes"]
    assert a.status_code == 202, a.text
    assert b.status_code == 200, b.text
    f["id"] = a.json()["comprobante_id"]
    assert b.json()["comprobante_id"] == f["id"]
    r = f["client"].get("/api/v1/pagos/comprobantes", headers=f["residente"])
    assert r.json()[0]["origen"] == "PASARELA_SIMULADA"
    archivo = f["client"].get(f"/api/v1/pagos/{f['id']}/voucher", headers=f["residente"])
    assert archivo.status_code == 200
    with Image.open(BytesIO(archivo.content)) as imagen:
        assert imagen.format == "PNG" and imagen.size == (960, 680)
    assert f["client"].get(f"/api/v1/pagos/{f['id']}/voucher").status_code == 401

    async def contar():
        async with f["base"].sessions() as db:
            assert await db.scalar(select(func.count()).select_from(ArchivoVoucher)) == 1

    asyncio.run(contar())


@then("las reservas siguen pendientes de pago")
def pendientes(flujo_reservas):
    f = flujo_reservas
    r = f["client"].get(
        "/api/v1/pagos/reservas-pendientes",
        headers=f["residente"],
        params={"departamento_id": str(did("102"))},
    )
    assert r.status_code == 200, r.text
    assert len(r.json()) == 2
    assert "no-store" in r.headers["cache-control"]


@when("Junta aprueba el comprobante dos veces")
def aprobar(flujo_reservas):
    f = flujo_reservas
    a, b = [
        f["client"].post(
            f"/api/v1/pagos/{f['id']}/conciliar", headers=f["junta"], json={"decision": "APROBADO"}
        )
        for _ in range(2)
    ]
    assert a.status_code == b.status_code == 200, (a.text, b.text)
    assert a.json() == b.json()
    assert a.json()["monto_imputado"] == "50.00"
    assert a.json()["saldo_a_favor_generado"] == "0.00"


@then("existen dos cobros sin crédito ni imputación de cuotas")
def cobros_unicos(flujo_reservas):
    f = flujo_reservas

    async def verificar():
        async with f["base"].sessions() as db:
            cobros = list(await db.scalars(select(CobroReserva)))
            assert len(cobros) == 2
            assert {c.comprobante_id for c in cobros} == {UUID(f["id"])}
            assert sum(c.monto for c in cobros) == 50
            assert await db.scalar(select(func.count()).select_from(ImputacionPago)) == 0
            assert (await db.get(Departamento, did("102"))).saldo_a_favor == 0
            assert await db.scalar(select(func.count()).select_from(EventoPagoOutbox)) == 2
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(AuditoriaLogORM)
                    .where(AuditoriaLogORM.accion_ejecutada == "PAGO_RESERVA_APROBADO")
                )
                == 2
            )

    asyncio.run(verificar())
    r = f["client"].get(
        f"/api/v1/cuotas/departamentos/{did('102')}/estado-cuenta", headers=f["residente"]
    )
    assert r.status_code == 200, r.text
    assert r.json()["deuda_actual"] == "0.00"
    lista = f["client"].get("/api/v1/reservas", headers=f["residente"])
    assert all(r["estado_pago"] == "PAGADO" for r in lista.json())


@when("cancelo una reserva pagada dos veces")
def cancelar(flujo_reservas):
    f = flujo_reservas
    f["cancelaciones"] = [
        f["client"].post(
            f"/api/v1/reservas/{f['reservas'][0]}/cancelar",
            headers=f["residente"],
            json={"motivo": "Cambio de planes"},
        )
        for _ in range(2)
    ]


@then("el ajuste pendiente conserva el importe del cobro original")
def ajuste_pendiente(flujo_reservas):
    a, b = flujo_reservas["cancelaciones"]
    assert a.status_code == b.status_code == 200, (a.text, b.text)
    assert a.json() == b.json()
    assert a.json()["ajuste_economico"] == {
        "estado": "PENDIENTE",
        "monto": "25.00",
        "referencia": None,
    }
