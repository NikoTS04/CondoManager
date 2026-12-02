"""Costo único, privacidad, reparto atómico y transición de incidencias históricas."""

import asyncio
from decimal import Decimal
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from src.core.models_audit import AuditoriaLogORM
from src.modules.condominios.models import Departamento, Edificio
from src.modules.incidencias.models import ActualizacionIncidencia, AsignacionIncidencia, Incidencia
from src.modules.incidencias.reparto_models import CargoIncidencia, RepartoIncidencia
from src.modules.usuarios.demo import id_demo
from src.modules.usuarios.piloto import CONDOMINIO_PILOTO_ID
from src.tests.integration.test_asignacion_incidencias_db import (
    asignacion_body,
    junta,
    reportar_y_asignar,
    reportar_y_asignar_historico,
)
from src.tests.integration.test_incidencias_db import JUNTA, RUTA, reportar, residente
from src.tests.integration.test_repartos_incidencias_db import costo as costo_historico
from src.tests.integration.test_repartos_incidencias_db import publicar
from src.tests.integration.test_seguimiento_incidencias_db import avance, foto, resolucion

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]


def multipart(datos):
    return {k: (None, str(v)) for k, v in datos.items() if v is not None}


async def crear_con_costo(client, headers, *, alcance="EDIFICIO", monto="100.00"):
    creado = await reportar(client, await residente(client), alcance=alcance)
    assert creado.status_code == 201, creado.text
    iid = creado.json()["id"]
    datos = asignacion_body(
        responsable=id_demo(JUNTA), repuesto="Balastro LED",
        monto_repuesto=monto, monto_mano_obra="50.00",
    )
    respuesta = await client.post(
        f"{RUTA}/{iid}/asignacion", headers={**headers, "Idempotency-Key": str(uuid4())},
        files={**multipart(datos), "evidencia": foto()},
    )
    assert respuesta.status_code == 201, respuesta.text
    return iid, datos


async def preview(client, headers, iid, metodo="EQUITATIVA"):
    respuesta = await client.post(
        f"{RUTA}/{iid}/resolucion/previsualizacion", headers=headers, json={"metodo": metodo}
    )
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


async def test_costo_unico_no_se_duplica_y_sustento_es_privado(api_usuarios):
    client, base = api_usuarios
    headers = await junta(client)
    iid, datos = await crear_con_costo(client, headers)
    resumen = await client.get(f"{RUTA}/{iid}/costo-unico", headers=headers)
    assert resumen.status_code == 200, resumen.text
    costo = resumen.json()["costo"]
    assert (costo["monto_repuesto"], costo["monto_mano_obra"], costo["monto"]) == ("100.00", "50.00", "150.00")
    assert costo["tiene_evidencia"] and costo["publico"] is False
    assert resumen.json()["repartos"] == []
    assert not resumen.json()["requiere_regularizacion"]
    rh = await residente(client)
    assert (await client.get(f"{RUTA}/{iid}/costo-unico", headers=rh)).status_code == 403
    assert (await client.get(f"{RUTA}/{iid}/historial", headers=rh)).json()["items"] == []
    assert (await client.get(f"{RUTA}/{iid}/actualizaciones/{costo['id']}/evidencia", headers=rh)).status_code == 404
    assert (await client.get(f"{RUTA}/{iid}/actualizaciones/{costo['id']}/evidencia", headers=headers)).status_code == 200
    bloqueado = await client.post(f"{RUTA}/{iid}/seguimiento", headers=headers, files=avance(2))
    assert bloqueado.status_code == 409
    ruta = f"{RUTA}/{iid}/costos/{costo['id']}/reparto"
    assert (await client.post(f"{ruta}/previsualizacion", headers=headers, json={
        "alcance": "TODOS", "metodo": "EQUITATIVA", "concepto": "Otro cobro", "motivo": "Prueba",
    })).status_code == 409
    datos.update(version=2)
    cambio = await client.post(f"{RUTA}/{iid}/asignacion", headers={**headers, "Idempotency-Key": str(uuid4())}, json=datos)
    assert cambio.status_code == 201, cambio.text
    datos.update(version=3, monto_mano_obra="150.00")
    rechazado = await client.post(f"{RUTA}/{iid}/asignacion", headers={**headers, "Idempotency-Key": str(uuid4())}, json=datos)
    assert rechazado.status_code == 409
    async with base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(ActualizacionIncidencia)) == 1
        assert await db.scalar(select(func.count()).select_from(RepartoIncidencia)) == 0


@pytest.mark.parametrize("alcance", ["EDIFICIO", "CONDOMINIO"])
@pytest.mark.parametrize("metodo", ["EQUITATIVA", "POR_ALICUOTA"])
async def test_resuelve_y_reparte_total_exacto_solo_a_su_alcance(api_usuarios, alcance, metodo):
    client, base = api_usuarios
    headers = await junta(client)
    async with base.sessions() as db, db.begin():
        torre = Edificio(condominio_id=CONDOMINIO_PILOTO_ID, nombre_bloque="Otra torre", total_pisos=1)
        db.add(torre)
        await db.flush()
        otra = Departamento(edificio_id=torre.id, numero="OT1", piso=1, coeficiente_participacion=Decimal("10.00"))
        inactiva = Departamento(edificio_id=torre.id, numero="OT2", piso=1, coeficiente_participacion=Decimal("10.00"), activo=False)
        db.add_all([otra, inactiva])
        await db.flush()
        otro_id, inactivo_id = str(otra.id), str(inactiva.id)
    iid, _ = await crear_con_costo(client, headers, alcance=alcance, monto="100.01")
    reparto = await preview(client, headers, iid, metodo)
    ids = {p["departamento_id"] for p in reparto["participantes"]}
    assert (otro_id in ids) == (alcance == "CONDOMINIO")
    assert inactivo_id not in ids
    assert sum(Decimal(p["monto"]) for p in reparto["participantes"]) == Decimal("150.01")
    if metodo == "EQUITATIVA":
        assert max(Decimal(p["monto"]) for p in reparto["participantes"]) - min(Decimal(p["monto"]) for p in reparto["participantes"]) <= Decimal("0.01")
    else:
        total_peso = sum(Decimal(p["coeficiente"]) for p in reparto["participantes"])
        assert all(abs(Decimal(p["monto"]) - Decimal("150.01") * Decimal(p["coeficiente"]) / total_peso) < Decimal("0.01") for p in reparto["participantes"])
    clave = {**headers, "Idempotency-Key": str(uuid4())}
    datos = resolucion(2, metodo=metodo, huella=reparto["huella"])
    primera, repetida = await asyncio.gather(*[
        client.post(f"{RUTA}/{iid}/resolucion", headers=clave, files=datos) for _ in range(2)
    ])
    assert primera.status_code == repetida.status_code == 201, (primera.text, repetida.text)
    assert primera.json() == repetida.json()
    resumen = (await client.get(f"{RUTA}/{iid}/costo-unico", headers=headers)).json()
    assert len(resumen["repartos"]) == 1 and resumen["repartos"][0]["monto"] == "150.01"
    async with base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(RepartoIncidencia)) == 1
        assert await db.scalar(select(func.sum(CargoIncidencia.monto))) == Decimal("150.01")
        assert await db.scalar(select(func.count()).select_from(ActualizacionIncidencia)) == 2
        log = await db.scalar(select(AuditoriaLogORM).where(AuditoriaLogORM.accion_ejecutada == "RESOLUCION_TICKET_INCIDENCIA"))
        assert log.hash_actual and log.estado_posterior["total"] == "150.01"


async def test_preview_obsoleto_no_resuelve_ni_deja_cargos_parciales(api_usuarios):
    client, base = api_usuarios
    headers = await junta(client)
    iid, _ = await crear_con_costo(client, headers)
    reparto = await preview(client, headers, iid, "POR_ALICUOTA")
    async with base.sessions() as db, db.begin():
        unidad = await db.get(Departamento, UUID(reparto["participantes"][0]["departamento_id"]))
        unidad.coeficiente_participacion += Decimal("0.0001")
    fallida = await client.post(f"{RUTA}/{iid}/resolucion", headers=headers,
        files=resolucion(2, metodo="POR_ALICUOTA", huella=reparto["huella"]))
    assert fallida.status_code == 409, fallida.text
    async with base.sessions() as db:
        assert (await db.get(Incidencia, UUID(iid))).estado == "ASIGNADO"
        assert await db.scalar(select(func.count()).select_from(CargoIncidencia)) == 0
        assert await db.scalar(select(func.count()).select_from(ActualizacionIncidencia)) == 1


async def test_fallo_de_cargos_revierte_resolucion_y_auditorias(api_usuarios, monkeypatch):
    from src.core.errors import APIError
    from src.modules.incidencias.reparto import RepartosService

    client, base = api_usuarios
    headers = await junta(client)
    iid, _ = await crear_con_costo(client, headers)
    reparto = await preview(client, headers, iid)
    original = RepartosService.guardar_reparto

    async def falla_despues_de_crear(*args, **kwargs):
        await original(*args, **kwargs)
        raise APIError(503, "FALLO_PRUEBA", "Fallo transaccional de prueba.")

    monkeypatch.setattr(RepartosService, "guardar_reparto", falla_despues_de_crear)
    fallida = await client.post(f"{RUTA}/{iid}/resolucion", headers=headers,
        files=resolucion(2, metodo="EQUITATIVA", huella=reparto["huella"]))
    assert fallida.status_code == 503
    async with base.sessions() as db:
        assert (await db.get(Incidencia, UUID(iid))).estado == "ASIGNADO"
        assert await db.scalar(select(func.count()).select_from(RepartoIncidencia)) == 0
        assert await db.scalar(select(func.count()).select_from(CargoIncidencia)) == 0
        assert await db.scalar(select(func.count()).select_from(AuditoriaLogORM).where(AuditoriaLogORM.accion_ejecutada == "PUBLICACION_REPARTO_INCIDENCIA")) == 0


async def test_reapertura_no_recalcula_ni_duplica_reparto(api_usuarios):
    client, base = api_usuarios
    headers = await junta(client)
    iid, _ = await crear_con_costo(client, headers)
    reparto = await preview(client, headers, iid)
    primera = await client.post(f"{RUTA}/{iid}/resolucion", headers=headers,
        files=resolucion(2, metodo="EQUITATIVA", huella=reparto["huella"]))
    assert primera.status_code == 201, primera.text
    reabierta = await client.post(f"{RUTA}/{iid}/reapertura", headers=await residente(client), json={
        "version": primera.json()["version"], "motivo": "Persiste la falla",
    })
    assert reabierta.status_code == 200
    async with base.sessions() as db, db.begin():
        unidad = await db.get(Departamento, UUID(reparto["participantes"][0]["departamento_id"]))
        unidad.coeficiente_participacion += Decimal("1.00")
    segunda = await client.post(f"{RUTA}/{iid}/resolucion", headers=headers,
        files=resolucion(reabierta.json()["version"]))
    assert segunda.status_code == 201, segunda.text
    async with base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(RepartoIncidencia)) == 1
        assert await db.scalar(select(func.sum(CargoIncidencia.monto))) == Decimal("150.00")


@pytest.mark.parametrize("campo,valor", [
    ("monto_repuesto", "-1.00"), ("monto_repuesto", "0.001"),
    ("monto_repuesto", 100.5), ("monto_repuesto", "9999999999.99"),
    ("repuesto", ""), ("monto_mano_obra", None),
])
async def test_asignacion_invalida_no_deja_datos_parciales(api_usuarios, campo, valor):
    client, base = api_usuarios
    headers = await junta(client)
    creado = await reportar(client, await residente(client))
    iid = creado.json()["id"]
    datos = asignacion_body(responsable=id_demo(JUNTA), repuesto="Balastro", monto_repuesto="100.00", monto_mano_obra="50.00")
    datos[campo] = valor
    respuesta = await client.post(f"{RUTA}/{iid}/asignacion", headers={**headers, "Idempotency-Key": str(uuid4())}, json=datos)
    assert respuesta.status_code == 422, respuesta.text
    async with base.sessions() as db:
        assert (await db.get(Incidencia, UUID(iid))).estado == "REGISTRADO"
        assert await db.scalar(select(func.count()).select_from(AsignacionIncidencia)) == 0
        assert await db.scalar(select(func.count()).select_from(ActualizacionIncidencia)) == 0


async def test_resolucion_exige_reparto_y_rechaza_montos_y_fotos_multiples(api_usuarios):
    client, _ = api_usuarios
    headers = await junta(client)
    iid, _ = await crear_con_costo(client, headers)
    assert (await client.post(f"{RUTA}/{iid}/resolucion", headers=headers, files=resolucion(2))).status_code == 422
    for campo in ("monto", "repuesto", "monto_repuesto", "monto_mano_obra"):
        assert (await client.post(f"{RUTA}/{iid}/resolucion", headers=headers, files=resolucion(2, **{campo: "150"}))).status_code == 422
    archivos = list(resolucion(2).items()) + [("evidencia", foto()), ("evidencia", foto())]
    assert (await client.post(f"{RUTA}/{iid}/resolucion", headers=headers, files=archivos)).status_code == 422


async def test_costo_sin_participantes_no_se_puede_resolver(api_usuarios):
    client, base = api_usuarios
    headers = await junta(client)
    iid, _ = await crear_con_costo(client, headers)
    reparto = await preview(client, headers, iid)
    async with base.sessions() as db, db.begin():
        for p in reparto["participantes"]:
            (await db.get(Departamento, UUID(p["departamento_id"]))).activo = False
    respuesta = await client.post(f"{RUTA}/{iid}/resolucion", headers=headers,
        files=resolucion(2, metodo="EQUITATIVA", huella=reparto["huella"]))
    assert respuesta.status_code == 422
    async with base.sessions() as db:
        assert (await db.get(Incidencia, UUID(iid))).estado == "ASIGNADO"


async def test_historico_sin_cargos_exige_confirmar_costo_y_no_suma_antecedentes(api_usuarios):
    client, base = api_usuarios
    headers = await junta(client)
    iid, _ = await reportar_y_asignar_historico(client, base, headers)
    avanzada = await client.post(f"{RUTA}/{iid}/seguimiento", headers=headers, files=avance(2, monto="999.00"))
    assert avanzada.status_code == 201
    assert (await client.post(f"{RUTA}/{iid}/resolucion", headers=headers, files=resolucion(3))).status_code == 409
    clave = {**headers, "Idempotency-Key": str(uuid4())}
    datos = multipart({"version": 3, "repuesto": "Balastro", "monto_repuesto": "100.00", "monto_mano_obra": "50.00"})
    primera = await client.post(f"{RUTA}/{iid}/costo-unico", headers=clave, files=datos)
    repetida = await client.post(f"{RUTA}/{iid}/costo-unico", headers=clave, files=datos)
    assert primera.status_code == repetida.status_code == 201, (primera.text, repetida.text)
    resumen = (await client.get(f"{RUTA}/{iid}/costo-unico", headers=headers)).json()
    assert resumen["costo"]["monto"] == "150.00"
    assert resumen["requiere_regularizacion"] is False
    async with base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(ActualizacionIncidencia)) == 2


async def test_historico_publicado_se_resuelve_sin_nuevos_cargos(api_usuarios):
    client, base = api_usuarios
    headers = await junta(client)
    iid, aid = await costo_historico(client, base, headers)
    await publicar(client, headers, iid, aid)
    datos = multipart({"version": 3, "monto_repuesto": "0.00", "monto_mano_obra": "0.00"})
    assert (await client.post(f"{RUTA}/{iid}/costo-unico", headers={**headers, "Idempotency-Key": str(uuid4())}, files=datos)).status_code == 409
    resuelta = await client.post(f"{RUTA}/{iid}/resolucion", headers=headers, files=resolucion(3))
    assert resuelta.status_code == 201, resuelta.text
    async with base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(RepartoIncidencia)) == 1
        assert await db.scalar(select(func.sum(CargoIncidencia.monto))) == Decimal("100.01")


async def test_evidencia_invalida_no_confirma_asignacion(api_usuarios):
    client, base = api_usuarios
    headers = await junta(client)
    creado = await reportar(client, await residente(client))
    iid = creado.json()["id"]
    datos = multipart(asignacion_body(responsable=id_demo(JUNTA)))
    respuesta = await client.post(f"{RUTA}/{iid}/asignacion", headers={**headers, "Idempotency-Key": str(uuid4())},
        files={**datos, "evidencia": ("falso.png", BytesIO(b"no imagen"), "image/png")})
    assert respuesta.status_code == 422
    async with base.sessions() as db:
        assert (await db.get(Incidencia, UUID(iid))).estado == "REGISTRADO"


async def test_json_invalido_devuelve_error_de_validacion(api_usuarios):
    client, _ = api_usuarios
    headers = await junta(client)
    respuesta = await client.post(
        f"{RUTA}/{uuid4()}/asignacion",
        headers={**headers, "Idempotency-Key": str(uuid4()), "Content-Type": "application/json"},
        content=b'{"version":',
    )
    assert respuesta.status_code == 422, respuesta.text


async def test_cero_resuelve_sin_cargos_y_clave_reutilizada_no_cambia_resolucion(api_usuarios):
    client, base = api_usuarios
    headers = await junta(client)
    iid, _ = await reportar_y_asignar(client, headers)
    clave = {**headers, "Idempotency-Key": str(uuid4())}
    primera = await client.post(f"{RUTA}/{iid}/resolucion", headers=clave, files=resolucion(2))
    repetida = await client.post(f"{RUTA}/{iid}/resolucion", headers=clave, files=resolucion(2))
    cambiada = await client.post(f"{RUTA}/{iid}/resolucion", headers=clave, files=resolucion(2, descripcion="Otro texto"))
    assert primera.status_code == repetida.status_code == 201
    assert cambiada.status_code == 409
    async with base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(CargoIncidencia)) == 0
        assert await db.scalar(select(func.count()).select_from(ActualizacionIncidencia)) == 2
