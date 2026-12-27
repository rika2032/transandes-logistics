"""Días de operación: TransAndes trabaja de lunes a sábado."""

from datetime import date, timedelta

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre")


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


def fecha_en_palabras(texto):
    """2026-11-16 -> lunes 16 de noviembre de 2026"""
    dia = a_fecha(texto)
    return f"{DIAS[dia.weekday()]} {dia.day} de {MESES[dia.month - 1]} de {dia.year}"
