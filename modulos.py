"""Módulos de consulta de la intranet: qué tabla muestran y cómo se filtran."""

from datetime import date

from base_datos import fecha_del_sistema

POR_PAGINA = 50

# fecha: columna del rango de fechas; None si el módulo no tiene fechas.
MODULOS = {
    "pedidos": {"titulo": "Pedidos", "fecha": "fecha_pedido", "orden": "id_pedido",
                "filtros": {"id_cliente": "Cliente", "comuna": "Comuna", "estado": "Estado"}},
    "reclamos": {"titulo": "Reclamos", "fecha": "fecha", "orden": "id_reclamo",
                 "filtros": {"id_cliente": "Cliente", "tipo_reclamo": "Tipo", "estado": "Estado"}},
    "flota": {"titulo": "Flota", "fecha": None, "orden": "id_vehiculo",
              "filtros": {"tipo": "Tipo", "zona_asignada": "Zona", "estado": "Estado"}},
    "personal": {"titulo": "Personal", "fecha": None, "orden": "id_empleado",
                 "filtros": {"area": "Área", "turno": "Turno"}},
    "insumos": {"titulo": "Insumos", "fecha": "fecha", "orden": "fecha, insumo", "filtros": {"insumo": "Insumo"}},
    "horas": {"titulo": "Horas", "fecha": "fecha", "orden": "fecha, area", "filtros": {"area": "Área"}},
    "novedades": {"titulo": "Novedades", "fecha": "fecha", "orden": "id_novedad", "filtros": {"tipo": "Tipo"}},
    "contactos": {"titulo": "Mensajes del sitio", "fecha": "fecha", "orden": "id_contacto", "filtros": {}},
}


def _fecha_valida(texto):
    try:
        return date.fromisoformat(texto or "").isoformat()
    except ValueError:
        return None


class Consulta:
    """Lo que se pide en pantalla o al exportar: módulo, fechas y filtros."""

    def __init__(self, con, nombre, argumentos):
        self.con, self.nombre = con, nombre
        self.modulo = MODULOS[nombre]
        self.ultimo_dia = fecha_del_sistema(con)
        condiciones, self.valores = [], []

        self.desde = self.hasta = None
        if self.modulo["fecha"]:
            fecha = self.modulo["fecha"]
            minimo, maximo = con.execute(f"SELECT MIN({fecha}), MAX({fecha}) FROM {nombre}").fetchone()
            self.primer_dia = minimo or self.ultimo_dia
            tope = max(maximo or self.ultimo_dia, self.ultimo_dia)
            # Por defecto se muestra el mes en curso, para que el archivo sea liviano.
            self.desde = _fecha_valida(argumentos.get("desde")) or self.ultimo_dia[:8] + "01"
            self.hasta = _fecha_valida(argumentos.get("hasta")) or tope
            if self.desde > self.hasta:
                self.desde, self.hasta = self.hasta, self.desde
            condiciones.append(f"{fecha} BETWEEN ? AND ?")
            self.valores += [self.desde, self.hasta]

        self.elegidos = {}
        for columna in self.modulo["filtros"]:
            valor = argumentos.get(columna)
            if valor:
                self.elegidos[columna] = valor
                condiciones.append(f"{columna} = ?")
                self.valores.append(valor)
        self.donde = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""

    def total(self):
        return self.con.execute(f"SELECT COUNT(*) FROM {self.nombre} {self.donde}", self.valores).fetchone()[0]

    def pagina(self, numero):
        """Lo más nuevo primero cuando el módulo tiene fechas."""
        orden = self.modulo["orden"]
        if self.modulo["fecha"]:
            orden = ", ".join(f"{c} DESC" if i == 0 else c for i, c in enumerate(orden.split(", ")))
        return self._leer(f"ORDER BY {orden} LIMIT ? OFFSET ?", POR_PAGINA, (numero - 1) * POR_PAGINA)

    def todo(self):
        return self._leer(f"ORDER BY {self.modulo['orden']}")

    def _leer(self, final, *extra):
        cursor = self.con.execute(f"SELECT * FROM {self.nombre} {self.donde} {final}", [*self.valores, *extra])
        return [c[0] for c in cursor.description], cursor

    def opciones(self):
        """Valores posibles de cada filtro."""
        nombres = {r["id_cliente"]: f"{r['id_cliente']} {r['cliente']}" for r in self.con.execute("SELECT * FROM clientes")}
        return {
            columna: [
                (r[0], nombres.get(r[0], r[0])) for r in self.con.execute(
                    f"SELECT DISTINCT {columna} FROM {self.nombre} WHERE {columna} IS NOT NULL ORDER BY 1")
            ]
            for columna in self.modulo["filtros"]
        }

    def parametros(self, **cambios):
        """Los mismos filtros, para los enlaces de páginas y de exportar."""
        fechas = {"desde": self.desde, "hasta": self.hasta} if self.desde else {}
        return {**fechas, **self.elegidos, **cambios}

    def nombre_archivo(self):
        rango = f"_{self.desde}_a_{self.hasta}" if self.desde else f"_{self.ultimo_dia}"
        return f"transandes_{self.nombre}{rango}"


TILDES = {"anio": "año", "area": "área", "vehiculo": "vehículo", "recepcion": "recepción", "dotacion": "dotación",
          "telefono": "teléfono"}


def titulo_columna(columna):
    """id_pedido -> ID pedido"""
    texto = " ".join(TILDES.get(palabra, palabra) for palabra in columna.split("_"))
    return "ID" + texto[2:] if texto.startswith("id ") else texto[:1].upper() + texto[1:]


def valor_en_pantalla(valor, columna=""):
    if valor is None:
        return ""
    if columna.startswith("fecha"):
        return "-".join(reversed(valor.split("-")))
    if isinstance(valor, float):
        return str(int(valor)) if valor.is_integer() else str(valor).replace(".", ",")
    if isinstance(valor, int) and columna != "anio":
        return miles(valor)
    return valor


def miles(numero):
    return f"{numero:,}".replace(",", ".")
