"""Reserva declarada: dinero exacto, transacciones, cierre y aislamiento."""

import asyncio
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from jsonschema import Draft202012Validator
from pypdf import PdfReader
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from src.core.models_audit import AuditoriaLogORM
from src.modules.reportes.models import MovimientoReserva
from src.shared.fechas import fecha_lima
from src.tests.integration.test_alta_usuarios_db import login
from src.tests.integration.test_reportes_cierre_db import escenario as escenario

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]
CONTRATO = yaml.safe_load(Path("specs/03-contracts/openapi/reserva.paths.yaml").read_text())


def ruta(e):
    return e.url.removesuffix("/cierres") + "/fondo-reserva"


def entrada(tipo="APERTURA", monto="100.00", fecha="2025-01-01", **otros):
    return {
        "tipo": tipo,
        "monto": monto,
        "fecha": fecha,
        "descripcion": "Demostración",
        "clave": str(uuid4()),
        **otros,
    }


async def registrar(e, **kw):
    return await e.client.post(ruta(e), headers=e.junta, json=entrada(**kw))


async def test_saldo_idempotencia_caja_y_cierre_congelado(escenario):
    e = escenario
    sin = (await e.client.get(ruta(e), headers=e.junta)).json()
    assert sin["saldo"] is None and not sin["configurado"]
    datos = entrada()
    primero = await e.client.post(ruta(e), headers=e.junta, json=datos)
    assert primero.status_code == 200, primero.text
    Draft202012Validator({"$ref": "#/schemas/Movimiento", **CONTRATO}).validate(primero.json())
    assert (await e.client.post(ruta(e), headers=e.junta, json=datos)).json() == primero.json()
    assert (
        await e.client.post(ruta(e), headers=e.junta, json={**datos, "monto": "999.00"})
    ).status_code == 409
    assert (await registrar(e, tipo="APORTE", monto="20.10", fecha="2025-01-15")).status_code == 200
    assert (await registrar(e, tipo="USO", monto="50.00", fecha="2025-01-20")).status_code == 200
    fondo = (await e.client.get(ruta(e) + "?limit=1", headers=e.auditor)).json()
    assert fondo["saldo"] == "70.10"
    assert len(fondo["items"]) == 1 and fondo["hay_mas"]
    cierre = await e.cerrar("2025-01")
    assert cierre.status_code == 200, cierre.text
    assert cierre.json()["contenido"]["resumen"]["fondo_reserva"] == "70.10"
    assert cierre.json()["saldo_caja"] == "0.00"
    assert cierre.json()["total_ingresos"] == "100.00"
    assert (
        await registrar(e, tipo="USO", monto="5.00", fecha=fecha_lima().isoformat())
    ).status_code == 200
    kpi = await e.client.get(
        e.url.removesuffix("/cierres") + "/indicadores?periodo=2025-01", headers=e.junta
    )
    assert kpi.json()["fondo_reserva"] == "65.10"
    assert (await e.client.get(e.url + "/2025-01", headers=e.junta)).json() == cierre.json()
    pdf = await e.client.get(e.url + "/2025-01/balance.pdf", headers=e.junta)
    texto = "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
    assert "70.10" in texto and "Reserva manual" in texto
    async with e.base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(MovimientoReserva)) == 4
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditoriaLogORM)
                .where(AuditoriaLogORM.accion_ejecutada.like("FONDO_RESERVA_%"))
            )
            == 4
        )


async def test_reverso_fechas_y_saldo_historico(escenario):
    e = escenario
    await registrar(e)
    aporte = (await registrar(e, tipo="APORTE", monto="50.00", fecha="2025-02-01")).json()
    assert (await registrar(e, tipo="USO", monto="120.00", fecha="2025-02-02")).status_code == 200
    url = ruta(e) + "/" + aporte["id"] + "/reversos"
    reverso = {"fecha": "2025-02-03", "descripcion": "Corrección", "clave": str(uuid4())}
    assert (await e.client.post(url, headers=e.junta, json=reverso)).status_code == 409
    # El saldo final es 30, pero gastar 110 antes del aporte causaría -10 en enero.
    assert (await registrar(e, tipo="USO", monto="110.00", fecha="2025-01-02")).status_code == 409
    assert (
        await registrar(e, tipo="APORTE", monto="100.00", fecha="2025-02-03")
    ).status_code == 200
    r = await e.client.post(url, headers=e.junta, json=reverso)
    assert r.status_code == 200, r.text
    assert r.json()["importe"] == "-50.00"
    assert (await e.client.post(url, headers=e.junta, json=reverso)).json() == r.json()
    assert (
        await e.client.post(url, headers=e.junta, json={**reverso, "clave": str(uuid4())})
    ).status_code == 409
    assert (await registrar(e)).status_code == 409
    assert (await registrar(e, tipo="APORTE", fecha="2024-12-31")).status_code == 422
    assert (await registrar(e, tipo="APORTE", fecha="9999-01-01")).status_code == 422
    for monto in ("-1.00", "NaN", "1.001", 1.25):
        assert (await registrar(e, tipo="APORTE", monto=monto)).status_code == 422


async def test_permisos_inmutabilidad_y_concurrencia(escenario):
    e = escenario
    propietario = await login(e.client, "residente102@villabonita3.pe", "Residente123!")
    assert (await e.client.get(ruta(e), headers=propietario)).status_code == 403
    assert (await e.client.post(ruta(e), headers=e.auditor, json=entrada())).status_code == 403
    ajeno = ruta(e).replace(str(e.cid), str(uuid4()))
    assert (await e.client.get(ajeno, headers=e.junta)).status_code == 403
    assert (await registrar(e, tipo="APORTE")).status_code == 409
    await registrar(e)
    respuestas = await asyncio.gather(
        registrar(e, tipo="USO", monto="60.00"), registrar(e, tipo="USO", monto="60.00")
    )
    assert sorted(r.status_code for r in respuestas) == [200, 409], [r.text for r in respuestas]
    for sentencia in (
        "UPDATE movimientos_reserva SET importe = 0",
        "DELETE FROM movimientos_reserva",
    ):
        async with e.base.sessions() as db:
            with pytest.raises(DBAPIError):
                await db.execute(text(sentencia))
            await db.rollback()


async def test_fallo_auditoria_revierte_y_apertura_cero(escenario, monkeypatch):
    from src.modules.reportes import service

    e = escenario

    async def fallar(*args):
        raise RuntimeError("Auditoría caída")

    original = service._auditar
    monkeypatch.setattr(service, "_auditar", fallar)
    assert (await registrar(e)).status_code == 500
    async with e.base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(MovimientoReserva)) == 0
    monkeypatch.setattr(service, "_auditar", original)
    assert (await registrar(e, monto="0.00")).status_code == 200
    assert (await e.client.get(ruta(e), headers=e.junta)).json()["saldo"] == "0.00"
    assert (await registrar(e, tipo="APORTE", monto="0.00")).status_code == 422


async def test_apertura_posterior_y_balance_publico_agregado(escenario):
    e = escenario
    anterior = await e.cerrar("2024-12")
    assert anterior.status_code == 200, anterior.text
    assert anterior.json()["contenido"]["resumen"]["fondo_reserva"] is None
    await registrar(e)
    cierre = await e.cerrar("2025-01")
    assert cierre.status_code == 200
    assert (await e.client.get(e.url + "/2024-12", headers=e.junta)).json() == anterior.json()
    assert (await e.client.post(e.url + "/2025-01/publicar", headers=e.junta)).status_code == 200
    propietario = await login(e.client, "residente102@villabonita3.pe", "Residente123!")
    pdf = await e.client.get(e.url.removesuffix("/cierres") + "/publicados/2025-01/balance.pdf",
                             headers=propietario)
    assert pdf.status_code == 200
    texto = "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
    assert "Reserva manual demostrativa" in texto and "100.00" in texto
    assert "Demostración" not in texto
    assert "Torre piloto - 102" not in texto
