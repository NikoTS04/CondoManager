"""Pruebas unitarias para la agenda compartida de reservas (mejora separación de ambientes)."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from src.core.errors import APIError
from src.core.security import get_current_user
from src.main import app
from src.modules.reservas.areas.repository import get_areas_repository
from src.modules.reservas.areas.schemas import AreaComunDTO
from src.modules.reservas.disponibilidad import (
    ZONA_LIMA,
    DisponibilidadRepository,
    DisponibilidadService,
    get_disponibilidad_repository,
)


def _area_dto(cid: UUID, nombre: str = "Zona de Parrilla 1", apertura="08:00", cierre="22:00"):
    return AreaComunDTO(
        id=uuid4(),
        condominio_id=cid,
        edificio_id=None,
        edificio_nombre=None,
        nombre=nombre,
        descripcion="Espacio común",
        aforo_maximo=15,
        costo_reserva=Decimal("30.00"),
        tiempo_maximo_horas=4,
        esta_activa=True,
        hora_apertura=apertura,
        hora_cierre=cierre,
        moneda="PEN",
    )


def test_resolver_rango_agenda_por_defecto_y_validaciones():
    hoy = datetime.now(ZONA_LIMA).date()
    desde, hasta = DisponibilidadService.resolver_rango_agenda(None, None)
    assert desde == hoy
    assert hasta == hoy + timedelta(days=30)

    with pytest.raises(APIError) as pasado:
        DisponibilidadService.resolver_rango_agenda(hoy - timedelta(days=1), None)
    assert pasado.value.status_code == 422
    assert pasado.value.error_code == "FECHA_RESERVA_INVALIDA"

    with pytest.raises(APIError) as invertido:
        DisponibilidadService.resolver_rango_agenda(
            hoy + timedelta(days=5), hoy + timedelta(days=2)
        )
    assert invertido.value.status_code == 422
    assert invertido.value.error_code == "RANGO_FECHAS_INVALIDO"

    with pytest.raises(APIError) as excesivo:
        DisponibilidadService.resolver_rango_agenda(hoy, hoy + timedelta(days=91))
    assert excesivo.value.status_code == 422
    assert excesivo.value.error_code == "RANGO_FECHAS_INVALIDO"


def test_construir_agenda_muestra_reservas_de_otros_bloqueos_y_sin_datos_privados():
    cid = uuid4()
    area_a = _area_dto(cid, "Zona de Parrilla 1")
    area_b = _area_dto(cid, "Sala de Eventos")
    mi_depto = uuid4()
    otro_depto = uuid4()
    dia_1 = datetime.now(ZONA_LIMA).date() + timedelta(days=2)
    dia_2 = dia_1 + timedelta(days=1)

    reservas = [
        {
            "area_id": area_a.id,
            "departamento_id": otro_depto,
            "fecha_reserva": dia_1,
            "hora_inicio": time(18, 0),
            "hora_fin": time(21, 0),
            "zona_horaria": "America/Lima",
        },
        {
            "area_id": area_b.id,
            "departamento_id": mi_depto,
            "fecha_reserva": dia_1,
            "hora_inicio": time(15, 0),
            "hora_fin": time(17, 0),
            "zona_horaria": "UTC",  # 10:00-12:00 en Lima
        },
    ]
    bloqueos = [
        {
            "area_id": area_a.id,
            "inicio": datetime.combine(dia_2, time(14, 0), timezone.utc),  # 09:00 Lima
            "fin": datetime.combine(dia_2, time(16, 0), timezone.utc),  # 11:00 Lima
        }
    ]

    agenda = DisponibilidadService.construir_agenda(
        [area_a, area_b],
        reservas,
        bloqueos,
        dia_1,
        dia_2,
        {str(mi_depto)},
    )
    assert len(agenda) == 3

    # Ordenado por fecha y hora Lima: primero 10:00-12:00 (propia), luego 18:00-21:00 (ajena), luego dia_2 bloqueo
    assert agenda[0].area_id == area_b.id
    assert agenda[0].hora_inicio == "10:00:00"
    assert agenda[0].hora_fin == "12:00:00"
    assert agenda[0].tipo == "RESERVA"
    assert agenda[0].es_propia is True

    assert agenda[1].area_id == area_a.id
    assert agenda[1].hora_inicio == "18:00:00"
    assert agenda[1].hora_fin == "21:00:00"
    assert agenda[1].tipo == "RESERVA"
    assert agenda[1].es_propia is False

    assert agenda[2].area_id == area_a.id
    assert agenda[2].fecha_reserva == dia_2
    assert agenda[2].hora_inicio == "09:00:00"
    assert agenda[2].hora_fin == "11:00:00"
    assert agenda[2].tipo == "BLOQUEO"
    assert agenda[2].es_propia is False

    for item in agenda:
        payload = item.model_dump()
        assert set(payload.keys()) == {
            "area_id",
            "area_nombre",
            "fecha_reserva",
            "hora_inicio",
            "hora_fin",
            "tipo",
            "es_propia",
        }


@pytest.mark.asyncio
async def test_ocupaciones_rango_vacio_y_fallo_cerrado_sql():
    session = AsyncMock()
    repo = DisponibilidadRepository(session)
    hoy = datetime.now(ZONA_LIMA).date()

    reservas, bloqueos = await repo.ocupaciones_rango(uuid4(), [], hoy, hoy)
    assert reservas == [] and bloqueos == []
    session.execute.assert_not_awaited()

    session.execute.side_effect = SQLAlchemyError("tabla ausente")
    with pytest.raises(APIError) as error:
        await repo.ocupaciones_rango(uuid4(), [uuid4()], hoy, hoy)
    assert error.value.status_code == 503
    assert error.value.error_code == "DISPONIBILIDAD_NO_DISPONIBLE"


def test_endpoint_agenda_permite_ver_reservas_de_otros_inquilinos_y_aisla_condominio():
    cid = uuid4()
    otro_cid = uuid4()
    mi_depto = uuid4()
    depto_vecino = uuid4()
    area = _area_dto(cid, "Parrilla Norte")
    fecha = datetime.now(ZONA_LIMA).date() + timedelta(days=3)

    actor = {
        "sub": str(uuid4()),
        "rol": "RESIDENTE",
        "condominio_id": str(cid),
        "departamentos": [{"departamento_id": str(mi_depto), "es_activo": True}],
    }

    class FakeAreasRepo:
        async def contexto(self, c, bloquear=False):
            return type("Ctx", (), {"id": c, "moneda": "PEN"})() if c == cid else None

        async def listar(self, c, moneda, *, activa=None, limit=None, offset=0, residente=None):
            return [area] if c == cid else []

    class FakeDispRepo:
        async def ocupaciones_rango(self, c, area_ids, desde, hasta):
            return (
                [
                    {
                        "area_id": area.id,
                        "departamento_id": depto_vecino,
                        "fecha_reserva": fecha,
                        "hora_inicio": time(19, 0),
                        "hora_fin": time(21, 0),
                        "zona_horaria": "America/Lima",
                    }
                ],
                [],
            )

    app.dependency_overrides[get_current_user] = lambda: actor
    app.dependency_overrides[get_areas_repository] = lambda: FakeAreasRepo()
    app.dependency_overrides[get_disponibilidad_repository] = lambda: FakeDispRepo()
    try:
        with TestClient(app) as client:
            ok = client.get("/api/v1/reservas/agenda")
            assert ok.status_code == 200, ok.text
            assert ok.headers["cache-control"] == "private, no-store"
            assert "Authorization" in ok.headers["vary"]
            data = ok.json()
            assert len(data) == 1
            assert data[0] == {
                "area_id": str(area.id),
                "area_nombre": "Parrilla Norte",
                "fecha_reserva": fecha.isoformat(),
                "hora_inicio": "19:00:00",
                "hora_fin": "21:00:00",
                "tipo": "RESERVA",
                "es_propia": False,
            }
            assert "departamento_id" not in data[0]
            assert "usuario_id" not in data[0]

            cruzado = client.get("/api/v1/reservas/agenda", params={"condominio_id": str(otro_cid)})
            assert cruzado.status_code == 403

            invalido = client.get(
                "/api/v1/reservas/agenda",
                params={"fecha_desde": date(2020, 1, 1).isoformat()},
            )
            assert invalido.status_code == 422
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_areas_repository, None)
        app.dependency_overrides.pop(get_disponibilidad_repository, None)
