"""Obligaciones reales y metadatos compartidos sin acceso a reportes privados."""

from datetime import date
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from uuid import UUID, uuid4

import pytest
import yaml
from alembic.migration import MigrationContext
from alembic.operations import Operations
from jsonschema import Draft202012Validator, FormatChecker
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from src.core.models_audit import AuditoriaLogORM
from src.modules.condominios.models import Departamento, Edificio
from src.modules.cuotas.models import CuotaMantenimiento
from src.modules.incidencias.models import Incidencia
from src.modules.usuarios.piloto import vinculo_piloto
from src.tests.integration.test_alta_usuarios_db import login
from src.tests.integration.test_incidencias_db import RUTA, reportar, residente

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]


def contrato(fragmento, nombre, datos):
    ruta = Path(__file__).resolve().parents[3] / "specs/03-contracts/openapi" / fragmento
    doc = yaml.safe_load(ruta.read_text())
    Draft202012Validator(
        {"$ref": f"#/components/schemas/{nombre}", "components": doc["components"]},
        format_checker=FormatChecker(),
    ).validate(datos)


async def test_cuotas_pagables_exactas_autorizadas_y_sin_mutaciones(api_usuarios, monkeypatch):
    client, base = api_usuarios
    monkeypatch.setattr("src.modules.pagos.cuotas_pendientes.fecha_lima", lambda: date(2026, 12, 1))
    did = UUID(vinculo_piloto("102", "PROPIETARIO_TITULAR")["departamento_id"])
    async with base.sessions() as db, db.begin():
        for mes, total, pagado, extraordinaria, emision, vence in (
            ("2026-10", "139.65", "20.00", "0.00", date(2026, 10, 1), date(2026, 10, 10)),
            ("2026-11", "50.00", "50.00", "0.00", date(2026, 11, 1), date(2026, 11, 10)),
            ("2026-12", "150.00", "0.00", "50.00", date(2026, 12, 1), date(2026, 12, 10)),
            ("2027-01", "200.00", "0.00", "0.00", date(2027, 1, 1), date(2027, 1, 10)),
        ):
            db.add(CuotaMantenimiento(
                departamento_id=did, periodo=mes, monto_ordinario=Decimal(total)-Decimal(extraordinaria),
                monto_extraordinario=Decimal(extraordinaria), monto_total_exigible=Decimal(total),
                monto_pagado=Decimal(pagado), fecha_emision=emision, fecha_vencimiento=vence,
                estado="PENDIENTE",
            ))
    h = await residente(client)
    async with base.sessions() as db:
        antes = await db.scalar(select(func.count()).select_from(AuditoriaLogORM))
    r = await client.get("/api/v1/pagos/cuotas-pendientes", headers=h, params={"departamento_id": str(did)})
    assert r.status_code == 200, r.text
    data = r.json()
    contrato("pagos-pendientes.paths.yaml", "CuotasPendientes", data)
    assert [c["periodo"] for c in data["cuotas"]] == ["2026-10", "2026-12"]
    assert data["total_pendiente"] == "269.65" and data["total_pagable"] == "219.65"
    assert data["cuotas"][0]["monto_pagable"] == "119.65"
    assert data["cuotas"][1]["monto_pagable"] == "100.00"
    assert r.headers["cache-control"] == "private, no-store"
    assert "Authorization" in r.headers["vary"]
    ajeno = await client.get("/api/v1/pagos/cuotas-pendientes", headers=h, params={"departamento_id": str(uuid4())})
    assert ajeno.status_code == 403
    async with base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(AuditoriaLogORM)) == antes
        c = await db.scalar(select(CuotaMantenimiento).where(CuotaMantenimiento.periodo == "2026-10"))
        assert c.monto_pagado == Decimal("20.00")


async def test_alcance_ubicacion_catalogo_y_confirmacion_concurrente(api_usuarios):
    import asyncio

    client, base = api_usuarios
    h = await residente(client)
    catalogo = await client.get(f"{RUTA}/categorias", headers=h)
    assert "Iluminación" in catalogo.json()["items"] and len(catalogo.json()["items"]) == 8
    assert (await reportar(client, h, categoria="Inventada")).status_code == 422
    respuestas = await asyncio.gather(
        reportar(client, h), reportar(client, {**h, "Idempotency-Key": str(uuid4())}),
    )
    assert sorted(r.status_code for r in respuestas) == [201, 409]
    original = next(r.json() for r in respuestas if r.status_code == 201)
    conflicto = next(r.json() for r in respuestas if r.status_code == 409)
    assert conflicto["error_code"] == "INCIDENCIA_DUPLICADA"
    async with base.sessions() as db:
        d = await db.get(Departamento, UUID(original["departamento_id"]))
        e = await db.get(Edificio, d.edificio_id)
        assert original["ubicacion"] == f"{e.nombre_bloque} · Piso {d.piso} · Dpto {d.numero}"
    h2 = {**h, "Idempotency-Key": str(uuid4())}
    confirmado = await reportar(client, h2, confirmar_duplicado="true")
    assert confirmado.status_code == 201, confirmado.text
    repetido = await reportar(client, h2)
    assert repetido.status_code == 200 and repetido.json() == confirmado.json()
    general = await reportar(client, {**h, "Idempotency-Key": str(uuid4())}, alcance="CONDOMINIO")
    assert general.status_code == 201 and general.json()["ubicacion"] == "Todo el condominio"
    assert general.json()["alcance"] == "CONDOMINIO"
    async with base.sessions() as db:
        audit = await db.scalar(select(AuditoriaLogORM).where(
            AuditoriaLogORM.estado_posterior["incidencia_id"].astext == confirmado.json()["id"]
        ))
        assert audit.estado_posterior["duplicado_confirmado"] is True


async def test_avisos_generales_y_de_torre_no_publican_detalle(api_usuarios):
    client, base = api_usuarios
    h = await residente(client)
    local = await reportar(client, h)
    general = await reportar(client, {**h, "Idempotency-Key": str(uuid4())}, alcance="CONDOMINIO")
    vecino = await login(client, "moroso402@villabonita3.pe", "Moroso123!")
    did = vinculo_piloto("402", "PROPIETARIO_TITULAR")["departamento_id"]
    r = await client.get(f"{RUTA}/alertas", headers=vecino, params={"departamento_id": did, "limit": 1})
    assert r.status_code == 200, r.text
    aviso = r.json()["items"][0]
    contrato("incidencias.paths.yaml", "AlertaIncidencia", aviso)
    assert aviso["id"] == general.json()["id"]
    assert "descripcion" not in aviso and "departamento_id" not in aviso
    assert (await client.get(f"{RUTA}/{aviso['id']}", headers=vecino)).status_code == 404
    # Simula otra torre para la incidencia local conservando el reporte general.
    async with base.sessions() as db, db.begin():
        d = await db.get(Departamento, UUID(local.json()["departamento_id"]))
        e = await db.get(Edificio, d.edificio_id)
        otra = Edificio(condominio_id=e.condominio_id, nombre_bloque="Otra torre", total_pisos=10)
        db.add(otra)
        await db.flush()
        d.edificio_id = otra.id
    r = await client.get(f"{RUTA}/alertas", headers=vecino, params={"departamento_id": did})
    assert [i["id"] for i in r.json()["items"]] == [general.json()["id"]]
    assert r.headers["cache-control"] == "private, no-store"
    assert (await client.get(f"{RUTA}/alertas", headers=vecino, params={"departamento_id": str(uuid4())})).status_code == 403
    async with base.sessions() as db, db.begin():
        i = await db.get(Incidencia, UUID(general.json()["id"]))
        i.estado, i.motivo_rechazo = "RECHAZADO", "No procede"
    r = await client.get(f"{RUTA}/alertas", headers=vecino, params={"departamento_id": did})
    assert r.json() == {"items": [], "hay_mas": False}


async def test_migracion_conserva_reporte_historico_y_restringe_alcance(api_usuarios):
    client, base = api_usuarios
    creado = await reportar(client, await residente(client))
    assert creado.status_code == 201, creado.text
    migracion = import_module("migrations.versions.20261206_0036_alcance_incidencias")

    def aplicar(conn):
        with Operations.context(MigrationContext.configure(conn)):
            migracion.downgrade()
            anterior = conn.scalar(text("SELECT to_jsonb(i) FROM incidencias i"))
            migracion.upgrade()
            posterior = conn.scalar(text("SELECT to_jsonb(i) FROM incidencias i"))
            assert posterior.pop("alcance") == "EDIFICIO"
            assert posterior == anterior

    async with base.engine.begin() as conn:
        await conn.run_sync(aplicar)
        with pytest.raises(IntegrityError):
            async with conn.begin_nested():
                await conn.execute(text("UPDATE incidencias SET alcance='OTRA_TORRE'"))
    junta = await login(client, "admin@villabonita3.pe", "Admin123!")
    params = {"departamento_id": creado.json()["departamento_id"]}
    assert (await client.get(f"{RUTA}/alertas", headers=junta, params=params)).status_code == 403
    params["offset"] = -1
    assert (await client.get(f"{RUTA}/alertas", headers=junta, params=params)).status_code == 422
