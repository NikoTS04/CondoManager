"""Catálogo del proyecto, compartido por API, formularios y checkout."""

import json
import re
import secrets

from src.core.config import settings

DEFAULTS = {
    "YAPE": ("Yape", 8), "PLIN": ("Plin", 8),
    "BCP": ("BCP", 6), "INTERBANK": ("Interbank", 7),
    "BBVA": ("BBVA", 6), "SCOTIABANK": ("Scotiabank", 10),
}


def catalogo_canales():
    configuracion = json.loads(settings.PAGO_LONGITUDES_OPERACION or "{}")
    canales = []
    for codigo, (nombre, longitud) in DEFAULTS.items():
        longitudes = sorted(set(configuracion.get(codigo, [longitud])))
        alternativas = "|".join(f"[0-9]{{{n}}}" for n in longitudes)
        descripcion = " o ".join(map(str, longitudes))
        canales.append({
            "codigo": codigo, "nombre": nombre, "longitudes": longitudes,
            "patron": f"^(?:{alternativas})$",
            "ayuda": f"Ingresa los {descripcion} dígitos de tu operación {nombre}.",
        })
    return canales


def validar_operacion(banco: str, numero: str) -> str:
    canal = next((c for c in catalogo_canales() if c["codigo"] == banco), None)
    if canal is None:
        raise ValueError("Canal no permitido.")
    if not isinstance(numero, str) or not re.fullmatch(canal["patron"], numero.strip()):
        raise ValueError(canal["ayuda"])
    return numero.strip()


def generar_operacion(banco: str) -> str:
    canal = next(c for c in catalogo_canales() if c["codigo"] == banco)
    longitud = canal["longitudes"][0]
    return "".join(secrets.choice("0123456789") for _ in range(longitud))
