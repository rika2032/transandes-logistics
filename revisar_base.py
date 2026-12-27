"""Compara la historia inicial de transandes.db con el Excel, dato por dato."""

import sys

from base_datos import RUTA_BASE, TABLAS, conectar, fecha_del_sistema
from leer_excel import leer_excel

# Cuántas columnas identifican una fila (las primeras de cada tabla).
CLAVES = {"insumos": 2, "horas": 2}
# Datos que pueden cambiar con la operación y por eso no se comparan.
CAMBIAN = {"flota": {"estado"}}
PRACTICANTE = "E118"


def comparar(con, tabla, filas):
    n = CLAVES.get(tabla, 1)
    cursor = con.execute(f"SELECT * FROM {tabla}")
    columnas = [c[0] for c in cursor.description]
    revisar = [i for i, c in enumerate(columnas) if c not in CAMBIAN.get(tabla, ())]
    en_base = {tuple(f)[:n]: tuple(f) for f in cursor}
    distintas = 0
    for fila in filas:
        if tabla == "personal" and fila[0] == PRACTICANTE:
            continue
        otra = en_base.get(fila[:n])
        if otra is None or any(fila[i] != otra[i] for i in revisar):
            distintas += 1
    return distintas


def main():
    if not RUTA_BASE.exists():
        print("Todavía no existe transandes.db. Ejecuta primero: py crear_base.py")
        return 1
    print("Comparando la base con el Excel, espera unos segundos...\n")
    excel = leer_excel()
    con = conectar()
    errores = 0
    print(f"{'Tabla':<12}{'En el Excel':>13}{'En la base':>13}   Resultado")
    print("-" * 58)
    for tabla in TABLAS:
        en_base = con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
        if tabla in excel:
            distintas = comparar(con, tabla, excel[tabla])
            errores += distintas
            resultado = "Igual" if distintas == 0 else f"{distintas} filas distintas"
            print(f"{tabla:<12}{len(excel[tabla]):>13,}{en_base:>13,}   {resultado}".replace(",", "."))
        else:
            print(f"{tabla:<12}{'-':>13}{en_base:>13,}   Tabla nueva".replace(",", "."))
    print("-" * 58)
    print(f"Último día cerrado: {fecha_del_sistema(con)}")
    print("TODO CALZA CON EL EXCEL" if errores == 0 else f"HAY {errores} DIFERENCIAS")
    con.close()
    return 0 if errores == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
