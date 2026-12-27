"""Sitio web público de TransAndes."""

import re

from flask import Blueprint, g, redirect, render_template, request, url_for

from base_datos import conectar, dia_en_curso, fecha_del_sistema
from calendario import DIAS, a_fecha, sumar_habiles
from mapa import mapa_de_comunas

sitio = Blueprint("sitio", __name__)

# Comunas que se muestran en la línea de ruta de la portada.
PARADAS = ("Maipú", "Santiago", "Providencia", "Las Condes", "Lampa", "Puente Alto", "Buin")

CAMPOS_CONTACTO = {"nombre": 100, "empresa": 100, "correo": 120, "telefono": 30, "mensaje": 2000}
OBLIGATORIOS = {
    "nombre": "Escribe tu nombre.",
    "correo": "Escribe tu correo para poder responderte.",
    "mensaje": "Cuéntanos qué necesitas.",
}


def base():
    if "con" not in g:
        g.con = conectar()
    return g.con


@sitio.get("/")
def inicio():
    comunas = {r["comuna"]: r["km_desde_cd"] for r in base().execute("SELECT * FROM comunas")}
    return render_template(
        "sitio/inicio.html",
        paradas=[(c, comunas[c]) for c in PARADAS if c in comunas],
        km_max=max(comunas.values()),
        total_comunas=len(comunas),
        clientes=base().execute("SELECT cliente, rubro FROM clientes ORDER BY id_cliente").fetchall(),
    )


@sitio.get("/quienes-somos")
def quienes_somos():
    return render_template(
        "sitio/quienes_somos.html",
        areas=base().execute(
            "SELECT area, COUNT(*) AS personas FROM personal GROUP BY area ORDER BY personas DESC, area"
        ).fetchall(),
        gerencia=base().execute(
            "SELECT nombre, cargo FROM personal WHERE area = 'Gerencia' ORDER BY id_empleado"
        ).fetchall(),
        vehiculos=base().execute("SELECT COUNT(*) FROM flota").fetchone()[0],
    )


def plazos_por_dia():
    """Para cada día de recepción, el día de llegada con el servicio de 24 y de 48 horas."""
    lunes = a_fecha("2026-11-16")
    plazos = []
    for i in range(6):
        recibido = sumar_habiles(lunes, i)
        plazos.append([DIAS[d.weekday()] for d in (recibido, sumar_habiles(recibido, 1), sumar_habiles(recibido, 2))])
    return plazos


@sitio.get("/servicios")
def servicios():
    return render_template(
        "sitio/servicios.html",
        plazos=plazos_por_dia(),
        flota=base().execute(
            """
            SELECT tipo, COUNT(*) AS cantidad, MAX(capacidad_kg) AS kg, MAX(capacidad_bultos) AS bultos
            FROM flota GROUP BY tipo ORDER BY kg
            """
        ).fetchall(),
    )


@sitio.get("/cobertura")
def cobertura():
    zonas = {}
    filas = base().execute("SELECT * FROM comunas ORDER BY km_desde_cd, comuna").fetchall()
    for r in filas:
        zonas.setdefault(r["zona"], []).append(r)
    return render_template(
        "sitio/cobertura.html", zonas=zonas, total=len(filas), km_max=max(r["km_desde_cd"] for r in filas)
    )


@sitio.get("/clientes")
def clientes():
    return render_template(
        "sitio/clientes.html",
        clientes=base().execute("SELECT cliente, rubro, sla_horas FROM clientes ORDER BY id_cliente").fetchall(),
    )


@sitio.route("/contacto", methods=["GET", "POST"])
def contacto():
    datos, errores = {}, {}
    if request.method == "POST":
        datos = {c: request.form.get(c, "").strip() for c in CAMPOS_CONTACTO}
        errores = {c: aviso for c, aviso in OBLIGATORIOS.items() if not datos[c]}
        if datos["correo"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", datos["correo"]):
            errores["correo"] = "Revisa el correo. Debe ser como nombre@empresa.cl."
        for campo, maximo in CAMPOS_CONTACTO.items():
            if len(datos[campo]) > maximo:
                errores[campo] = f"Usa {maximo} caracteres como máximo."
        if not errores:
            with base() as con:
                con.execute(
                    """
                    INSERT INTO contactos (fecha, nombre, empresa, correo, telefono, mensaje)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (dia_en_curso(con), datos["nombre"], datos["empresa"] or None,
                     datos["correo"], datos["telefono"] or None, datos["mensaje"]),
                )
            return redirect(url_for("sitio.contacto", enviado=1))
    return render_template(
        "sitio/contacto.html", datos=datos, errores=errores, maximos=CAMPOS_CONTACTO,
        enviado=request.args.get("enviado") == "1" and not errores,
    ), (400 if errores else 200)


def _normalizar_id(texto):
    """Acepta P000123, p123 o 123 y devuelve P000123."""
    partes = re.fullmatch(r"P?0*(\d{1,7})", re.sub(r"\s", "", texto).upper())
    return f"P{int(partes[1]):06d}" if partes else None


def _para_publico(p, hoy):
    """Un cliente no puede ver hoy una entrega que ocurre mañana."""
    conocido = p["fecha_compromiso"] if p["estado"] == "Fallido" else p["fecha_entrega_real"]
    estado = p["estado"] if conocido and conocido <= hoy else "En ruta"
    return {
        "id": p["id_pedido"],
        "estado": estado,
        "comuna": p["comuna"],
        "recibido": p["fecha_pedido"],
        "compromiso": p["fecha_compromiso"],
        "entrega": p["fecha_entrega_real"] if estado == "Entregado" else None,
    }


@sitio.get("/seguimiento")
def seguimiento():
    texto = request.args.get("pedido", "").strip()[:20]
    pedido, error = None, None
    if texto:
        codigo = _normalizar_id(texto)
        if codigo is None:
            error = "Ese número no tiene el formato de un pedido. Debe ser como P000123."
        else:
            fila = base().execute("SELECT * FROM pedidos WHERE id_pedido = ?", (codigo,)).fetchone()
            if fila:
                pedido = _para_publico(fila, fecha_del_sistema(base()))
            else:
                error = f"No encontramos el pedido {codigo}. Revisa el número en el correo de tu tienda."
    return render_template(
        "sitio/seguimiento.html", texto=texto, pedido=pedido, error=error,
        km={r["comuna"]: r["km_desde_cd"] for r in base().execute("SELECT comuna, km_desde_cd FROM comunas")},
        mapa=mapa_de_comunas(), plazos=plazos_por_dia(),
    )
