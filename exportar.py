"""Saca datos de la base en .xlsx y .csv.

Los CSV usan punto y coma y coma decimal, como Windows en Chile, para que
Excel y Power BI los abran bien sin configurar nada.
"""

import csv
import io
import os
from datetime import date, time

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from base_datos import RUTA_EXPORTES, TABLAS

ANCHOS = {"detalle": 60, "mensaje": 60, "instruccion": 60, "motivo_falla": 30, "cargo": 34, "area": 26, "estado": 30}


def _para_csv(valor):
    if isinstance(valor, float):
        return str(int(valor)) if valor.is_integer() else str(valor).replace(".", ",")
    # Un texto que parte con estos signos se ejecutaría como fórmula en Excel.
    if isinstance(valor, str) and valor[:1] in ("=", "+", "-", "@"):
        return "'" + valor
    return valor


def escribir_csv(archivo, columnas, filas):
    salida = csv.writer(archivo, delimiter=";", lineterminator="\r\n")
    salida.writerow(columnas)
    for fila in filas:
        salida.writerow([_para_csv(v) for v in fila])


def a_csv(columnas, filas):
    texto = io.StringIO(newline="")
    escribir_csv(texto, columnas, filas)
    return texto.getvalue().encode("utf-8-sig")


def a_xlsx(columnas, filas, hoja):
    """Fechas y horas van como fechas y horas de verdad, listas para fórmulas."""
    libro = Workbook(write_only=True)
    pagina = libro.create_sheet(hoja)
    pagina.freeze_panes = "A2"
    for i, columna in enumerate(columnas, 1):
        pagina.column_dimensions[get_column_letter(i)].width = ANCHOS.get(columna, max(len(columna) + 4, 13))

    titulos = []
    for columna in columnas:
        celda = WriteOnlyCell(pagina, columna)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="0B1F3A")
        titulos.append(celda)
    pagina.append(titulos)

    def convertir(columna, valor):
        if valor is None:
            return None
        if columna.startswith("fecha"):
            celda = WriteOnlyCell(pagina, date.fromisoformat(valor))
            celda.number_format = "dd-mm-yyyy"
            return celda
        if columna.startswith("hora_"):
            celda = WriteOnlyCell(pagina, time.fromisoformat(valor))
            celda.number_format = "hh:mm"
            return celda
        if isinstance(valor, str) and valor.startswith("="):
            celda = WriteOnlyCell(pagina, valor)
            celda.data_type = "s"
            return celda
        return valor

    total = 1
    for fila in filas:
        pagina.append([convertir(c, v) for c, v in zip(columnas, fila)])
        total += 1
    pagina.auto_filter.ref = f"A1:{get_column_letter(len(columnas))}{total}"
    salida = io.BytesIO()
    libro.save(salida)
    salida.seek(0)
    return salida


def actualizar_exportes(con, carpeta=RUTA_EXPORTES):
    """Deja un CSV por tabla. Devuelve los que no se pudieron reemplazar por estar abiertos."""
    carpeta.mkdir(exist_ok=True)
    ocupados = []
    for tabla in TABLAS:
        destino = carpeta / f"{tabla}.csv"
        temporal = carpeta / f"{tabla}.csv.tmp"
        cursor = con.execute(f"SELECT * FROM {tabla}")
        with open(temporal, "w", encoding="utf-8-sig", newline="") as archivo:
            escribir_csv(archivo, [c[0] for c in cursor.description], cursor)
        try:
            os.replace(temporal, destino)
        except PermissionError:
            temporal.unlink(missing_ok=True)
            ocupados.append(destino.name)
    return ocupados
