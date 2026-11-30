from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from src.core.models_audit import AuditoriaLogORM
from src.modules.notificaciones.models import Notificacion
from src.modules.pagos.models import ComprobantePago
from src.modules.reservas import bloqueos
from src.modules.reservas.models import (
    BloqueoArea,
    CancelacionReserva,
    CobroReserva,
    EventoReservaOutbox,
    Reserva,
)
from src.tests.integration.test_alta_usuarios_db import login, otro_condominio
from src.tests.integration.test_catalogo_areas_db import turno

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]
AREA = "11111111-1111-1111-1111-111111111101"


async def test_bloqueo_calendario_reserva_y_liberacion(api_usuarios):
    client, base = api_usuarios
    junta = await login(client, "admin@villabonita3.pe", "Admin123!")
    residente = await login(client, "residente102@villabonita3.pe", "Residente123!")
    datos = turno(base, AREA)
    ruta = f"/api/v1/condominios/{base.cid}/areas/{AREA}/bloqueos"
    body = {
        "inicio": datos["fecha_reserva"] + "T14:00:00-05:00",
        "fin": datos["fecha_reserva"] + "T16:00:00-05:00",
        "motivo": "Mantenimiento",
    }
    assert (await client.post(ruta, headers=residente, json=body)).status_code == 403
    r = await client.post(ruta, headers=junta, json=body)
    assert r.status_code == 201, r.text
    bid = r.json()["id"]
    calendario = await client.get(
        f"/api/v1/areas/{AREA}/disponibilidad",
        headers=residente,
        params={"fecha": datos["fecha_reserva"]},
    )
    assert calendario.json() == [{"hora_inicio": "14:00:00", "hora_fin": "16:00:00"}]
    assert (await client.post("/api/v1/reservas", headers=residente, json=datos)).status_code == 409
    assert (await client.delete(ruta + "/" + bid, headers=junta)).status_code == 200
    assert (await client.delete(ruta + "/" + bid, headers=junta)).status_code == 200
    assert (await client.post("/api/v1/reservas", headers=residente, json=datos)).status_code == 201
    assert (await client.post(ruta, headers=junta, json=body)).status_code == 409
    async with base.sessions() as db:
        assert (await db.get(BloqueoArea, UUID(bid))).activo is False
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditoriaLogORM)
                .where(
                    AuditoriaLogORM.accion_ejecutada.in_(["AREA_BLOQUEADA", "BLOQUEO_LEVANTADO"])
                )
            )
            == 2
        )


def solicitud_mantenimiento(datos):
    return {
        "inicio": datos["fecha_reserva"] + "T13:00:00-05:00",
        "fin": datos["fecha_reserva"] + "T17:00:00-05:00",
        "motivo": "Reparación del salón",
    }


async def test_cierre_urgente_cancela_y_envia_un_solo_aviso(api_usuarios, monkeypatch):
    client, base = api_usuarios
    junta = await login(client, "admin@villabonita3.pe", "Admin123!")
    residente = await login(client, "residente102@villabonita3.pe", "Residente123!")
    datos = turno(base, AREA)
    creada = await client.post("/api/v1/reservas", headers=residente, json=datos)
    assert creada.status_code == 201, creada.text
    rid = UUID(creada.json()["id"])
    comprobante = uuid4()
    async with base.sessions() as db, db.begin():
        reserva = await db.get(Reserva, rid)
        db.add(
            ComprobantePago(
                id=comprobante,
                departamento_id=reserva.departamento_id,
                banco_origen="BCP",
                numero_operacion=uuid4().hex,
                fecha_operacion=datetime.now(UTC).date(),
                monto=Decimal("50.00"),
                url_voucher="voucher",
                idempotency_hash=uuid4().hex * 2,
                estado="APROBADO",
                conciliado_en=datetime.now(UTC),
            )
        )
        await db.flush()
        db.add(
            CobroReserva(
                reserva_id=rid,
                comprobante_id=comprobante,
                monto=Decimal("50.00"),
                monto_compensado=Decimal("10.00"),
            )
        )
    ahora = datetime.fromisoformat(datos["fecha_reserva"] + "T14:30:00-05:00")

    class Reloj(datetime):
        @classmethod
        def now(cls, tz=None):
            return ahora.astimezone(tz)

    monkeypatch.setattr(bloqueos, "datetime", Reloj)
    ruta = f"/api/v1/condominios/{base.cid}/areas/{AREA}/bloqueos"
    solicitud = {**solicitud_mantenimiento(datos), "inicio": None}
    previa = await client.post(ruta + "/previsualizar", headers=junta, json=solicitud)
    assert previa.status_code == 200, previa.text
    vista = previa.json()
    (afectada,) = vista["reservas"]
    assert afectada["id"] == str(rid) and afectada["en_curso"] and afectada["titular"]
    confirmacion = {**solicitud, "operacion_id": vista["operacion_id"], "reservas_ids": [str(rid)]}
    cierre = await client.post(ruta + "/confirmar", headers=junta, json=confirmacion)
    assert cierre.status_code == 200, cierre.text
    resultado = cierre.json()
    assert resultado["reservas_en_curso"] == [str(rid)]
    assert datetime.fromisoformat(resultado["bloqueo"]["inicio"]) == ahora
    assert resultado["avisos_por_estado"] == {"EN_COLA": 1}
    repeticion = await client.post(ruta + "/confirmar", headers=junta, json=confirmacion)
    assert repeticion.json() == resultado
    cambio = await client.post(
        ruta + "/confirmar", headers=junta, json={**confirmacion, "motivo": "Otro motivo"}
    )
    assert cambio.status_code == 409 and cambio.json()["error_code"] == "IDEMPOTENCIA_CONFLICTO"

    bid = UUID(resultado["bloqueo"]["id"])
    async with base.sessions() as db, db.begin():
        assert (await db.get(Reserva, rid)).estado == "CANCELADA"
        cancelacion = await db.get(CancelacionReserva, rid)
        assert cancelacion.resultado["ajuste_economico"]["estado"] == "PENDIENTE"
        assert cancelacion.resultado["ajuste_economico"]["monto"] == "40.00"
        assert not await db.scalar(
            select(EventoReservaOutbox).where(
                EventoReservaOutbox.reserva_id == rid,
                EventoReservaOutbox.tipo == "ReservaCanceladaEvent",
            )
        )
        (aviso,) = list(await db.scalars(select(Notificacion).where(Notificacion.evento_id == bid)))
        assert aviso.operacion_id == rid and "seccion=reservas" in aviso.cuerpo
        aviso.estado = "FALLIDO_PERMANENTE"
        acciones = list(
            await db.scalars(
                select(AuditoriaLogORM.accion_ejecutada).where(
                    AuditoriaLogORM.accion_ejecutada.in_(["AREA_BLOQUEADA", "RESERVA_CANCELADA"])
                )
            )
        )
        assert sorted(acciones) == ["AREA_BLOQUEADA", "RESERVA_CANCELADA"]
    estado = await client.get(f"{ruta}/{bid}/avisos", headers=junta)
    assert estado.json()["avisos_por_estado"] == {"FALLIDO_PERMANENTE": 1}
    reserva_nueva = await client.post(
        "/api/v1/reservas", headers=residente, json=turno(base, AREA, "15:00", "16:00")
    )
    assert reserva_nueva.status_code == 409
    libre = await client.post(
        "/api/v1/reservas", headers=residente, json=turno(base, AREA, "17:00", "18:00")
    )
    assert libre.status_code == 201


async def test_revalida_reservas_antes_de_confirmar(api_usuarios):
    client, base = api_usuarios
    junta = await login(client, "admin@villabonita3.pe", "Admin123!")
    residente = await login(client, "residente102@villabonita3.pe", "Residente123!")
    datos = turno(base, AREA)
    solicitud = solicitud_mantenimiento(datos)
    ruta = f"/api/v1/condominios/{base.cid}/areas/{AREA}/bloqueos"
    previa = await client.post(ruta + "/previsualizar", headers=junta, json=solicitud)
    assert previa.status_code == 200 and previa.json()["reservas"] == []
    creada = await client.post("/api/v1/reservas", headers=residente, json=datos)
    assert creada.status_code == 201, creada.text
    rid = creada.json()["id"]
    confirmacion = {**solicitud, "operacion_id": previa.json()["operacion_id"], "reservas_ids": []}
    conflicto = await client.post(ruta + "/confirmar", headers=junta, json=confirmacion)
    assert conflicto.status_code == 409
    assert conflicto.json()["error_code"] == "RESERVAS_AFECTADAS_CAMBIARON"
    assert conflicto.json()["detalles"]["vista"]["reservas"][0]["id"] == rid
    async with base.sessions() as db:
        assert (await db.get(Reserva, UUID(rid))).estado == "CONFIRMADA"
        assert not await db.scalar(select(BloqueoArea).where(BloqueoArea.area_id == UUID(AREA)))
    confirmacion["reservas_ids"] = [rid]
    confirmada = await client.post(ruta + "/confirmar", headers=junta, json=confirmacion)
    assert confirmada.status_code == 200, confirmada.text


async def test_previsualizacion_y_confirmacion_restringen_acceso(api_usuarios):
    client, base = api_usuarios
    auditor = await login(client, "auditor@villabonita3.pe", "Auditor123!")
    junta = await login(client, "admin@villabonita3.pe", "Admin123!")
    otro = await otro_condominio(base)
    solicitud = solicitud_mantenimiento(turno(base, AREA))
    for contexto, actor in ((base.cid, auditor), (otro, junta)):
        ruta = f"/api/v1/condominios/{contexto}/areas/{AREA}/bloqueos"
        previa = await client.post(ruta + "/previsualizar", headers=actor, json=solicitud)
        assert previa.status_code == 403
        confirmada = await client.post(
            ruta + "/confirmar",
            headers=actor,
            json={**solicitud, "operacion_id": str(uuid4()), "reservas_ids": []},
        )
        assert confirmada.status_code == 403
