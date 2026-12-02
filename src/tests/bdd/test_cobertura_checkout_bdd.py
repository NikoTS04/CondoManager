"""BDD ejecutable de cobertura entre reporte y checkout, con PostgreSQL."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, scenarios, then, when

from src.main import app
from src.shared.fechas import fecha_lima
from src.tests.integration.test_pagos_db import imagen
from src.tests.pagos_db import did

pytestmark = pytest.mark.postgres
scenarios("../../../specs/02-domains/02-pagos-y-moras/features/cobertura_checkout.feature")


@pytest.fixture
def flujo_cobertura(db_pagos):
    with TestClient(app) as client:
        def login(email, password):
            r = client.post("/api/v1/auth/login", json={"email":email,"password":password})
            assert r.status_code == 200,r.text
            return {"Authorization":"Bearer "+r.json()["access_token"]}
        yield {"client":client,"residente":login("moroso402@villabonita3.pe","Moroso123!"),
               "junta":login("admin@villabonita3.pe","Admin123!")}


@given("una unidad con cuota pendiente y un pago reportado")
def reportado(flujo_cobertura):
    f=flujo_cobertura
    f["datos"]={"departamento_id":str(did()),"banco":"YAPE","monto":"170.00","fecha_operacion":fecha_lima().isoformat()}
    r=f["client"].post("/api/v1/pagos/reportar",headers=f["residente"],data={**f["datos"],"numero_operacion":"00000001"},files={"archivo_voucher":("v.png",imagen(),"image/png")})
    assert r.status_code==202,r.text
    f["id"]=r.json()["comprobante_id"]


@when("intenta pagar la misma deuda por otro canal en línea")
def otro_metodo(flujo_cobertura):
    f=flujo_cobertura
    f["respuesta"]=f["client"].post("/api/v1/pagos/en-linea",headers={**f["residente"],"Idempotency-Key":str(uuid4())},json={**f["datos"],"banco":"PLIN"})


@then("el nuevo pago se bloquea sin crear otro comprobante")
def bloqueado(flujo_cobertura):
    f=flujo_cobertura
    assert f["respuesta"].status_code==409,f["respuesta"].text
    assert f["respuesta"].json()["error_code"]=="PAGO_PENDIENTE_REVISION"
    assert len(f["client"].get("/api/v1/pagos/comprobantes",headers=f["residente"]).json())==1


@when("Junta rechaza el reporte pendiente")
def rechazar(flujo_cobertura):
    f=flujo_cobertura
    r=f["client"].post(f"/api/v1/pagos/{f['id']}/conciliar",headers=f["junta"],json={"decision":"RECHAZADO","motivo_rechazo":"Corregir operación"})
    assert r.status_code==200,r.text


@then("puede registrar un checkout con operación numérica e intento repetible")
def checkout(flujo_cobertura):
    f=flujo_cobertura
    headers={**f["residente"],"Idempotency-Key":str(uuid4())}
    respuestas=[f["client"].post("/api/v1/pagos/en-linea",headers=headers,json=f["datos"]) for _ in range(2)]
    assert [r.status_code for r in respuestas]==[202,200],[r.text for r in respuestas]
    assert respuestas[0].json()["comprobante_id"]==respuestas[1].json()["comprobante_id"]
    assert len(respuestas[0].json()["numero_operacion"])==8
