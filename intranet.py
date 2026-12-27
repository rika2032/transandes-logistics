"""Intranet de TransAndes: consulta de registros, cierre del día y encargos."""

import json
import math
import secrets
import sqlite3
import threading
from io import BytesIO

from flask import (
    Blueprint, abort, flash, redirect, render_template, request, send_file, send_from_directory, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from base_datos import (
    RUTA_ENTREGABLES, RUTA_PRIVADA, dia_en_curso, fecha_del_sistema, sincronizar_encargos,
)
from calendario import fecha_en_palabras
from calibracion import Calibracion
from exportar import a_csv, a_xlsx, actualizar_exportes
from modulos import MODULOS, POR_PAGINA, Consulta, miles, titulo_columna, valor_en_pantalla
from simular_dia import cerrar_dia, resumen_del_dia
from sitio import base

intranet = Blueprint("intranet", __name__, url_prefix="/intranet")

USUARIO = "jesus"
PERFIL = {"nombre": "Jesús", "cargo": "Practicante Analista de Datos", "area": "Planificación y Control"}
RUTA_USUARIO = RUTA_PRIVADA / "usuario.json"
LARGO_CLAVE = 8
EXTENSIONES = {"xlsx", "xls", "csv", "pptx", "ppt", "pdf", "docx", "png", "jpg", "jpeg", "pbix", "zip", "sql"}
SEPARADOR = " | "  # un encargo puede llevar varios archivos

for _filtro in (miles, titulo_columna, valor_en_pantalla):
    intranet.add_app_template_filter(_filtro)

_cierre = threading.Lock()
_calibracion = None


def clave_de_sesion():
    """Clave interna que protege la sesión. Se crea una sola vez."""
    ruta = RUTA_PRIVADA / "sesion.key"
    if not ruta.exists():
        RUTA_PRIVADA.mkdir(exist_ok=True)
        ruta.write_text(secrets.token_hex(32), encoding="ascii")
    return ruta.read_text(encoding="ascii")


# --- Acceso ---------------------------------------------------------------
@intranet.before_request
def exigir_acceso():
    if request.endpoint != "intranet.entrar" and session.get("usuario") != USUARIO:
        return redirect(url_for("intranet.entrar"))


@intranet.after_request
def no_guardar_copia(respuesta):
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@intranet.context_processor
def datos_comunes():
    if session.get("usuario") != USUARIO:
        return {}
    return {
        "perfil": PERFIL,
        "modulos": MODULOS,
        "hoy": dia_en_curso(base()),
        "pendientes": base().execute("SELECT COUNT(*) FROM encargos WHERE estado = 'Pendiente'").fetchone()[0],
    }


@intranet.route("/entrar", methods=["GET", "POST"])
def entrar():
    """La primera vez se crea la clave; después se pide."""
    if session.get("usuario") == USUARIO:
        return redirect(url_for("intranet.inicio"))
    primera_vez = not RUTA_USUARIO.exists()
    error = None
    if request.method == "POST":
        usuario = request.form.get("usuario", "").strip().lower()
        clave = request.form.get("clave", "")
        if primera_vez:
            if usuario != USUARIO:
                error = f"El usuario de esta intranet es {USUARIO}."
            elif len(clave) < LARGO_CLAVE:
                error = f"Usa al menos {LARGO_CLAVE} caracteres."
            elif clave != request.form.get("repetir", ""):
                error = "Las dos claves no son iguales."
            else:
                RUTA_USUARIO.write_text(json.dumps({"clave": generate_password_hash(clave)}), encoding="ascii")
        elif usuario != USUARIO or not check_password_hash(json.loads(RUTA_USUARIO.read_text())["clave"], clave):
            error = "El usuario o la clave no son correctos."
        if error is None:
            session.clear()
            session["usuario"] = USUARIO
            return redirect(url_for("intranet.inicio"))
    return render_template(
        "intranet/entrar.html", primera_vez=primera_vez, error=error, largo=LARGO_CLAVE
    ), (400 if error else 200)


@intranet.post("/salir")
def salir():
    session.clear()
    return redirect(url_for("intranet.entrar"))


# --- Inicio y cierre del día ------------------------------------------------
@intranet.get("/")
def inicio():
    con = base()
    try:
        with con:
            sincronizar_encargos(con)
    except ValueError:
        pass  # la Bandeja del jefe explica el problema
    return render_template(
        "intranet/inicio.html",
        resumen=resumen_del_dia(con, fecha_del_sistema(con)),
        encargos=con.execute("SELECT * FROM encargos WHERE estado = 'Pendiente' ORDER BY fecha, id_encargo").fetchall(),
    )


@intranet.post("/cerrar-dia")
def cerrar():
    global _calibracion
    con = base()
    with _cierre:
        dia = dia_en_curso(con)
        # El formulario dice qué día se quiso cerrar: un doble clic no cierra dos.
        if request.form.get("dia") != dia:
            flash("Ese día ya estaba cerrado. No se cambió nada.", "error")
            return redirect(url_for("intranet.inicio"))
        try:
            _calibracion = _calibracion or Calibracion(con)
            cerrar_dia(con, _calibracion)
        except sqlite3.Error:
            flash("La base está ocupada por otro programa, por ejemplo DB Browser. "
                  "Ciérralo e intenta de nuevo. El día sigue abierto.", "error")
            return redirect(url_for("intranet.inicio"))
        ocupados = actualizar_exportes(con)
    flash(f"Cerraste el {fecha_en_palabras(dia)}.", "ok")
    if ocupados:
        flash(f"No se actualizaron estos archivos de exportes porque están abiertos: {', '.join(ocupados)}. "
              "Ciérralos; se pondrán al día con el próximo cierre.", "error")
    return redirect(url_for("intranet.inicio"))


# --- Bandeja del jefe -------------------------------------------------------
def _encargo(id_encargo):
    encargo = base().execute("SELECT * FROM encargos WHERE id_encargo = ?", (id_encargo,)).fetchone()
    return encargo or abort(404)


def _archivos(encargo):
    return encargo["archivo_entregable"].split(SEPARADOR) if encargo["archivo_entregable"] else []


def _carpeta(id_encargo):
    return RUTA_ENTREGABLES / f"encargo_{id_encargo:02d}"


@intranet.get("/encargos")
def encargos():
    con = base()
    problema = None
    try:
        with con:
            sincronizar_encargos(con)
    except ValueError as error:
        problema = str(error)
    filas = con.execute("SELECT * FROM encargos ORDER BY estado = 'Entregado', fecha DESC, id_encargo DESC").fetchall()
    return render_template(
        "intranet/encargos.html", problema=problema, extensiones=sorted(EXTENSIONES),
        encargos=[(e, _archivos(e)) for e in filas],
    )


@intranet.post("/encargos/<int:id_encargo>/entregar")
def entregar(id_encargo):
    encargo = _encargo(id_encargo)
    subidos = [a for a in request.files.getlist("archivos") if a.filename]
    malos = [a.filename for a in subidos if a.filename.rpartition(".")[2].lower() not in EXTENSIONES]
    if malos:
        flash(f"No se puede adjuntar {', '.join(malos)}. Usa Excel, PowerPoint, PDF, Word, CSV, imagen o ZIP.", "error")
        return redirect(url_for("intranet.encargos"))

    nombres = _archivos(encargo)
    carpeta = _carpeta(id_encargo)
    for archivo in subidos:
        extension = archivo.filename.rpartition(".")[2].lower()
        nombre = (secure_filename(archivo.filename.rpartition(".")[0]) or "entregable")[:80]
        destino, version = carpeta / f"{nombre}.{extension}", 2
        while destino.exists():
            destino, version = carpeta / f"{nombre}_v{version}.{extension}", version + 1
        carpeta.mkdir(parents=True, exist_ok=True)
        archivo.save(destino)
        nombres.append(destino.name)
    with base() as con:
        con.execute(
            "UPDATE encargos SET estado = 'Entregado', fecha_entrega = ?, archivo_entregable = ? WHERE id_encargo = ?",
            (dia_en_curso(con), SEPARADOR.join(nombres) or None, id_encargo),
        )
    flash(f"Encargo #{id_encargo} entregado.", "ok")
    return redirect(url_for("intranet.encargos"))


@intranet.post("/encargos/<int:id_encargo>/reabrir")
def reabrir(id_encargo):
    _encargo(id_encargo)
    with base() as con:
        con.execute("UPDATE encargos SET estado = 'Pendiente', fecha_entrega = NULL WHERE id_encargo = ?", (id_encargo,))
    flash(f"Encargo #{id_encargo} vuelve a estar pendiente. Tus archivos se mantienen.", "ok")
    return redirect(url_for("intranet.encargos"))


@intranet.get("/encargos/<int:id_encargo>/archivos/<nombre>")
def descargar(id_encargo, nombre):
    if nombre not in _archivos(_encargo(id_encargo)):
        abort(404)
    return send_from_directory(_carpeta(id_encargo), nombre, as_attachment=True)


# --- Módulos de consulta ----------------------------------------------------
@intranet.get("/<nombre>")
def modulo(nombre):
    if nombre not in MODULOS:
        abort(404)
    consulta = Consulta(base(), nombre, request.args)
    total = consulta.total()
    paginas = max(math.ceil(total / POR_PAGINA), 1)
    numero = min(max(request.args.get("pagina", 1, type=int), 1), paginas)
    columnas, filas = consulta.pagina(numero)
    return render_template(
        "intranet/modulo.html", consulta=consulta, total=total, columnas=columnas, filas=filas.fetchall(),
        opciones=consulta.opciones(), pagina=numero, paginas=paginas, por_pagina=POR_PAGINA,
    )


@intranet.get("/<nombre>/exportar.<formato>")
def exportar(nombre, formato):
    if nombre not in MODULOS or formato not in ("xlsx", "csv"):
        abort(404)
    consulta = Consulta(base(), nombre, request.args)
    columnas, filas = consulta.todo()
    if formato == "xlsx":
        contenido = a_xlsx(columnas, filas, MODULOS[nombre]["titulo"])
    else:
        contenido = BytesIO(a_csv(columnas, filas))
    return send_file(contenido, as_attachment=True, download_name=f"{consulta.nombre_archivo()}.{formato}")
