"""Guardas, concurrencia y compatibilidad del pago dirigido de reservas."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from PIL import Image
from sqlalchemy import func, select

from src.modules.condominios.models import Departamento
from src.modules.cuotas.models import CuotaMantenimiento
from src.modules.pagos.models import ComprobantePago
from src.modules.pagos.models_persistencia import ArchivoVoucher
from src.modules.pagos.worker import evaluar_moras_diarias
from src.modules.reservas.models import CobroReserva
from src.shared.fechas import fecha_lima
from src.tests.integration.test_alta_usuarios_db import login
from src.tests.integration.test_catalogo_areas_db import turno
from src.tests.pagos_db import did

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]
RUTA = "/api/v1/pagos/pasarela-simulada"


@pytest_asyncio.fixture
async def caso(api_pagos):
    client, base = api_pagos
    residente = await login(client, "residente102@villabonita3.pe", "Residente123!")
    junta = await login(client, "admin@villabonita3.pe", "Admin123!")
    reservas = []
    for area in ("11111111-1111-1111-1111-111111111101", "11111111-1111-1111-1111-111111111102"):
        r = await client.post("/api/v1/reservas", headers=residente, json=turno(base, area))
        assert r.status_code == 201, r.text
        reservas.append(r.json()["id"])
    return (
        client,
        base,
        residente,
        junta,
        {
            "departamento_id": str(did("102")),
            "banco": "YAPE",
            "numero_operacion": f"SIM-{uuid4()}",
            "fecha_operacion": fecha_lima().isoformat(),
            "monto": "50.00",
            "reserva_ids": reservas,
        },
    )


async def test_privacidad_monto_destinos_y_reintento_inmutable(caso):
    client, base, residente, junta, body = caso
    ajeno = await login(client, "inquilino504@villabonita3.pe", "Inquilino123!")
    auditor = await login(client, "auditor@villabonita3.pe", "Auditor123!")
    for headers in (ajeno, auditor):
        assert (await client.post(RUTA, headers=headers, json=body)).status_code == 403
    assert (
        await client.get(
            "/api/v1/pagos/reservas-pendientes",
            headers=ajeno,
            params={"departamento_id": body["departamento_id"]},
        )
    ).status_code == 403
    for cambios in (
        {"monto": "49.99"},
        {"reserva_ids": [str(uuid4())]},
        {"cargos_incidencia_ids": [str(uuid4())]},
        {"reserva_ids": [body["reserva_ids"][0]] * 2},
    ):
        r = await client.post(RUTA, headers=residente, json={**body, **cambios})
        assert r.status_code in {409, 422}, r.text
    async with base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(ArchivoVoucher)) == 0
    a = await client.post(RUTA, headers=residente, json=body)
    assert a.status_code == 202, a.text
    r = await client.post(RUTA, headers=residente, json={**body, "monto": "51.00"})
    assert r.status_code == 409 and r.json()["error_code"] == "VOUCHER_DESTINOS_DISTINTOS"
    rid = a.json()["comprobante_id"]
    assert (await client.get(f"/api/v1/pagos/{rid}/voucher", headers=ajeno)).status_code == 403
    assert (
        await client.post(
            f"/api/v1/pagos/{rid}/conciliar", headers=residente, json={"decision": "APROBADO"}
        )
    ).status_code == 403


def _campos_manual(body, numero="00000123"):
    imagen = BytesIO()
    Image.new("RGB", (2, 2), "white").save(imagen, format="PNG")
    campos = [(k, (None, v)) for k, v in body.items() if k != "reserva_ids"]
    campos = [(k, (None, numero)) if k == "numero_operacion" else (k, v) for k, v in campos]
    campos += [("reserva_ids", (None, rid)) for rid in body["reserva_ids"]]
    campos += [("archivo_voucher", ("voucher.png", imagen.getvalue(), "image/png"))]
    return campos


async def test_cancelacion_antes_de_aprobar_revierte_cobro_completo(caso):
    client, base, residente, junta, body = caso
    r = await client.post("/api/v1/pagos/reportar", headers=residente, files=_campos_manual(body))
    assert r.status_code == 202, r.text
    rid = r.json()["comprobante_id"]
    cancelada = await client.post(
        f"/api/v1/reservas/{body['reserva_ids'][0]}/cancelar",
        headers=residente,
        json={"motivo": "Cambio"},
    )
    assert cancelada.status_code == 200, cancelada.text
    assert cancelada.json()["ajuste_economico"]["estado"] == "NO_APLICA"
    r = await client.post(
        f"/api/v1/pagos/{rid}/conciliar", headers=junta, json={"decision": "APROBADO"}
    )
    assert r.status_code == 409, r.text
    async with base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(CobroReserva)) == 0
        assert (await db.get(ComprobantePago, UUID(rid))).estado == "EN_REVISION"


async def test_dos_aprobaciones_concurrentes_no_cobran_reservas_dos_veces(caso):
    client, base, residente, junta, body = caso
    reportes = await asyncio.gather(*[
        client.post(
            RUTA, headers=residente, json={**body, "numero_operacion": f"SIM-{uuid4()}"}
        )
        for _ in range(2)
    ])
    assert sorted(r.status_code for r in reportes) == [202,409], [r.text for r in reportes]
    rid = next(r.json()["comprobante_id"] for r in reportes if r.status_code == 202)
    resultados = await asyncio.gather(
        *[
            client.post(
                f"/api/v1/pagos/{rid}/conciliar", headers=junta, json={"decision": "APROBADO"}
            )
            for _ in range(2)
        ]
    )
    assert sorted(r.status_code for r in resultados) == [200, 200], [r.text for r in resultados]
    async with base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(CobroReserva)) == 2


@pytest.mark.parametrize("decision", ["OBSERVADO", "RECHAZADO"])
async def test_observar_o_rechazar_no_paga_reservas(caso, decision):
    client, base, residente, junta, body = caso
    r = await client.post("/api/v1/pagos/reportar", headers=residente, files=_campos_manual(body))
    rid = r.json()["comprobante_id"]
    r = await client.post(
        f"/api/v1/pagos/{rid}/conciliar",
        headers=junta,
        json={"decision": decision, "motivo_rechazo": "Revisión del reporte"},
    )
    assert r.status_code == 200, r.text
    async with base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(CobroReserva)) == 0


async def test_reporte_manual_conserva_upload_y_admite_reservas(caso):
    client, base, residente, junta, body = caso
    imagen = BytesIO()
    Image.new("RGB", (2, 2), "white").save(imagen, format="PNG")
    campos = [(k, (None, v)) for k, v in body.items() if k != "reserva_ids"]
    campos = [(k, (None, "00000123")) if k == "numero_operacion" else (k, v) for k, v in campos]
    campos += [("reserva_ids", (None, rid)) for rid in body["reserva_ids"]]
    campos += [("archivo_voucher", ("voucher.png", imagen.getvalue(), "image/png"))]
    r = await client.post("/api/v1/pagos/reportar", headers=residente, files=campos)
    assert r.status_code == 202, r.text
    rid = r.json()["comprobante_id"]
    r = await client.post(
        f"/api/v1/pagos/{rid}/conciliar", headers=junta, json={"decision": "APROBADO"}
    )
    assert r.status_code == 200, r.text
    async with base.sessions() as db:
        assert (await db.get(ComprobantePago, UUID(rid))).origen == "REPORTE_MANUAL"
        assert await db.scalar(select(func.count()).select_from(CobroReserva)) == 2


async def test_reservas_no_pausan_mora_ni_generan_credito_de_cuotas(caso):
    client, base, residente, junta, body = caso
    reportada = await client.post(RUTA, headers=residente, json=body)
    assert reportada.status_code == 202, reportada.text
    hoy = fecha_lima()
    cuota_id = uuid4()
    async with base.sessions() as db, db.begin():
        db.add(
            CuotaMantenimiento(
                id=cuota_id,
                departamento_id=did("102"),
                periodo=hoy.strftime("%Y-%m"),
                monto_ordinario=Decimal("100.00"),
                monto_total_exigible=Decimal("100.00"),
                monto_pagado=Decimal("0.00"),
                fecha_emision=hoy - timedelta(days=5),
                fecha_vencimiento=hoy - timedelta(days=3),
                estado="PENDIENTE",
                dias_gracia_aplicados=0,
                politica_mora_aplicada={
                    "modalidad": "MONTO_DIARIO",
                    "monto_diario": "1.00",
                    "dias_gracia": 0,
                    "zona_horaria": "America/Lima",
                    "version": 1,
                },
            )
        )
    await evaluar_moras_diarias(base.sessions, hoy, datetime.now(UTC))
    async with base.sessions() as db:
        assert (await db.get(CuotaMantenimiento, cuota_id)).monto_mora == Decimal("3.00")
    rid = reportada.json()["comprobante_id"]
    aprobada = await client.post(
        f"/api/v1/pagos/{rid}/conciliar", headers=junta, json={"decision": "APROBADO"}
    )
    assert aprobada.status_code == 200, aprobada.text
    await evaluar_moras_diarias(base.sessions, hoy + timedelta(days=1), datetime.now(UTC))
    async with base.sessions() as db:
        cuota = await db.get(CuotaMantenimiento, cuota_id)
        assert cuota.monto_mora == Decimal("4.00") and cuota.monto_pagado == 0
        assert (await db.get(Departamento, did("102"))).saldo_a_favor == 0
    estado = await client.get(
        f"/api/v1/cuotas/departamentos/{did('102')}/estado-cuenta", headers=residente
    )
    assert estado.status_code == 200, estado.text
    assert estado.json()["deuda_actual"] == "104.00"
    solvencia = await client.get(f"/api/v1/pagos/solvencia/{did('102')}", headers=residente)
    assert solvencia.json()["habilitado_reservas"] is False
