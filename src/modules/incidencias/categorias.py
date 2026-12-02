"""Catálogo fijo para nuevos reportes; los históricos conservan su texto."""

from enum import StrEnum


class CategoriaReporte(StrEnum):
    ILUMINACION = "Iluminación"
    ASCENSORES = "Ascensores"
    PLOMERIA = "Plomería y filtraciones"
    ELECTRICIDAD = "Electricidad"
    LIMPIEZA = "Limpieza"
    SEGURIDAD = "Seguridad y portones"
    AREAS_COMUNES = "Áreas comunes"
    OTROS = "Otros"
