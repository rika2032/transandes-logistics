"""Lee TransAndes_Logistics_Base.xlsx y lo deja listo para la base de datos."""

from datetime import date, datetime, time, timedelta

import openpyxl

from base_datos import RUTA_EXCEL

# Hoja del Excel -> (tabla, columnas del Excel en el mismo orden que la tabla)
HOJAS = {
    "Clientes": ("clientes", ["ID_Cliente", "Cliente", "Rubro", "Participacion_Volumen", "Tarifa_por_Pedido_CLP", "SLA_horas"]),
    "Comunas": ("comunas", ["Comuna", "Zona", "Km_desde_CD"]),
    "Personal": ("personal", ["ID_Empleado", "Nombre", "Area", "Cargo", "Turno", "Tipo_Contrato", "Fecha_Ingreso"]),
    "Flota": ("flota", ["ID_Vehiculo", "Patente", "Tipo", "Año", "Capacidad_kg", "Capacidad_Bultos", "Zona_Asignada", "ID_Conductor", "Estado"]),
    "Pedidos": ("pedidos", ["ID_Pedido", "Fecha_Pedido", "ID_Cliente", "Comuna", "Bultos", "Peso_kg", "ID_Vehiculo", "ID_Conductor", "Fecha_Compromiso", "Fecha_Entrega_Real", "Hora_Entrega", "Estado", "Motivo_Falla", "Intentos"]),
    "Insumos": ("insumos", ["Fecha", "Insumo", "Stock_Inicial", "Recepcion", "Consumo", "Stock_Final", "Punto_Reorden", "Faltante"]),
    "Horas": ("horas", ["Fecha", "Area", "Dotacion", "Ausentes", "Horas_Normales", "Horas_Extra"]),
}


def _hora_a_texto(valor):
    if isinstance(valor, time):
        return valor.strftime("%H:%M")
    if isinstance(valor, timedelta):
        valor = valor.total_seconds() / 86400
    minutos = round(valor * 24 * 60)
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


def _limpiar(columna, valor):
    if valor is None or valor == "":
        return None
    if columna.startswith("Fecha"):
        if isinstance(valor, datetime):
            return valor.date().isoformat()
        if isinstance(valor, date):
            return valor.isoformat()
        return (date(1899, 12, 30) + timedelta(days=int(valor))).isoformat()
    if columna == "Hora_Entrega":
        return _hora_a_texto(valor)
    return valor


def leer_excel(ruta=RUTA_EXCEL):
    """Devuelve {tabla: lista de filas}."""
    libro = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    datos = {}
    for hoja, (tabla, columnas) in HOJAS.items():
        filas = libro[hoja].iter_rows(values_only=True)
        encabezado = list(next(filas))[: len(columnas)]
        if encabezado != columnas:
            raise ValueError(f"La hoja {hoja} no tiene las columnas esperadas: {encabezado}")
        datos[tabla] = [
            tuple(_limpiar(c, v) for c, v in zip(columnas, (*fila, *[None] * len(columnas))))
            for fila in filas
            if fila and fila[0] is not None
        ]
    libro.close()
    return datos
