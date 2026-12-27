"""Aprende de la historia del Excel cómo se comporta la empresa.

Nada está escrito a mano aquí: todo se calcula desde los datos cada vez que
se cierra un día, siempre mirando solo la historia original.
"""

import math
from collections import defaultdict
from statistics import mean, stdev

from calendario import a_fecha, habiles_entre

INICIO_HISTORIA = "2026-10-19"
FIN_HISTORIA = "2026-11-14"
ANIO_BASE = 2026

# Tramos con que se agrupan conductores (días en la empresa) y vehículos (años).
TRAMOS_CONDUCTOR = (90, 365, 1095)
CENTROS_CONDUCTOR = (45, 230, 730, 1500)
TRAMOS_VEHICULO = (4, 7, 10)

CARGA_ALTA = 1.12  # veces el volumen normal del día
SUAVIZADO = 25     # evita aprender ruido cuando un grupo tiene pocos casos


def _tramo(valor, limites):
    return sum(valor >= limite for limite in limites)


def tramo_vehiculo(anio):
    return _tramo(ANIO_BASE - anio, TRAMOS_VEHICULO)


class Tasa:
    """Probabilidad = tasa base x un factor por cada característica del pedido."""

    def __init__(self, celdas):
        """celdas: {(nivel, nivel, ...): [casos, eventos]}"""
        self.factores = [defaultdict(lambda: 1.0) for _ in next(iter(celdas))]
        self.base = sum(e for _, e in celdas.values()) / sum(n for n, _ in celdas.values())
        for _ in range(40):
            for i, factor in enumerate(self.factores):
                esperado, observado = defaultdict(float), defaultdict(float)
                for clave, (n, e) in celdas.items():
                    esperado[clave[i]] += n * self._producto(clave)
                    observado[clave[i]] += e
                for nivel in esperado:
                    previo = esperado[nivel] / factor[nivel]
                    factor[nivel] = (observado[nivel] + SUAVIZADO) / (previo + SUAVIZADO)
            total = sum(n * self._producto(c) for c, (n, _) in celdas.items())
            self.base *= sum(e for _, e in celdas.values()) / total

    def _producto(self, clave):
        p = self.base
        for factor, nivel in zip(self.factores, clave):
            p *= factor[nivel]
        return p


class Calibracion:
    def __init__(self, con):
        pedidos = con.execute(
            """
            SELECT p.id_cliente, p.comuna, p.bultos, p.peso_kg, p.fecha_pedido, p.fecha_compromiso,
                   p.fecha_entrega_real, p.hora_entrega, p.estado, p.motivo_falla, p.intentos,
                   c.zona, f.anio, e.fecha_ingreso
            FROM pedidos p
            JOIN comunas c ON c.comuna = p.comuna
            JOIN flota f ON f.id_vehiculo = p.id_vehiculo
            JOIN personal e ON e.id_empleado = p.id_conductor
            WHERE p.fecha_pedido BETWEEN ? AND ?
            """,
            (INICIO_HISTORIA, FIN_HISTORIA),
        ).fetchall()
        self.quiebres = {
            r[0] for r in con.execute(
                "SELECT DISTINCT fecha FROM insumos WHERE faltante > 0 AND fecha <= ?", (FIN_HISTORIA,)
            )
        }
        self._volumen(pedidos)
        self._muestras(pedidos)
        self._tasas(pedidos)
        self._insumos(con)
        self._horas(con)

    # --- Volumen diario -------------------------------------------------
    def _volumen(self, pedidos):
        self.por_dia = defaultdict(int)
        for p in pedidos:
            self.por_dia[p["fecha_pedido"]] += 1
        por_semana = defaultdict(list)
        for dia, n in self.por_dia.items():
            por_semana[a_fecha(dia).weekday()].append(n)
        # Volumen normal por día de la semana, sin contar su día más alto.
        self.normal = {d: mean(sorted(v)[:-1]) for d, v in por_semana.items()}
        self.carga = {d: n / self.normal[a_fecha(d).weekday()] for d, n in self.por_dia.items()}
        altas = [c for c in self.carga.values() if c >= CARGA_ALTA]
        self.carga_alta = mean(altas)
        self.variacion = stdev(c for c in self.carga.values() if c < CARGA_ALTA)

    # --- Ejemplos reales de los que se copian los detalles ---------------
    def _muestras(self, pedidos):
        self.clientes = defaultdict(int)
        self.envios = defaultdict(list)    # cliente -> (comuna, bultos, peso)
        self.fallas = defaultdict(list)    # cliente -> (motivo, intentos)
        self.atrasos = []                  # (días hábiles de atraso, intentos)
        self.horarios = defaultdict(list)  # zona -> hora
        for p in pedidos:
            self.clientes[p["id_cliente"]] += 1
            self.envios[p["id_cliente"]].append((p["comuna"], p["bultos"], p["peso_kg"]))
            if p["estado"] == "Fallido":
                self.fallas[p["id_cliente"]].append((p["motivo_falla"], p["intentos"]))
                continue
            self.horarios[p["zona"]].append(p["hora_entrega"])
            if p["fecha_entrega_real"] > p["fecha_compromiso"]:
                dias = habiles_entre(a_fecha(p["fecha_compromiso"]), a_fecha(p["fecha_entrega_real"]))
                self.atrasos.append((dias, p["intentos"]))

    # --- Probabilidad de falla y de atraso --------------------------------
    def _tasas(self, pedidos):
        fallas, atrasos = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
        for p in pedidos:
            dia = p["fecha_pedido"]
            antiguedad = (a_fecha(dia) - a_fecha(p["fecha_ingreso"])).days
            clave = (
                p["zona"], p["id_cliente"], a_fecha(dia).weekday(), tramo_vehiculo(p["anio"]),
                _tramo(antiguedad, TRAMOS_CONDUCTOR), self.carga[dia] >= CARGA_ALTA, dia in self.quiebres,
            )
            fallido = p["estado"] == "Fallido"
            fallas[clave][0] += 1
            fallas[clave][1] += fallido
            if not fallido:
                atrasos[clave][0] += 1
                atrasos[clave][1] += p["fecha_entrega_real"] > p["fecha_compromiso"]
        self.falla, self.atraso = Tasa(fallas), Tasa(atrasos)

    def probabilidad(self, tasa, zona, cliente, dia_semana, anio, antiguedad, carga, quiebre):
        """El efecto de la antigüedad y de la carga cambia de a poco, no de golpe."""
        zonas, clientes, dias, vehiculos, conductores, cargas, quiebres = tasa.factores
        p = tasa.base * zonas[zona] * clientes[cliente] * dias[dia_semana] * vehiculos[tramo_vehiculo(anio)]
        p *= quiebres[quiebre] * _interpolar(antiguedad, CENTROS_CONDUCTOR, conductores)
        nivel = min(max((carga - 1) / (self.carga_alta - 1), 0), 1.4)
        p *= cargas[False] * (cargas[True] / cargas[False]) ** nivel
        return min(p, 0.6)

    # --- Insumos ----------------------------------------------------------
    def _insumos(self, con):
        historia = defaultdict(list)
        for r in con.execute("SELECT * FROM insumos WHERE fecha <= ? ORDER BY fecha", (FIN_HISTORIA,)):
            historia[r["insumo"]].append(r)
        self.insumos = {}
        self.plazos = []  # días hábiles entre pedir y recibir
        for insumo, filas in historia.items():
            usos = [(r["consumo"] + r["faltante"]) / self.por_dia[r["fecha"]] for r in filas]
            self.insumos[insumo] = {
                "uso": mean(usos),
                "variacion": stdev(usos),
                "lote": max(r["recepcion"] for r in filas),
            }
            pedido = None
            for r in filas:
                if r["recepcion"] and pedido:
                    self.plazos.append(habiles_entre(a_fecha(pedido), a_fecha(r["fecha"])))
                if r["recepcion"]:
                    pedido = None
                if pedido is None and r["stock_final"] < r["punto_reorden"]:
                    pedido = r["fecha"]

    # --- Horas ------------------------------------------------------------
    def _horas(self, con):
        historia = defaultdict(list)
        for r in con.execute("SELECT * FROM horas WHERE fecha <= ? ORDER BY fecha", (FIN_HISTORIA,)):
            historia[r["area"]].append(r)
        self.horas = {}
        for area, filas in historia.items():
            con_extra = [r for r in filas if r["horas_extra"] > 0]
            normales = [r for r in con_extra if r["fecha"] not in self.quiebres]
            x = [self.por_dia[r["fecha"]] for r in normales]
            y = [r["horas_extra"] for r in normales]
            pendiente = sum((a - mean(x)) * (b - mean(y)) for a, b in zip(x, y)) / sum((a - mean(x)) ** 2 for a in x)
            corte = mean(y) - pendiente * mean(x)
            por_quiebre = [
                r["horas_extra"] - corte - pendiente * self.por_dia[r["fecha"]]
                for r in con_extra if r["fecha"] in self.quiebres
            ]
            self.horas[area] = {
                "dotacion": filas[-1]["dotacion"],
                "ausentes": [r["ausentes"] for r in filas],
                "corte": corte,
                "pendiente": pendiente,
                "variacion": stdev(b - corte - pendiente * a for a, b in zip(x, y)),
                "por_quiebre": max(mean(por_quiebre), 0) if por_quiebre else 0,
            }


def _interpolar(valor, centros, factores):
    if valor <= centros[0]:
        return factores[0]
    for i in range(1, len(centros)):
        if valor <= centros[i]:
            t = (valor - centros[i - 1]) / (centros[i] - centros[i - 1])
            return math.exp((1 - t) * math.log(factores[i - 1]) + t * math.log(factores[i]))
    return factores[len(centros) - 1]
