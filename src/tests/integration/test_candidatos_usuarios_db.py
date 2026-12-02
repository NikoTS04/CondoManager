"""Selección contextual y global con identidades y unidades persistidas."""

import pytest

from src.tests.integration.test_alta_usuarios_db import login, otro_condominio

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]


async def test_buscar_para_relevo_y_asignar_cuenta_externa(api_usuarios):
    client, base = api_usuarios
    superadmin = await login(client)
    junta = await login(client, "admin@villabonita3.pe", "Admin123!")
    otro = await otro_condominio(base)
    ruta = f"/api/v1/condominios/{base.cid}/usuarios/candidatos"
    externa = f"/api/v1/condominios/{otro}/usuarios/candidatos"

    async def buscar(url, actor, uso, **params):
        return await client.get(url, headers=actor, params={"uso": uso, **params})

    respuesta = await buscar(ruta, junta, "SALIENTE_INQUILINO", q="LUCÍA FERNÁNDEZ")
    assert respuesta.status_code == 200, respuesta.text
    (persona,) = respuesta.json()
    (unidad,) = persona["unidades"]
    assert unidad["numero"] == "504" and unidad["edificio_nombre"]
    assert unidad["tipo_relacion"] == "INQUILINO"
    assert (await buscar(ruta, junta, "ASIGNACION")).status_code == 403
    assert (await buscar(externa, junta, "ENTRANTE")).status_code == 403
    assert (await buscar(externa, superadmin, "ENTRANTE")).json() == []
    assert (await buscar(externa, superadmin, "ASIGNACION", q=persona["email"])).json() == [
        {**persona, "unidades": []}
    ]
    pagina = (await buscar(externa, superadmin, "ASIGNACION", limit=2)).json()
    siguiente = (await buscar(externa, superadmin, "ASIGNACION", limit=1, offset=1)).json()
    assert siguiente == pagina[1:2] and siguiente
    assert not (await buscar(externa, superadmin, "ASIGNACION", q="superadmin@")).json()
    asignacion = await client.put(
        f"/api/v1/condominios/{otro}/usuarios/{persona['id']}/rol",
        headers=superadmin,
        json={"rol": "RESIDENTE"},
    )
    assert asignacion.status_code == 200
    assert (await buscar(externa, superadmin, "ENTRANTE")).json() == [{**persona, "unidades": []}]
