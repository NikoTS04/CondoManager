from datetime import UTC, datetime, timedelta

import pytest

from src.core.errors import APIError
from src.modules.reservas.bloqueos import SolicitudCierre

AHORA = datetime(2026, 12, 1, 18, tzinfo=UTC)


def test_el_cierre_inmediato_toma_el_inicio_del_servidor():
    fin = AHORA + timedelta(hours=2)
    solicitud = SolicitudCierre(fin=fin, motivo="Reparación")
    assert solicitud.intervalo(AHORA) == (AHORA, fin)


@pytest.mark.parametrize(
    "inicio, fin",
    [
        (None, AHORA),
        (AHORA, AHORA + timedelta(hours=1)),
        (AHORA + timedelta(hours=1), AHORA + timedelta(hours=1)),
    ],
)
def test_rechaza_intervalos_vencidos_o_sin_duracion(inicio, fin):
    solicitud = SolicitudCierre(inicio=inicio, fin=fin, motivo="Reparación")
    with pytest.raises(APIError, match="fin posterior") as error:
        solicitud.intervalo(AHORA)
    assert error.value.status_code == 422
