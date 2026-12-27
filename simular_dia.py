"""Cierra el siguiente día de operación de TransAndes.

Uso:  py simular_dia.py             cierra un día
      py simular_dia.py --dias 30   cierra 30 días seguidos
"""

import argparse
import random
import sqlite3
import sys

from base_datos import RUTA_BASE, SEMILLA, conectar, fecha_del_sistema
from calendario import DIAS, MESES, a_fecha, siguiente_habil, sumar_habiles
from calibracion import Calibracion
from exportar import actualizar_exportes
from reclamos import actualizar_estados, generar_reclamos
from temporada import crecimiento, temporada

# Eventos ocasionales: probabilidad por día y cuánto dificultan las entregas.
PROB_LLUVIA = (0.01, 0.01, 0.02, 0.06, 0.12, 0.18, 0.17, 0.14, 0.08, 0.05, 0.03, 0.01)
PROB_AUSENTISMO = 0.025
PROB_PANNE = 0.07
PROB_REPARADO = 0.12
PROB_PROVEEDOR_ATRASADO = 0.08
MAX_EN_MANTENCION = 5
EFECTOS = {"Lluvia": (1.15, 1.9), "Ausentismo": (1.10, 1.5)}  # (fallas, atrasos)
AUSENTISMO = {"Bodega": (4, 7), "Transporte": (7, 12)}


def dado_de(*partes):
    return random.Random("|".join((SEMILLA, *map(str, partes))))


def fecha_corta(dia):
    return f"{dia.day:02d}-{MESES[dia.month - 1][:3]}"


def fecha_larga(dia):
    return f"{DIAS[dia.weekday()]} {fecha_corta(dia)}-{dia.year}"


def _anotar(con, dia, tipo, detalle):
    con.execute("INSERT INTO novedades (fecha, tipo, detalle) VALUES (?, ?, ?)", (dia.isoformat(), tipo, detalle))


def _mover_flota(con, dia, dado):
    """Vehículos que vuelven del taller y vehículos que fallan."""
    flota = con.execute("SELECT * FROM flota ORDER BY id_vehiculo").fetchall()
    en_taller = [v for v in flota if v["estado"] != "Operativo"]
    operativos = [v for v in flota if v["estado"] == "Operativo"]
    for v in en_taller:
        if dado.random() < PROB_REPARADO:
            con.execute("UPDATE flota SET estado = 'Operativo' WHERE id_vehiculo = ?", (v["id_vehiculo"],))
            _anotar(con, dia, "Flota", f"El vehículo {v['id_vehiculo']} sale de mantención y vuelve a operar")
    if dado.random() < PROB_PANNE and len(en_taller) < MAX_EN_MANTENCION:
        v = dado.choices(operativos, [max(dia.year - x["anio"], 1) for x in operativos])[0]
        companeros = [x for x in operativos if x["zona_asignada"] == v["zona_asignada"]]
        if len(companeros) > 2:
            con.execute(
                "UPDATE flota SET estado = ? WHERE id_vehiculo = ?",
                (f"En mantención (desde {fecha_corta(dia)})", v["id_vehiculo"]),
            )
            _anotar(con, dia, "Flota", f"El vehículo {v['id_vehiculo']} queda en panne y entra a mantención")


def _crear_pedidos(con, dia, dado, cal):
    esperado = cal.normal[dia.weekday()] * temporada(dia) * crecimiento(dia)
    cantidad = max(round(esperado * dado.gauss(1, cal.variacion)), 1)
    sla = {r["id_cliente"]: r["sla_horas"] // 24 for r in con.execute("SELECT * FROM clientes")}
    zona = {r["comuna"]: r["zona"] for r in con.execute("SELECT * FROM comunas")}
    vehiculos = {}
    for v in con.execute("SELECT * FROM flota WHERE estado = 'Operativo' ORDER BY id_vehiculo"):
        vehiculos.setdefault(v["zona_asignada"], []).append((v["id_vehiculo"], v["id_conductor"]))
    ultimo = con.execute("SELECT MAX(CAST(SUBSTR(id_pedido, 2) AS INTEGER)) FROM pedidos").fetchone()[0]

    codigos, pesos = zip(*sorted(cal.clientes.items()))
    filas = []
    for i, cliente in enumerate(dado.choices(codigos, pesos, k=cantidad), 1):
        comuna, bultos, peso = dado.choice(cal.envios[cliente])
        vehiculo, conductor = dado.choice(vehiculos[zona[comuna]])
        compromiso = sumar_habiles(dia, sla[cliente]).isoformat()
        filas.append((
            f"P{ultimo + i:06d}", dia.isoformat(), cliente, comuna, bultos, peso,
            vehiculo, conductor, compromiso, None, None, "En ruta", None, 0,
        ))
    con.executemany(f"INSERT INTO pedidos VALUES ({', '.join('?' * 14)})", filas)
    return cantidad


def _dia_de_llegada(cal, insumo, pedido):
    """Un proveedor demora lo de siempre, salvo que se atrase."""
    dado = dado_de("compra", insumo, pedido)
    plazo = dado.choice(cal.plazos)
    if dado.random() < PROB_PROVEEDOR_ATRASADO:
        plazo += dado.randint(2, 4)
    return sumar_habiles(a_fecha(pedido), plazo)


def _compra_pendiente(con, insumo):
    """Fecha en que se pidió el insumo que todavía no llega, o None."""
    return con.execute(
        """
        SELECT MIN(fecha) FROM insumos
        WHERE insumo = :i AND stock_final < punto_reorden
          AND fecha >= COALESCE((SELECT MAX(fecha) FROM insumos WHERE insumo = :i AND recepcion > 0), '')
        """,
        {"i": insumo},
    ).fetchone()[0]


def _mover_insumos(con, dia, dado, cal, pedidos):
    falta = False
    for insumo, datos in cal.insumos.items():
        anterior = con.execute(
            "SELECT * FROM insumos WHERE insumo = ? ORDER BY fecha DESC LIMIT 1", (insumo,)
        ).fetchone()
        pendiente = _compra_pendiente(con, insumo)
        recepcion = datos["lote"] if pendiente and dia >= _dia_de_llegada(cal, insumo, pendiente) else 0
        disponible = anterior["stock_final"] + recepcion
        necesario = max(round(pedidos * dado.gauss(datos["uso"], datos["variacion"])), 1)
        consumo = min(necesario, disponible)
        faltante = necesario - consumo
        con.execute(
            "INSERT INTO insumos VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (dia.isoformat(), insumo, anterior["stock_final"], recepcion, consumo,
             disponible - consumo, anterior["punto_reorden"], faltante),
        )
        if faltante:
            falta = True
            _anotar(con, dia, "Insumos", f"Stock insuficiente de {insumo}")
    return falta


def _registrar_horas(con, dia, dado, cal, pedidos, falta_insumo, ausentismo):
    for area, h in cal.horas.items():
        ausentes = dado.randint(*AUSENTISMO[area]) if ausentismo == area else dado.choice(h["ausentes"])
        volumen = pedidos / crecimiento(dia)
        extra = h["corte"] + h["pendiente"] * volumen
        if extra > 0:
            extra += dado.gauss(0, h["variacion"]) + (h["por_quiebre"] if falta_insumo else 0)
        if ausentismo == area:
            extra = max(extra, 0) + ausentes * 4
        con.execute(
            "INSERT INTO horas VALUES (?, ?, ?, ?, ?, ?)",
            (dia.isoformat(), area, h["dotacion"], ausentes, (h["dotacion"] - ausentes) * 8, max(round(extra), 0)),
        )


def _condiciones(con, cal, fecha):
    """Cómo fue el día en que salió un pedido."""
    dia = a_fecha(fecha)
    pedidos = con.execute("SELECT COUNT(*) FROM pedidos WHERE fecha_pedido = ?", (fecha,)).fetchone()[0]
    quiebre = con.execute("SELECT 1 FROM insumos WHERE fecha = ? AND faltante > 0", (fecha,)).fetchone()
    falla = atraso = 1.0
    for (tipo,) in con.execute("SELECT DISTINCT tipo FROM novedades WHERE fecha = ?", (fecha,)):
        f, a = EFECTOS.get(tipo, (1.0, 1.0))
        falla, atraso = falla * f, atraso * a
    return {
        "dia": dia,
        "carga": pedidos / (cal.normal[dia.weekday()] * crecimiento(dia)),
        "quiebre": quiebre is not None,
        "falla": falla,
        "atraso": atraso,
    }


def _resultado(cal, p, dia_pedido):
    """Qué pasa con un pedido y cuándo. El dado depende solo de su ID."""
    dado = dado_de("pedido", p["id_pedido"])
    antiguedad = (dia_pedido["dia"] - a_fecha(p["fecha_ingreso"])).days
    datos = (p["zona"], p["id_cliente"], dia_pedido["dia"].weekday(), p["anio"], antiguedad,
             dia_pedido["carga"], dia_pedido["quiebre"])
    if dado.random() < cal.probabilidad(cal.falla, *datos) * dia_pedido["falla"]:
        motivo, intentos = dado.choice(cal.fallas[p["id_cliente"]])
        return p["fecha_compromiso"], ("Fallido", None, None, motivo, intentos)
    entrega, intentos = p["fecha_compromiso"], 1
    if dado.random() < cal.probabilidad(cal.atraso, *datos) * dia_pedido["atraso"]:
        dias, intentos = dado.choice(cal.atrasos)
        entrega = sumar_habiles(a_fecha(entrega), dias).isoformat()
    return entrega, ("Entregado", entrega, dado.choice(cal.horarios[p["zona"]]), None, intentos)


def _entregar(con, dia, cal):
    """Cierra los pedidos en ruta cuyo resultado se conoce hoy."""
    en_ruta = con.execute(
        """
        SELECT p.id_pedido, p.id_cliente, p.fecha_pedido, p.fecha_compromiso, c.zona, f.anio, e.fecha_ingreso
        FROM pedidos p
        JOIN comunas c ON c.comuna = p.comuna
        JOIN flota f ON f.id_vehiculo = p.id_vehiculo
        JOIN personal e ON e.id_empleado = p.id_conductor
        WHERE p.estado = 'En ruta' AND p.fecha_compromiso <= ?
        """,
        (dia.isoformat(),),
    ).fetchall()
    dias = {f: _condiciones(con, cal, f) for f in {p["fecha_pedido"] for p in en_ruta}}
    cerrados = []
    for p in en_ruta:
        fecha, resultado = _resultado(cal, p, dias[p["fecha_pedido"]])
        if fecha <= dia.isoformat():
            cerrados.append((*resultado, p["id_pedido"]))
    con.executemany(
        """
        UPDATE pedidos SET estado = ?, fecha_entrega_real = ?, hora_entrega = ?, motivo_falla = ?, intentos = ?
        WHERE id_pedido = ?
        """,
        cerrados,
    )


def cerrar_dia(con, cal=None):
    """Simula el siguiente día hábil. Si algo falla, la base queda como estaba."""
    cal = cal or Calibracion(con)
    dia = siguiente_habil(a_fecha(fecha_del_sistema(con)))
    hoy = dia.isoformat()
    dado = dado_de("dia", hoy)
    with con:
        if dado.random() < PROB_LLUVIA[dia.month - 1]:
            _anotar(con, dia, "Lluvia", "Día de lluvia en la Región Metropolitana")
        ausentismo = dado.choice(sorted(AUSENTISMO)) if dado.random() < PROB_AUSENTISMO else None
        if ausentismo:
            _anotar(con, dia, "Ausentismo", f"Ausentismo alto en {ausentismo}")
        _mover_flota(con, dia, dado)
        pedidos = _crear_pedidos(con, dia, dado, cal)
        falta_insumo = _mover_insumos(con, dia, dado, cal, pedidos)
        _registrar_horas(con, dia, dado, cal, pedidos, falta_insumo, ausentismo)
        _entregar(con, dia, cal)
        actualizar_estados(con, hoy)
        generar_reclamos(con, hoy, hoy)
    return resumen_del_dia(con, hoy)


def resumen_del_dia(con, fecha):
    """Totales simples de un día. Los indicadores son trabajo del analista."""

    def contar(tabla, condicion, *datos):
        return con.execute(f"SELECT COUNT(*) FROM {tabla} WHERE {condicion}", datos).fetchone()[0]

    return {
        "fecha": fecha,
        "nombre": fecha_larga(a_fecha(fecha)),
        "pedidos": contar("pedidos", "fecha_pedido = ?", fecha),
        "entregados": contar("pedidos", "fecha_entrega_real = ?", fecha),
        "fallidos": contar("pedidos", "estado = 'Fallido' AND fecha_compromiso = ?", fecha),
        "en_ruta": contar("pedidos", "estado = 'En ruta'"),
        "reclamos": contar("reclamos", "fecha = ?", fecha),
        "novedades": [r[0] for r in con.execute("SELECT detalle FROM novedades WHERE fecha = ?", (fecha,))],
    }


def _leer_dias():
    lector = argparse.ArgumentParser(description="Cierra días de operación de TransAndes.")
    lector.add_argument("--dias", type=int, default=1, help="cuántos días cerrar (1 a 366)")
    dias = lector.parse_args().dias
    if not 1 <= dias <= 366:
        lector.error("--dias debe ser un número entre 1 y 366")
    return dias


def main():
    dias = _leer_dias()
    if not RUTA_BASE.exists():
        print("Todavía no existe transandes.db. Ejecuta primero: py crear_base.py")
        return 1
    con = conectar()
    try:
        cal = Calibracion(con)
        for _ in range(dias):
            r = cerrar_dia(con, cal)
            texto = (
                f"{r['nombre']:<22} nuevos {r['pedidos']:>5,} | entregados {r['entregados']:>5,} | "
                f"fallidos {r['fallidos']:>4,} | en ruta {r['en_ruta']:>5,} | reclamos {r['reclamos']:>3,}"
            )
            print(texto.replace(",", "."))
            for novedad in r["novedades"]:
                print(f"{'':<22} * {novedad}")
        ocupados = actualizar_exportes(con)
        if ocupados:
            print(f"No se actualizaron estos archivos de exportes porque están abiertos: {', '.join(ocupados)}.")
            print("Ciérralos; se pondrán al día con el próximo cierre.")
    except sqlite3.OperationalError as error:
        if "locked" not in str(error):
            raise
        print("La base está ocupada por otro programa. Ciérralo (por ejemplo, DB Browser) e intenta de nuevo.")
        return 1
    finally:
        con.close()
    print("Listo." if dias == 1 else f"Listo: se cerraron {dias} días.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
