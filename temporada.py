"""Demanda del e-commerce en Chile a lo largo del año."""

from datetime import date, timedelta

# Nivel de cada mes (1 = mes promedio). Entre un mes y otro el cambio es gradual.
MESES = {1: 0.84, 2: 0.80, 3: 0.92, 4: 0.93, 5: 0.98, 6: 1.10, 7: 1.00, 8: 0.98, 9: 0.96, 10: 1.00, 11: 1.06, 12: 1.22}
CRECIMIENTO_ANUAL = 0.15
REFERENCIA = date(2026, 11, 1)  # centro de la historia inicial

CYBER = (1.25, 1.32, 1.32, 1.22, 1.15, 1.10)               # lunes a sábado
BLACK_FRIDAY = {0: 1.30, 1: 1.28, 3: 1.38, 4: 1.28, 5: 1.15, 6: 1.08}  # días desde el viernes


def _nivel_mes(dia):
    centro = date(dia.year, dia.month, 15)
    if dia >= centro:
        otro = date(dia.year + dia.month // 12, dia.month % 12 + 1, 15)
    else:
        otro = date(dia.year - (dia.month == 1), (dia.month - 2) % 12 + 1, 15)
    t = abs((dia - centro).days) / abs((otro - centro).days)
    return (1 - t) * MESES[dia.month] + t * MESES[otro.month]


def _primer_lunes(anio, mes):
    dia = date(anio, mes, 1)
    return dia + timedelta(days=-dia.weekday() % 7)


def _evento(dia):
    for mes in (6, 11):
        dias = (dia - _primer_lunes(dia.year, mes)).days
        if 0 <= dias < 6:
            return CYBER[dias]
    ultimo = date(dia.year, 11, 30)
    viernes = ultimo - timedelta(days=(ultimo.weekday() - 4) % 7)
    if (dia - viernes).days in BLACK_FRIDAY:
        return BLACK_FRIDAY[(dia - viernes).days]
    if (dia.month, dia.day) in ((12, 25), (1, 1)):
        return 0.35
    if dia.month == 12 and 9 <= dia.day <= 22:
        return 1 + 0.18 * (dia.day - 8) / 14
    if dia.month == 12 and dia.day >= 24:
        return 0.80
    return 1.0


def crecimiento(dia):
    return (1 + CRECIMIENTO_ANUAL) ** ((dia - REFERENCIA).days / 365)


def temporada(dia):
    """Veces el volumen normal de la historia inicial, sin contar el crecimiento."""
    return _nivel_mes(dia) / _nivel_mes(REFERENCIA) * _evento(dia)
