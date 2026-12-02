"""Recorridos de CON-52 por la API real y PostgreSQL."""

import asyncio
from io import BytesIO
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from PIL import Image
from sqlalchemy import select

from src.core.config import settings
from src.core.models_audit import AuditoriaLogORM
from src.core.security import hash_password
from src.modules.cuotas.presupuestos.models import ConceptoPresupuestal
from src.modules.proveedores.models import Proveedor
from src.modules.usuarios.models import Usuario, UsuarioRol
from src.shared.fechas import fecha_lima
from src.tests.integration.test_alta_usuarios_db import login, otro_condominio

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]


@pytest_asyncio.fixture
async def escenario(api_usuarios, tmp_path, monkeypatch):
    client, base = api_usuarios
    monkeypatch.setattr(settings, "VOUCHERS_DIR", str(tmp_path))
    cid = UUID(str(base.cid))
    async with base.sessions() as db, db.begin():
        segundo = Usuario(
            email="revision-caja@ejemplo.test",
            nombre="María",
            apellido="Ramos",
            documento_identidad="77889911",
            esta_activo=True,
            password_hash=hash_password("RevisionDemo123!"),
        )
        db.add(segundo)
        await db.flush()
        db.add(
            UsuarioRol(usuario_id=segundo.id, condominio_id=cid, rol="ADMIN_JUNTA", es_activo=True)
        )
        concepto = ConceptoPresupuestal(
            condominio_id=cid,
            codigo="LIMP-52",
            categoria="LIMPIEZA_Y_JARDINERIA",
            descripcion="Limpieza",
        )
        proveedor = Proveedor(
            condominio_id=cid,
            ruc="20000000001",
            razon_social="Limpieza Ejemplo SAC",
            rubro="LIMPIEZA",
            contacto_nombre="Contacto demo",
            contacto_telefono="900000000",
            contacto_email="proveedor@ejemplo.test",
            creado_por=segundo.id,
        )
        db.add_all([concepto, proveedor])
        await db.flush()
    junta = await login(client, "admin@villabonita3.pe", "Admin123!")
    segundo_junta = await login(client, "revision-caja@ejemplo.test", "RevisionDemo123!")
    global_admin = await login(client)
    auditor = await login(client, "auditor@villabonita3.pe", "Auditor123!")
    return (
        client,
        base,
        f"/api/v1/condominios/{cid}",
        junta,
        segundo_junta,
        global_admin,
        auditor,
        concepto.id,
        proveedor.id,
    )


async def documento(client, ruta, actor, tipo=None):
    buffer = BytesIO()
    Image.new("RGB", (64, 64), "white").save(buffer, format="PNG")
    res = await client.post(
        ruta,
        headers=actor,
        data={"tipo": tipo} if tipo else {},
        files={"archivo": ("sustento.png", buffer.getvalue(), "image/png")},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def borrador(client, base_url, junta, concepto, proveedor, monto="260.00", pactado=None):
    res = await client.post(
        base_url + "/egresos",
        headers=junta,
        json={
            "concepto_id": str(concepto),
            "proveedor_id": str(proveedor),
            "descripcion": "Servicio contratado",
            "justificacion": "Factura mensual",
            "moneda": "PEN",
            "fecha_gasto": fecha_lima().isoformat(),
            "monto_solicitado": monto,
            "monto_pactado": pactado,
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["proveedor"]["razon_social"] == "Limpieza Ejemplo SAC"
    return base_url + "/egresos/" + res.json()["id"]


async def configurar(client, base_url, actor, parciales=False):
    direccion = base_url + "/egresos/configuracion-aprobacion"
    previa = await client.get(direccion, headers=actor)
    assert previa.status_code == 200, previa.text
    res = await client.put(
        direccion,
        headers=actor,
        json={
            "umbral": "500.00",
            "pagos_parciales_habilitados": parciales,
            "version_esperada": previa.json()["version"],
        },
    )
    assert res.status_code == 200, res.text


async def abrir(client, base_url, actor):
    evidencia = await documento(client, base_url + "/caja/documentos", actor)
    datos = {
        "cuenta_referencia": "Cuenta operativa",
        "moneda": "PEN",
        "saldo": "800.00",
        "fecha_corte": fecha_lima().isoformat(),
        "referencia": "Corte de la cuenta",
        "documento_id": evidencia,
    }
    cabecera = {**actor, "Idempotency-Key": str(uuid4())}
    res = await client.post(base_url + "/caja/aperturas", headers=cabecera, json=datos)
    assert res.status_code == 201, res.text
    copia = await client.post(base_url + "/caja/aperturas", headers=cabecera, json=datos)
    assert copia.json() == res.json()
    return res.json()["cuenta_id"]


async def presentar(client, direccion, actor, version=1):
    return await client.post(
        direccion + "/presentar", headers=actor, json={"version_esperada": version}
    )


async def decidir(client, direccion, actor, decision="APROBAR", motivo=None):
    return await client.post(
        direccion + "/aprobaciones",
        headers=actor,
        json={
            "version_esperada": 1,
            "decision": decision,
            "motivo": motivo,
        },
    )


async def saldos(client, base_url, actor):
    res = await client.get(base_url + "/caja", headers=actor)
    assert res.status_code == 200, res.text
    return res.json()


async def test_aprobacion_y_pago_actualizan_caja_una_sola_vez(escenario):
    client, base, url, junta, segundo, _, auditor, concepto, proveedor = escenario
    await configurar(client, url, junta)
    cuenta = await abrir(client, url, junta)
    egreso = await borrador(client, url, junta, concepto, proveedor)
    assert (await presentar(client, egreso, junta)).json()["error_code"] == "EGRESO_SIN_SUSTENTO"
    await documento(client, egreso + "/documentos", junta, "SUSTENTO")
    assert (await presentar(client, egreso, junta)).json()["estado"] == "PENDIENTE_APROBACION"
    assert (await decidir(client, egreso, junta)).status_code == 403
    assert (await decidir(client, egreso, segundo)).json()["estado"] == "APROBADO"
    assert (await saldos(client, url, auditor))["cuentas"][0]["saldo"] == "800.00"

    evidencia = await documento(client, egreso + "/documentos", junta, "EVIDENCIA_PAGO")
    datos = {
        "cuenta_id": cuenta,
        "monto": "260.00",
        "fecha_pago": fecha_lima().isoformat(),
        "referencia": "Transferencia 260",
        "documento_id": evidencia,
    }
    cabecera = {**junta, "Idempotency-Key": str(uuid4())}
    parcial = await client.post(
        egreso + "/pagos", headers=cabecera, json={**datos, "monto": "100.00"}
    )
    assert parcial.json()["error_code"] == "PAGO_PARCIAL_DESHABILITADO"
    fallido = await client.post(
        egreso + "/pagos/intentos-fallidos",
        headers=cabecera,
        json={**datos, "documento_id": None, "motivo": "Banco no disponible"},
    )
    assert fallido.status_code == 201, fallido.text
    assert fallido.json()["estado"] == "FALLIDO"
    assert (await saldos(client, url, auditor))["cuentas"][0]["saldo"] == "800.00"
    primero, duplicado = await asyncio.gather(
        client.post(egreso + "/pagos", headers=cabecera, json=datos),
        client.post(egreso + "/pagos", headers=cabecera, json=datos),
    )
    assert primero.status_code == 201, primero.text
    assert duplicado.json() == primero.json()
    conflicto = await client.post(
        egreso + "/pagos", headers=cabecera, json={**datos, "monto": "261.00"}
    )
    assert conflicto.json()["error_code"] == "IDEMPOTENCIA_CONFLICTO"
    caja = await saldos(client, url, auditor)
    assert caja["cuentas"][0]["saldo"] == "540.00"
    assert [m["tipo"] for m in caja["movimientos"]] == ["PAGO_EGRESO", "APERTURA"]
    async with base.sessions() as db:
        audit = await db.scalar(
            select(AuditoriaLogORM).where(
                AuditoriaLogORM.accion_ejecutada == "PAGO_EGRESO_CONFIRMADO"
            )
        )
        assert audit.estado_anterior["saldo_caja"] == "800.00"
        assert audit.estado_posterior["saldo_caja"] == "540.00"
        assert audit.estado_posterior["documento_id"] == evidencia

    pago = primero.json()["id"]
    reverso = await client.post(
        egreso + f"/pagos/{pago}/reversos",
        headers={**junta, "Idempotency-Key": str(uuid4())},
        json={"motivo": "La transferencia se devolvió"},
    )
    assert reverso.status_code == 201, reverso.text
    caja = await saldos(client, url, auditor)
    assert caja["cuentas"][0]["saldo"] == "800.00"
    assert caja["movimientos"][0]["tipo"] == "REVERSO_PAGO"


async def test_aumento_requiere_dos_aprobaciones_y_rechazo_no_resta(escenario):
    client, _, url, junta, segundo, global_admin, auditor, concepto, proveedor = escenario
    await configurar(client, url, global_admin)
    await abrir(client, url, junta)
    egreso = await borrador(
        client, url, junta, concepto, proveedor, monto="450.00", pactado="400.00"
    )
    await documento(client, egreso + "/documentos", junta, "SUSTENTO")
    assert (await presentar(client, egreso, junta)).status_code == 200
    assert (await decidir(client, egreso, segundo)).json()["estado"] == "PENDIENTE_APROBACION"
    assert (await decidir(client, egreso, segundo)).json()["error_code"] == "APROBACION_DUPLICADA"
    assert (await decidir(client, egreso, global_admin)).json()["estado"] == "APROBADO"
    reabierto = await client.post(
        egreso + "/reabrir",
        headers=junta,
        json={
            "version_esperada": 1,
            "motivo": "Nueva cotización",
        },
    )
    assert reabierto.status_code == 200 and reabierto.json()["version"] == 2
    assert all(not a["vigente"] for a in reabierto.json()["aprobaciones"])
    assert (await presentar(client, egreso, junta, 2)).status_code == 200
    rechazo = await client.post(
        egreso + "/aprobaciones",
        headers=segundo,
        json={
            "version_esperada": 2,
            "decision": "RECHAZAR",
            "motivo": "Sustento insuficiente",
        },
    )
    assert rechazo.json()["estado"] == "RECHAZADO"
    assert (await saldos(client, url, auditor))["cuentas"][0]["saldo"] == "800.00"


async def test_auditor_y_junta_ajena_no_modifican_caja(escenario):
    client, base, url, junta, _, _, auditor, _, _ = escenario
    otro = await otro_condominio(base)
    for direccion, actor in ((url, auditor), (f"/api/v1/condominios/{otro}", junta)):
        conf = await client.put(
            direccion + "/egresos/configuracion-aprobacion",
            headers=actor,
            json={
                "umbral": "500.00",
                "version_esperada": 0,
            },
        )
        assert conf.status_code == 403
        apertura = await client.post(
            direccion + "/caja/aperturas",
            headers={**actor, "Idempotency-Key": str(uuid4())},
            json={
                "cuenta_referencia": "Cuenta",
                "moneda": "PEN",
                "saldo": "800.00",
                "fecha_corte": fecha_lima().isoformat(),
                "referencia": "Corte",
                "documento_id": str(uuid4()),
            },
        )
        assert apertura.status_code == 403
