"""REP-01/02/05 con PostgreSQL, identidad real y privacidad del PDF."""

import asyncio
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from jsonschema import Draft202012Validator, FormatChecker
from pypdf import PdfReader
from sqlalchemy import delete, func, select

from src.core.models_audit import AuditoriaLogORM
from src.modules.cuotas.models import CuotaMantenimiento
from src.modules.reportes.models import PublicacionBalance
from src.tests.integration.test_alta_usuarios_db import login
from src.tests.integration.test_reportes_cierre_db import escenario as escenario

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]
CONTRATO = yaml.safe_load(
    (Path("specs/03-contracts/openapi/consultas-reportes.schemas.yaml")).read_text()
)


def validar(nombre, datos):
    Draft202012Validator(
        {"$ref": f"#/schemas/{nombre}", **CONTRATO}, format_checker=FormatChecker()
    ).validate(datos)


async def test_consulta_deuda_filtros_totales_y_permisos(escenario):
    client, url = escenario.client, escenario.url.removesuffix("/cierres")
    r = await client.get(url + "/morosidad?limit=1", headers=escenario.junta)
    assert r.status_code == 200, r.text
    validar("Morosidad", r.json())
    assert r.json()["totales"]["pendiente"] == "120.00"
    assert r.json()["total_filas"] == 1
    assert r.json()["items"][0]["estado"] == "EN_MORA"
    assert r.headers["cache-control"] == "private, no-store"
    for filtro in ("periodo=2025-02", "estado=AL_DIA"):
        r = await client.get(url + "/morosidad?" + filtro, headers=escenario.auditor)
        assert r.status_code == 200, r.text
        assert r.json()["total_filas"] == 0
        assert r.json()["totales"]["pendiente"] == "0.00"
    propietario = await login(client, "residente102@villabonita3.pe", "Residente123!")
    assert (await client.get(url + "/morosidad", headers=propietario)).status_code == 403
    assert (
        await client.get(url + "/morosidad?estado=OTRO", headers=escenario.junta)
    ).status_code == 422


async def test_kpis_usan_aprobados_y_ledger(escenario):
    client, url = escenario.client, escenario.url.removesuffix("/cierres")
    r = await client.get(url + "/indicadores?periodo=2025-01", headers=escenario.auditor)
    assert r.status_code == 200, r.text
    kpi = r.json()
    validar("Indicadores", kpi)
    assert kpi["ingresos"] == "100.00"
    assert kpi["egresos"] == "0.00"
    assert kpi["flujo_neto"] == "100.00"
    assert kpi["morosidad_porcentaje"] == "100.00"
    assert kpi["fondo_reserva"] is None
    r = await client.get(url + "/indicadores?periodo=2025-02", headers=escenario.junta)
    assert r.json()["ingresos"] == "0.00"
    assert (
        await client.get(url + "/indicadores?periodo=9999-01", headers=escenario.junta)
    ).status_code == 422


async def test_publicacion_idempotente_y_privacidad(escenario):
    client, url = escenario.client, escenario.url.removesuffix("/cierres")
    propietario = await login(client, "residente102@villabonita3.pe", "Residente123!")
    inquilino = await login(client, "inquilino504@villabonita3.pe", "Inquilino123!")
    pdf_url = url + "/publicados/2025-01/balance.pdf"
    assert (await client.get(pdf_url, headers=propietario)).status_code == 404
    cierre = await escenario.cerrar("2025-01")
    assert cierre.status_code == 200, cierre.text
    publicar = escenario.url + "/2025-01/publicar"
    assert (await client.post(publicar, headers=escenario.auditor)).status_code == 403
    for _ in range(2):
        r = await client.post(publicar, headers=escenario.junta)
        assert r.status_code == 200, r.text
        validar("Publicacion", r.json())
    async with escenario.base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(PublicacionBalance)) == 1
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditoriaLogORM)
                .where(AuditoriaLogORM.accion_ejecutada == "BALANCE_PUBLICADO")
            )
            == 1
        )
    lista = await client.get(url + "/publicados", headers=propietario)
    validar("ListaPublicados", lista.json())
    assert lista.json()["items"][0]["periodo"] == "2025-01"
    assert (await client.get(pdf_url, headers=inquilino)).status_code == 403
    assert (
        await client.get(escenario.url + "/2025-01/balance.pdf", headers=propietario)
    ).status_code == 403
    respuesta = await client.get(pdf_url, headers=propietario)
    assert respuesta.status_code == 200, respuesta.text
    texto = "\n".join(p.extract_text() for p in PdfReader(BytesIO(respuesta.content)).pages)
    assert "100.00" in texto
    assert "Torre piloto" not in texto
    assert "Torre piloto - 102" not in texto
    assert "REP-0001" not in texto
    assert (
        await client.get(escenario.url + "/2025-01", headers=escenario.junta)
    ).json() == cierre.json()
    await escenario.cerrar("2025-02")
    assert (
        await client.post(escenario.url + "/2025-02/publicar", headers=escenario.junta)
    ).status_code == 409


async def test_paginacion_no_trunca_totales_y_aisla_condominio(escenario):
    async with escenario.base.sessions() as db, db.begin():
        did = await db.scalar(select(CuotaMantenimiento.departamento_id))
        db.add(
            CuotaMantenimiento(
                departamento_id=did,
                periodo="2025-02",
                monto_ordinario=Decimal("40.10"),
                monto_total_exigible=Decimal("40.10"),
                fecha_emision=date(2025, 2, 1),
                fecha_vencimiento=date(2025, 2, 20),
            )
        )
    url = escenario.url.removesuffix("/cierres")
    r = await escenario.client.get(url + "/morosidad?limit=1", headers=escenario.junta)
    assert r.json()["totales"]["pendiente"] == "160.10"
    assert r.json()["total_filas"] == 2
    assert r.json()["hay_mas"]
    segunda = await escenario.client.get(
        url + "/morosidad?limit=1&offset=1", headers=escenario.junta
    )
    assert segunda.json()["totales"] == r.json()["totales"]
    assert not segunda.json()["hay_mas"]
    ajeno = url.replace(str(escenario.cid), str(uuid4()))
    for ruta in ("/morosidad", "/indicadores?periodo=2025-01", "/publicados"):
        assert (
            await escenario.client.get(ajeno + ruta, headers=escenario.junta)
        ).status_code == 403


async def test_sin_base_no_inventa_porcentaje(escenario):
    async with escenario.base.sessions() as db, db.begin():
        await db.execute(delete(CuotaMantenimiento))
    r = await escenario.client.get(
        escenario.url.removesuffix("/cierres") + "/indicadores?periodo=2025-01",
        headers=escenario.junta,
    )
    assert r.status_code == 200, r.text
    assert r.json()["morosidad_porcentaje"] is None


async def test_publicaciones_simultaneas_no_duplican(escenario):
    assert (await escenario.cerrar("2025-01")).status_code == 200
    ruta = escenario.url + "/2025-01/publicar"
    respuestas = await asyncio.gather(
        *[escenario.client.post(ruta, headers=escenario.junta) for _ in range(2)]
    )
    assert all(r.status_code == 200 for r in respuestas), [r.text for r in respuestas]
    assert respuestas[0].json() == respuestas[1].json()


async def test_fallo_auditoria_revierte_publicacion(escenario, monkeypatch):
    from src.modules.reportes import publicaciones

    await escenario.cerrar("2025-01")

    async def fallar(*args):
        raise RuntimeError("auditoría no disponible")

    monkeypatch.setattr(publicaciones, "_auditar", fallar)
    respuesta = await escenario.client.post(
        escenario.url + "/2025-01/publicar", headers=escenario.junta
    )
    assert respuesta.status_code == 500
    async with escenario.base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(PublicacionBalance)) == 0
