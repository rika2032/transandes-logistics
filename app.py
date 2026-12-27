"""Enciende TransAndes en este computador: http://127.0.0.1:5000

Uso:  py app.py                 enciende la empresa
      py app.py --abrir         además abre el navegador
      py app.py --puerto 5001   usa otro puerto
"""

import argparse
import sys
import threading
import urllib.request
import webbrowser

from flask import Flask, abort, g, render_template, request
from waitress import serve

import base_datos
from calendario import fecha_en_palabras
from exportar import actualizar_exportes
from intranet import clave_de_sesion, intranet
from sitio import sitio


def crear_app():
    app = Flask(__name__)
    app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"]
    app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # tamaño máximo de un entregable
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.secret_key = clave_de_sesion()
    app.register_blueprint(sitio)
    app.register_blueprint(intranet)
    app.add_template_filter(fecha_en_palabras, "fecha_en_palabras")

    @app.before_request
    def solo_formularios_propios():
        if request.method == "POST" and request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            abort(403)

    @app.after_request
    def guardar_letra(respuesta):
        """La letra no cambia: el navegador la guarda un mes en vez de preguntar por ella en cada página."""
        if request.path.endswith(".woff2") and respuesta.status_code < 400:
            respuesta.cache_control.no_cache = None
            respuesta.cache_control.max_age = 30 * 24 * 3600
        return respuesta

    @app.teardown_appcontext
    def cerrar_base(_error):
        con = g.pop("con", None)
        if con is not None:
            con.close()

    @app.errorhandler(404)
    def no_encontrada(_error):
        return render_template("sitio/no_encontrada.html"), 404

    return app


def _ya_encendida(direccion):
    try:
        with urllib.request.urlopen(direccion, timeout=2) as respuesta:
            return "TransAndes" in respuesta.read().decode("utf-8", "ignore")
    except OSError:
        return False


def main():
    lector = argparse.ArgumentParser(description="Enciende TransAndes en este computador.")
    lector.add_argument("--puerto", type=int, default=5000)
    lector.add_argument("--abrir", action="store_true", help="abre el navegador")
    opciones = lector.parse_args()
    direccion = f"http://127.0.0.1:{opciones.puerto}"

    if not base_datos.RUTA_BASE.exists():
        print("Todavía no existe transandes.db. Ejecuta primero: py crear_base.py")
        return 1
    if _ya_encendida(direccion):
        print(f"TransAndes ya está encendida en {direccion}")
        if opciones.abrir:
            webbrowser.open(direccion)
        return 0

    if not base_datos.RUTA_EXPORTES.exists():
        con = base_datos.conectar()
        actualizar_exportes(con)
        con.close()
    print(f"TransAndes está encendida en {direccion}")
    print(f"Intranet: {direccion}/intranet")
    print("Para apagarla, cierra esta ventana.", flush=True)
    if opciones.abrir:
        threading.Timer(1, webbrowser.open, [direccion]).start()
    try:
        serve(crear_app(), host="127.0.0.1", port=opciones.puerto, threads=4)
    except OSError:
        print(f"Otro programa está usando el puerto {opciones.puerto}. Prueba con: py app.py --puerto 5001")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
