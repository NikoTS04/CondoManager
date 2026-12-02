"""Matriz real de ambos métodos × seis canales × tres grupos y guardas de concurrencia."""

import asyncio
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import pytest
import pytest_asyncio
from PIL import Image
from sqlalchemy import func, select

from src.modules.cuotas.models import CuotaMantenimiento
from src.modules.pagos.canales import DEFAULTS
from src.modules.pagos.coberturas_models import BloqueoPago
from src.modules.pagos.models import ComprobantePago
from src.modules.pagos.models_persistencia import ArchivoVoucher
from src.shared.fechas import fecha_lima
from src.tests.integration.test_alta_usuarios_db import login
from src.tests.integration.test_catalogo_areas_db import turno
from src.tests.integration.test_repartos_incidencias_db import costo, publicar
from src.tests.pagos_db import did

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]


def imagen():
    salida = BytesIO()
    Image.new("RGB", (3,3), "white").save(salida, format="PNG")
    return salida.getvalue()


@pytest_asyncio.fixture
async def caso_checkout(api_pagos):
    client, base = api_pagos
    residente = await login(client, "residente102@villabonita3.pe", "Residente123!")
    junta = await login(client, "admin@villabonita3.pe", "Admin123!")
    reservas = []
    for area in ("11111111-1111-1111-1111-111111111101", "11111111-1111-1111-1111-111111111102"):
        r = await client.post("/api/v1/reservas", headers=residente, json=turno(base, area))
        assert r.status_code == 201, r.text
        reservas.append(r.json()["id"])
    iid, aid = await costo(client, base, junta, monto="25.00")
    await publicar(client, junta, iid, aid)
    cargos = (await client.get("/api/v1/pagos/cargos-incidencias", headers=residente,
        params={"departamento_id": str(did("102"))})).json()
    async with base.sessions() as db, db.begin():
        db.add(CuotaMantenimiento(
            id=uuid4(), departamento_id=did("102"), periodo=fecha_lima().strftime("%Y-%m"),
            monto_ordinario=Decimal("150.00"), monto_total_exigible=Decimal("150.00"),
            monto_pagado=Decimal("0.00"), fecha_emision=fecha_lima(),
            fecha_vencimiento=fecha_lima()+timedelta(days=10), estado="PENDIENTE",
        ))
    return {"client":client,"base":base,"residente":residente,"junta":junta,
            "reservas":reservas,"cargo":cargos[0]["id"]}


def datos(caso, grupo, banco="YAPE"):
    return {"departamento_id":str(did("102")),"banco":banco,
            "fecha_operacion":fecha_lima().isoformat(),"monto":"150.00" if grupo=="CUOTAS" else "25.00",
            **({"reserva_ids":[caso["reservas"][0]]} if grupo=="RESERVAS" else {}),
            **({"cargos_incidencia_ids":[caso["cargo"]]} if grupo=="INCIDENCIAS" else {})}


async def enviar(caso, body, metodo, clave=None, numero=None):
    if metodo == "EN_LINEA":
        return await caso["client"].post("/api/v1/pagos/en-linea", json=body,
            headers={**caso["residente"],"Idempotency-Key":str(clave or uuid4())})
    campos = []
    for k,v in {**body,"numero_operacion":numero or "0"*(DEFAULTS[body["banco"]][1]-1)+"1"}.items():
        campos.extend((k,(None,str(valor))) for valor in (v if isinstance(v,list) else [v]))
    campos.append(("archivo_voucher",("voucher.png",imagen(),"image/png")))
    return await caso["client"].post("/api/v1/pagos/reportar",headers=caso["residente"],files=campos)


@pytest.mark.parametrize("metodo", ["MANUAL","EN_LINEA"])
@pytest.mark.parametrize("banco", list(DEFAULTS))
@pytest.mark.parametrize("grupo", ["CUOTAS","INCIDENCIAS","RESERVAS"])
async def test_cobertura_en_todos_los_metodos_canales_y_conceptos(caso_checkout, metodo, banco, grupo):
    caso = caso_checkout
    body = datos(caso,grupo,banco)
    clave=uuid4()
    r=await enviar(caso,body,metodo,clave)
    assert r.status_code==202,r.text
    recibido=r.json()
    assert len(recibido["numero_operacion"])==DEFAULTS[banco][1]
    if metodo=="MANUAL":
        assert recibido["estado"]=="EN_REVISION"
        otro=await enviar(caso,{**body,"banco":"PLIN" if banco!="PLIN" else "BCP"},"EN_LINEA")
        assert otro.status_code==409 and otro.json()["error_code"]=="PAGO_PENDIENTE_REVISION",otro.text
        cobertura=await caso["client"].get("/api/v1/pagos/coberturas",headers=caso["residente"],params={"departamento_id":body["departamento_id"]})
        assert cobertura.status_code==200 and cobertura.json()["coberturas"][0]["tipo"]==grupo
        async with caso["base"].sessions() as db:
            assert await db.scalar(select(func.count()).select_from(ComprobantePago))==1
            assert await db.scalar(select(func.count()).select_from(ArchivoVoucher))==1
        aprobada=await caso["client"].post(f"/api/v1/pagos/{recibido['comprobante_id']}/conciliar",headers=caso["junta"],json={"decision":"APROBADO"})
        assert aprobada.status_code==200,aprobada.text
    else:
        assert recibido["estado"]=="APROBADO"
        async with caso["base"].sessions() as db:
            assert await db.scalar(select(func.count()).select_from(ComprobantePago))==1
            assert await db.scalar(select(func.count()).select_from(ArchivoVoucher))==1
        repetida=await enviar(caso,body,metodo,clave)
        assert repetida.status_code==200 and repetida.json()["estado"]=="APROBADO",repetida.text
        assert repetida.json()["numero_operacion"]==recibido["numero_operacion"]
    async with caso["base"].sessions() as db:
        assert await db.scalar(select(func.count()).select_from(BloqueoPago).where(BloqueoPago.activo))==0
    pagada=await enviar(caso,body,"EN_LINEA")
    assert pagada.status_code==409,pagada.text


async def test_solicitudes_concurrentes_y_clave_durable(caso_checkout):
    caso=caso_checkout
    body=datos(caso,"RESERVAS")
    resultados=await asyncio.gather(enviar(caso,body,"MANUAL"),enviar(caso,body,"EN_LINEA"))
    assert sorted(r.status_code for r in resultados)==[202,409],[r.text for r in resultados]
    # Misma tarifa, otra reserva: debe permitirse y mantener el intento en reintentos.
    otra={**body,"reserva_ids":[caso["reservas"][1]]}
    clave=uuid4()
    resultados=await asyncio.gather(enviar(caso,otra,"EN_LINEA",clave),enviar(caso,otra,"EN_LINEA",clave))
    assert sorted(r.status_code for r in resultados)==[200,202],[r.text for r in resultados]
    assert len({r.json()["comprobante_id"] for r in resultados})==1
    cambiada=await enviar(caso,{**otra,"monto":"24.99"},"EN_LINEA",clave)
    assert cambiada.status_code==409 and cambiada.json()["error_code"]=="CLAVE_PAGO_REUTILIZADA"


async def test_observado_requiere_subsanar_y_rechazado_libera(caso_checkout):
    caso=caso_checkout
    body=datos(caso,"CUOTAS")
    r=await enviar(caso,body,"MANUAL")
    rid=r.json()["comprobante_id"]
    ruta=f"/api/v1/pagos/{rid}/conciliar"
    r=await caso["client"].post(ruta,headers=caso["junta"],json={"decision":"OBSERVADO","motivo_rechazo":"Adjunta evidencia legible"})
    assert r.status_code==200,r.text
    assert (await enviar(caso,body,"EN_LINEA")).status_code==409
    subsanada=await caso["client"].put(f"/api/v1/pagos/{rid}/voucher",headers=caso["residente"],files={"archivo_voucher":("nuevo.png",imagen(),"image/png")})
    assert subsanada.status_code==202,subsanada.text
    r=await caso["client"].post(ruta,headers=caso["junta"],json={"decision":"RECHAZADO","motivo_rechazo":"Operación incorrecta"})
    assert r.status_code==200,r.text
    assert (await enviar(caso,body,"EN_LINEA")).status_code==202


async def test_operacion_no_se_reutiliza_cambiando_importe(caso_checkout):
    caso=caso_checkout
    body=datos(caso,"CUOTAS","BCP")
    r=await enviar(caso,body,"MANUAL",numero="000001")
    assert r.status_code==202,r.text
    r=await enviar(caso,{**body,"monto":"149.00"},"MANUAL",numero="000001")
    assert r.status_code==409 and r.json()["error_code"]=="OPERACION_YA_REPORTADA",r.text
    async with caso["base"].sessions() as db:
        assert (await db.scalar(select(ComprobantePago))).numero_operacion=="000001"
