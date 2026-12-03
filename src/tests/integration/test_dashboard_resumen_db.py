"""REQ-14: dashboard global, contexto y estado independiente del portal."""

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012
from sqlalchemy import func, select

from src.core.models_audit import AuditoriaLogORM
from src.modules.condominios.models import Departamento, Edificio
from src.modules.cuotas.models import CuotaMantenimiento, LoteCuotas
from src.modules.cuotas.presupuestos.models import PresupuestoMensual
from src.modules.pagos.models import ComprobantePago
from src.tests.integration.test_alta_usuarios_db import login, otro_condominio
from src.tests.integration.test_reportes_cierre_db import escenario as escenario

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]
CONTRATOS = Path("specs/03-contracts/openapi").resolve()
REGISTRO = Registry().with_resources(
    (
        p.as_uri(),
        Resource.from_contents(yaml.safe_load(p.read_text()), default_specification=DRAFT202012),
    )
    for p in CONTRATOS.glob("*.yaml")
)


async def consultar(e, periodo="2025-01", actor=None):
    return await e.client.get(
        e.url.removesuffix("/cierres") + "/resumen",
        params={"periodo": periodo},
        headers=actor or e.junta,
    )


async def test_dashboard_sin_datos_de_portal_y_contrato(escenario):
    e = escenario
    async with e.base.sessions() as db:
        antes = await db.scalar(select(func.count()).select_from(AuditoriaLogORM))
    r = await consultar(e, actor=e.auditor)
    assert r.status_code == 200, r.text
    data = r.json()
    Draft202012Validator(
        {"$ref": (CONTRATOS / "dashboard.paths.yaml").as_uri() + "#/schemas/Resumen"},
        registry=REGISTRO,
        format_checker=FormatChecker(),
    ).validate(data)
    assert data["indicadores"]["ingresos"] == "100.00"
    assert data["comprobantes_pendientes"] == 1
    assert data["presupuesto"] is None and data["cuotas_emitidas"] == 0
    assert data["ultimo_cierre"] is None and data["unidades_deudoras"] == 1
    assert r.headers["cache-control"] == "private, no-store"
    async with e.base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(AuditoriaLogORM)) == antes


async def test_contadores_globales_y_unidad_contada_una_vez(escenario):
    e = escenario
    ajeno = await otro_condominio(e.base)
    async with e.base.sessions() as db, db.begin():
        did = await db.scalar(select(CuotaMantenimiento.departamento_id))
        db.add(
            CuotaMantenimiento(
                departamento_id=did,
                periodo="2025-02",
                monto_ordinario=Decimal("10.00"),
                monto_total_exigible=Decimal("10.00"),
                fecha_emision=date(2025, 2, 1),
                fecha_vencimiento=date(2025, 2, 20),
            )
        )
        edificio = Edificio(condominio_id=ajeno, nombre_bloque="Otro", total_pisos=1)
        db.add(edificio)
        await db.flush()
        unidad = Departamento(
            edificio_id=edificio.id,
            numero="Otro",
            piso=1,
            coeficiente_participacion=Decimal("1.0000"),
        )
        db.add(unidad)
        await db.flush()
        for i in range(35):
            db.add(
                ComprobantePago(
                    departamento_id=did if i < 30 else unidad.id,
                    banco_origen="BCP",
                    numero_operacion=f"DASH-{i}",
                    fecha_operacion=date(2025, 1, 10),
                    monto=Decimal("1.00"),
                    url_voucher="test.png",
                    idempotency_hash=uuid4().hex,
                    estado="EN_REVISION" if i != 29 else "OBSERVADO",
                )
            )
    r = await consultar(e)
    assert r.status_code == 200, r.text
    assert r.json()["comprobantes_pendientes"] == 30
    assert r.json()["comprobantes_observados"] == 1
    assert r.json()["unidades_deudoras"] == 1


async def test_presupuesto_emision_y_publicacion(escenario):
    e = escenario
    async with e.base.sessions() as db, db.begin():
        presupuesto = PresupuestoMensual(
            condominio_id=e.cid,
            periodo="2025-01",
            moneda="PEN",
            monto_total=Decimal("120.00"),
            fecha_vencimiento=date(2025, 1, 20),
            estado="APROBADO",
            creado_por="test",
            aprobado_por="test",
            aprobado_en=datetime(2025, 1, 1, tzinfo=UTC),
        )
        db.add(presupuesto)
        await db.flush()
        db.add(
            LoteCuotas(
                id=uuid4(),
                condominio_id=e.cid,
                presupuesto_id=presupuesto.id,
                periodo="2025-01",
                metodo="EQUITATIVA",
                actor_id="test",
                total_cuotas_emitidas=1,
                monto_total_facturado=Decimal("120.00"),
                cuotas_cubiertas_saldo_favor=0,
                fecha_emision=datetime(2025, 1, 1, tzinfo=UTC),
                fecha_vencimiento=date(2025, 1, 20),
            )
        )
    assert (await e.cerrar("2025-01")).status_code == 200
    r = await consultar(e)
    assert r.json()["presupuesto"]["monto_total"] == "120.00"
    assert r.json()["cuotas_emitidas"] == 1
    assert r.json()["ultimo_cierre"]["estado"] == "CERRADO"
    assert r.json()["ultimo_cierre"]["publicado_en"] is None
    assert (await e.client.post(e.url + "/2025-01/publicar", headers=e.junta)).status_code == 200
    assert (await consultar(e)).json()["ultimo_cierre"]["publicado_en"] is not None
    febrero = (await consultar(e, "2025-02")).json()
    assert febrero["presupuesto"] is None and febrero["cuotas_emitidas"] == 0
    assert febrero["ultimo_cierre"]["periodo"] == "2025-01"


async def test_autorizacion_y_validacion(escenario):
    e = escenario
    residente = await login(e.client, "residente102@villabonita3.pe", "Residente123!")
    assert (await consultar(e, actor=residente)).status_code == 403
    ajeno = (
        e.url.removesuffix("/cierres").replace(str(e.cid), str(uuid4()))
        + "/resumen?periodo=2025-01"
    )
    assert (await e.client.get(ajeno, headers=e.junta)).status_code == 403
    for periodo in ("2025-00", "0000-01", "9999-01"):
        assert (await consultar(e, periodo)).status_code == 422
