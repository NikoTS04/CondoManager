"""Aceptación sobre API y PostgreSQL: alcance general y confirmación de duplicados."""

import asyncio
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pytest_bdd import given, scenarios, then, when

from src.main import app
from src.modules.usuarios.piloto import vinculo_piloto
from src.tests.integration.test_alta_usuarios_db import login
from src.tests.integration.test_incidencias_db import reportar, residente

scenarios("../../../specs/02-domains/07-tickets-incidencias/portal_residente.feature")
pytestmark = pytest.mark.postgres


@pytest.fixture
def caso(db_usuarios):
    return {}


def ejecutar(accion):
    async def run():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await accion(client)
    return asyncio.run(run())


@given("un reporte abierto para todo el condominio")
def abierto(caso):
    async def accion(client):
        h = await residente(client)
        r = await reportar(client, h, alcance="CONDOMINIO")
        assert r.status_code == 201, r.text
        return r.json()
    caso["general"] = ejecutar(accion)


@when("otro residente intenta reportar la misma categoría en su torre")
def intentar(caso):
    async def accion(client):
        h = await login(client, "moroso402@villabonita3.pe", "Moroso123!")
        h["Idempotency-Key"] = str(uuid4())
        did = vinculo_piloto("402", "PROPIETARIO_TITULAR")["departamento_id"]
        r = await reportar(client, h, departamento_id=did)
        return h, did, r
    caso["headers"], caso["did"], caso["conflicto"] = ejecutar(accion)


@then("recibe un aviso de posible duplicado sin descripción privada")
def aviso(caso):
    r = caso["conflicto"]
    assert r.status_code == 409 and r.json()["error_code"] == "INCIDENCIA_DUPLICADA"
    item = r.json()["detalles"]["items"][0]
    assert item["id"] == caso["general"]["id"] and item["alcance"] == "CONDOMINIO"
    assert "descripcion" not in item


@when("confirma que desea reportar de todas formas")
def confirmar(caso):
    async def accion(client):
        return await reportar(client, caso["headers"], departamento_id=caso["did"], confirmar_duplicado="true")
    caso["creado"] = ejecutar(accion)
    assert caso["creado"].status_code == 201


@then("se registra una sola vez y el reintento devuelve el mismo ID")
def reintento(caso):
    async def accion(client):
        return await reportar(client, caso["headers"], departamento_id=caso["did"])
    r = ejecutar(accion)
    assert r.status_code == 200 and r.json() == caso["creado"].json()
