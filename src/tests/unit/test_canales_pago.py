"""Los seis canales validan longitud y conservan ceros sin aritmética sobre códigos."""

import pytest
from pydantic import ValidationError

from src.core.config import Settings, settings
from src.modules.pagos.canales import catalogo_canales, generar_operacion, validar_operacion


@pytest.mark.parametrize("banco,longitud", [("YAPE",8),("PLIN",8),("BCP",6),("INTERBANK",7),("BBVA",6),("SCOTIABANK",10)])
def test_longitudes_y_ceros(banco, longitud):
    numero = "0" * (longitud - 1) + "1"
    assert validar_operacion(banco, numero) == numero
    assert len(generar_operacion(banco)) == longitud
    for invalido in (numero[:-1], numero + "0", "a" + numero[1:], "١" * longitud, "1 " + numero[2:]):
        with pytest.raises(ValueError):
            validar_operacion(banco, invalido)


def test_catalogo_configurable_sin_alterar_requisito_billeteras(monkeypatch):
    monkeypatch.setattr(settings, "PAGO_LONGITUDES_OPERACION", '{"BCP":[6,8]}')
    assert next(c for c in catalogo_canales() if c["codigo"] == "BCP")["longitudes"] == [6,8]
    assert validar_operacion("BCP", "00000001") == "00000001"
    for configuracion in ('{"YAPE":[7]}', '{"BCP":[]}', '{"BCP":[0]}', '{"BBVA":[true]}'):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, PAGO_LONGITUDES_OPERACION=configuracion)
