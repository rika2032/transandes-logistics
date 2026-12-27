"""Crea transandes.db a partir del Excel base.

Uso:  py crear_base.py              crea la base si todavía no existe
      py crear_base.py --reiniciar  vuelve la empresa al 14-nov-2026 (guarda un respaldo)
"""

import sqlite3
import sys
from datetime import datetime

from base_datos import ESQUEMA, RUTA_BASE, conectar, fecha_del_sistema, sincronizar_encargos
from exportar import actualizar_exportes
from leer_excel import leer_excel
from reclamos import generar_reclamos

# El Excel trae vacante el puesto del practicante; lo ocupa Jesús.
PRACTICANTE = ("Jesús", "Practicante Analista de Datos", "2026-11-16", "E118")


def crear(ruta=RUTA_BASE):
    temporal = ruta.with_name(ruta.name + ".nueva")
    temporal.unlink(missing_ok=True)
    datos = leer_excel()

    con = conectar(temporal)
    try:
        with con:
            con.executescript(ESQUEMA)
            for tabla, filas in datos.items():
                espacios = ", ".join("?" * len(filas[0]))
                con.executemany(f"INSERT INTO {tabla} VALUES ({espacios})", filas)
            con.execute(
                "UPDATE personal SET nombre = ?, cargo = ?, fecha_ingreso = ? WHERE id_empleado = ?",
                PRACTICANTE,
            )
            primer_dia = con.execute("SELECT MIN(fecha_pedido) FROM pedidos").fetchone()[0]
            generar_reclamos(con, primer_dia, fecha_del_sistema(con))
            sincronizar_encargos(con)
        actualizar_exportes(con)
    finally:
        con.close()
    temporal.replace(ruta)


def respaldar(ruta=RUTA_BASE):
    destino = ruta.with_name(f"transandes_respaldo_{datetime.now():%Y%m%d_%H%M%S}.db")
    origen, copia = sqlite3.connect(ruta), sqlite3.connect(destino)
    origen.backup(copia)
    copia.close()
    origen.close()
    return destino.name


def main():
    if RUTA_BASE.exists():
        if "--reiniciar" not in sys.argv:
            print("La base transandes.db ya existe. No se cambió nada.")
            print("Para volver al inicio usa: py crear_base.py --reiniciar")
            return
        print(f"Respaldo guardado en {respaldar()}")
    print("Cargando el Excel, espera unos segundos...")
    try:
        crear()
    except PermissionError:
        print("transandes.db está abierta en otro programa. Cierra TransAndes y DB Browser, e intenta de nuevo.")
        return
    print("Listo: se creó transandes.db")


if __name__ == "__main__":
    main()
