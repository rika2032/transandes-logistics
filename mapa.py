"""Mapa de comunas: convierte los límites reales de datos/comunas.geojson en trazos SVG."""

import json
import math
from functools import lru_cache

from base_datos import CARPETA

RUTA_LIMITES = CARPETA / "datos" / "comunas.geojson"
ANCHO = 600  # unidades del dibujo; el alto sale de las proporciones reales
# Ancho aproximado de una letra del mapa: 15 unidades en computador y 24 en celular (ver .mapa text).
LETRA, LETRA_CELULAR = 7.8, 12


def _centro(puntos):
    """Centro de superficie de un polígono, para ubicar el nombre de la comuna."""
    superficie = x = y = 0
    for (x1, y1), (x2, y2) in zip(puntos, puntos[1:]):
        cruce = x1 * y2 - x2 * y1
        superficie += cruce
        x += (x1 + x2) * cruce
        y += (y1 + y2) * cruce
    return round(x / (3 * superficie), 1), round(y / (3 * superficie), 1)


def _espacio(puntos, x, y):
    """Ancho libre a la altura del nombre, para escribirlo solo si cabe dentro de la comuna."""
    libre = ANCHO
    for altura in (y - 8, y, y + 8):
        for (x1, y1), (x2, y2) in zip(puntos, puntos[1:]):
            if (y1 > altura) != (y2 > altura):
                libre = min(libre, 2 * abs(x1 + (altura - y1) * (x2 - x1) / (y2 - y1) - x))
    return libre


@lru_cache(maxsize=1)
def mapa_de_comunas():
    """Devuelve el tamaño del dibujo y, por comuna, su trazo, su centro y dónde cabe su nombre."""
    datos = json.loads(RUTA_LIMITES.read_text(encoding="utf-8"))
    contornos = {c["properties"]["comuna"]: c["geometry"]["coordinates"][0] for c in datos["features"]}
    longitudes = [lon for puntos in contornos.values() for lon, _ in puntos]
    latitudes = [lat for puntos in contornos.values() for _, lat in puntos]
    oeste, norte = min(longitudes), max(latitudes)
    # A esta latitud un grado de longitud mide menos que uno de latitud.
    encoge = math.cos(math.radians((norte + min(latitudes)) / 2))
    escala = ANCHO / ((max(longitudes) - oeste) * encoge)

    comunas = {}
    for comuna, puntos in contornos.items():
        plano = [(round((lon - oeste) * encoge * escala, 1), round((norte - lat) * escala, 1)) for lon, lat in puntos]
        x, y = _centro(plano)
        espacio = _espacio(plano, x, y)
        comunas[comuna] = {
            "trazo": "M" + "L".join(f"{a} {b}" for a, b in plano[:-1]) + "Z", "x": x, "y": y,
            "cabe": espacio > len(comuna) * LETRA, "cabe_en_celular": espacio > len(comuna) * LETRA_CELULAR,
        }
    return {"ancho": ANCHO, "alto": round((norte - min(latitudes)) * escala), "comunas": comunas}
