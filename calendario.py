"""Días de operación: TransAndes trabaja de lunes a sábado."""

from datetime import date, timedelta


def es_habil(dia):
    return dia.weekday() != 6


def siguiente_habil(dia):
    dia += timedelta(days=1)
    while not es_habil(dia):
        dia += timedelta(days=1)
    return dia


def sumar_habiles(dia, cantidad):
    for _ in range(cantidad):
        dia = siguiente_habil(dia)
    return dia


def a_fecha(texto):
    return date.fromisoformat(texto)


def habiles_entre(desde, hasta):
    """Días hábiles que pasan desde una fecha hasta otra."""
    cantidad = 0
    while desde < hasta:
        desde = siguiente_habil(desde)
        cantidad += 1
    return cantidad
