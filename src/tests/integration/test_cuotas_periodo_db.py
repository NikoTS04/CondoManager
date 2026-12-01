"""Lectura administrativa real: importes, estado de lote y autorización contextual."""

from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest
import yaml
from httpx import ASGITransport, AsyncClient
from jsonschema import Draft202012Validator, FormatChecker
from sqlalchemy import func, select

from src.core.database import get_db_session
from src.core.models_audit import AuditoriaLogORM
from src.core.security import get_current_user
from src.main import app
from src.modules.condominios.models import Departamento
from src.modules.cuotas.consulta import consultar_periodo
from src.modules.cuotas.models import CuotaMantenimiento
from src.tests.integration.test_emision_db import emitir, preparar
from src.tests.integration.test_emision_db import factory as factory

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]


async def test_importes_reales_y_unidad_inactiva_conservados(factory):
    cid = await preparar(factory, total="418.95")
    async with factory() as db:
        antes = await consultar_periodo(db, cid, "2026-10")
        assert not antes.emitido and antes.cuotas == [] and antes.lote_id is None
    lote = await emitir(factory, cid)
    async with factory() as db, db.begin():
        unidad = await db.get(Departamento, UUID(int=1))
        unidad.activo = False
    async with factory() as db:
        registro = await consultar_periodo(db, cid, "2026-10")
        assert registro.emitido and registro.lote_id == lote.lote_id
        assert registro.fecha_emision == lote.fecha_emision
        assert registro.total_cuotas == 3
        filas = registro.model_dump(mode="json")["cuotas"]
        assert all(f["monto_total_exigible"] == "139.65" for f in filas)
        assert filas[0]["monto_pagado"] == "40.00"
        assert filas[0]["monto_pendiente"] == "99.65"
        filtro = await consultar_periodo(db, cid, "2026-10", UUID(int=1))
        assert filtro.total_cuotas == 3 and len(filtro.cuotas) == 1
        sinunidad = await consultar_periodo(db, cid, "2026-10", uuid4())
        assert sinunidad.emitido and sinunidad.cuotas == []


async def test_lectura_http_permisos_validacion_y_sin_escrituras(factory):
    cid = await preparar(factory)
    await emitir(factory, cid)
    contrato = yaml.safe_load((Path(__file__).resolve().parents[3] / "specs/03-contracts/openapi/condomanager.openapi.yaml").read_text())
    validador = Draft202012Validator(
        {"$ref": "#/components/schemas/CuotasPeriodoResponse", "components": contrato["components"]},
        format_checker=FormatChecker(),
    )

    async def session():
        async with factory() as db:
            yield db

    app.dependency_overrides[get_db_session] = session
    try:
        async with factory() as db:
            auditorias = await db.scalar(select(func.count()).select_from(AuditoriaLogORM))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            for rol in ("SUPERADMIN", "ADMIN_JUNTA", "AUDITOR", "RESIDENTE"):
                app.dependency_overrides[get_current_user] = lambda rol=rol: {
                    "rol": rol, "sub": "lectura-prueba", "condominio_id": str(cid)
                }
                params = {"periodo": "2026-10", "condominio_id": str(cid)}
                r = await client.get("/api/v1/cuotas/por-periodo", params=params)
                assert r.status_code == (403 if rol == "RESIDENTE" else 200), r.text
                if rol == "RESIDENTE":
                    continue
                validador.validate(r.json())
                assert r.headers["cache-control"] == "private, no-store"
                assert "Authorization" in r.headers["vary"]
                for periodo in ("2026-13", "0000-12", "2026-1"):
                    invalido = await client.get("/api/v1/cuotas/por-periodo", params={**params, "periodo": periodo})
                    assert invalido.status_code == 422
                ajeno = await client.get("/api/v1/cuotas/por-periodo", params={**params, "condominio_id": str(uuid4())})
                assert ajeno.status_code == (404 if rol == "SUPERADMIN" else 403)
            app.dependency_overrides.pop(get_current_user)
            assert (await client.get("/api/v1/cuotas/por-periodo", params=params)).status_code == 401
        async with factory() as db:
            assert await db.scalar(select(func.count()).select_from(AuditoriaLogORM)) == auditorias
    finally:
        app.dependency_overrides.pop(get_db_session, None)
        app.dependency_overrides.pop(get_current_user, None)


async def test_cuotas_historicas_sin_lote_no_se_presentan_como_no_emitidas(factory):
    cid = await preparar(factory, estado="BORRADOR")
    async with factory() as db, db.begin():
        db.add(CuotaMantenimiento(
            departamento_id=UUID(int=1), periodo="2026-10", monto_ordinario=Decimal("139.65"),
            monto_total_exigible=Decimal("139.65"), fecha_emision=date(2026, 10, 1),
            fecha_vencimiento=date(2026, 10, 10), estado="PENDIENTE",
        ))
    async with factory() as db:
        resultado = await consultar_periodo(db, cid, "2026-10")
        assert resultado.emitido and resultado.lote_id is None
        assert resultado.total_cuotas == 1
