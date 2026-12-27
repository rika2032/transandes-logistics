"""Reclamos de clientes finales, siempre asociados a un pedido real.

Cada pedido tiene su propio "dado" fijo (según su ID), así que repetir el
proceso entrega siempre los mismos reclamos.
"""

import random
from datetime import timedelta

from base_datos import SEMILLA
from calendario import a_fecha, sumar_habiles

PROB_FALLIDO = 0.30
PROB_ATRASADO = 0.18
PROB_SIN_PROBLEMA = 0.004

TIPOS_POR_MOTIVO = {
    "Sin tiempo en ruta": (("Pedido no entregado", 85), ("Mala atención", 15)),
    "Cliente ausente": (("Pedido no entregado", 55), ("Visita no realizada", 45)),
    "Dirección errónea o incompleta": (("Pedido no entregado", 80), ("Seguimiento incorrecto", 20)),
    "Rechazado por cliente": (("Producto equivocado", 60), ("Producto dañado", 30), ("Mala atención", 10)),
    "Producto dañado": (("Producto dañado", 100),),
}
TIPOS_ATRASADO = (("Entrega atrasada", 88), ("Seguimiento incorrecto", 12))
TIPOS_SIN_PROBLEMA = (("Mala atención", 40), ("Bulto faltante", 35), ("Producto dañado", 25))
CANALES = (("WhatsApp", 38), ("Teléfono", 27), ("Correo", 20), ("Sitio web", 15))

# Un reclamo aparece a lo más 3 días hábiles después de la entrega o la falla.
VENTANA_DIAS = 7


def _elegir(dado, opciones):
    return dado.choices([o[0] for o in opciones], [o[1] for o in opciones])[0]


def _reclamo_de(pedido):
    """Devuelve (fecha, tipo, canal) si el pedido genera un reclamo; si no, None."""
    dado = random.Random(f"{SEMILLA}|reclamo|{pedido['id_pedido']}")
    if pedido["estado"] == "Fallido":
        probabilidad = PROB_FALLIDO
        tipos = TIPOS_POR_MOTIVO[pedido["motivo_falla"]]
        evento = pedido["fecha_compromiso"]
    elif pedido["fecha_entrega_real"] > pedido["fecha_compromiso"]:
        probabilidad, tipos = PROB_ATRASADO, TIPOS_ATRASADO
        evento = pedido["fecha_entrega_real"]
    else:
        probabilidad, tipos = PROB_SIN_PROBLEMA, TIPOS_SIN_PROBLEMA
        evento = pedido["fecha_entrega_real"]

    if dado.random() >= probabilidad:
        return None
    demora = dado.choices((0, 1, 2, 3), (40, 35, 15, 10))[0]
    fecha = sumar_habiles(a_fecha(evento), demora)
    return fecha.isoformat(), _elegir(dado, tipos), _elegir(dado, CANALES)


def _estado_al(id_pedido, fecha_reclamo, hoy):
    """Todo reclamo pasa por Abierto, En revisión y Cerrado con el correr de los días."""
    dado = random.Random(f"{SEMILLA}|gestion|{id_pedido}")
    inicio = sumar_habiles(a_fecha(fecha_reclamo), dado.choices((0, 1, 2), (30, 50, 20))[0])
    cierre = sumar_habiles(inicio, dado.randint(1, 7))
    if hoy >= cierre.isoformat():
        return "Cerrado"
    if hoy >= inicio.isoformat():
        return "En revisión"
    return "Abierto"


def generar_reclamos(con, desde, hasta):
    """Agrega los reclamos con fecha entre desde y hasta, ambos inclusive."""
    limite = (a_fecha(desde) - timedelta(days=VENTANA_DIAS)).isoformat()
    pedidos = con.execute(
        """
        SELECT id_pedido, id_cliente, estado, motivo_falla, fecha_compromiso, fecha_entrega_real
        FROM pedidos
        WHERE estado <> 'En ruta'
          AND COALESCE(fecha_entrega_real, fecha_compromiso) BETWEEN ? AND ?
          AND id_pedido NOT IN (SELECT id_pedido FROM reclamos)
        """,
        (limite, hasta),
    ).fetchall()

    nuevos = []
    for p in pedidos:
        r = _reclamo_de(p)
        if r and desde <= r[0] <= hasta:
            nuevos.append((r[0], p["id_pedido"], p["id_cliente"], r[1], r[2]))
    nuevos.sort()

    ultimo = con.execute("SELECT MAX(CAST(SUBSTR(id_reclamo, 2) AS INTEGER)) FROM reclamos").fetchone()[0] or 0
    con.executemany(
        "INSERT INTO reclamos VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (f"R{ultimo + i:05d}", fecha, id_pedido, id_cliente, tipo, canal, _estado_al(id_pedido, fecha, hasta))
            for i, (fecha, id_pedido, id_cliente, tipo, canal) in enumerate(nuevos, 1)
        ],
    )
    return len(nuevos)


def actualizar_estados(con, hoy):
    """Avanza la gestión de los reclamos que siguen sin cerrar."""
    abiertos = con.execute(
        "SELECT id_reclamo, id_pedido, fecha FROM reclamos WHERE estado <> 'Cerrado'"
    ).fetchall()
    con.executemany(
        "UPDATE reclamos SET estado = ? WHERE id_reclamo = ?",
        [(_estado_al(r["id_pedido"], r["fecha"], hoy), r["id_reclamo"]) for r in abiertos],
    )
