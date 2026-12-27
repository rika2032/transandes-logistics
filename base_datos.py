"""Estructura de la base transandes.db y funciones comunes para usarla."""

import json
import os
import sqlite3
from pathlib import Path

from calendario import a_fecha, siguiente_habil

CARPETA = Path(__file__).resolve().parent
# TRANSANDES_BASE permite hacer pruebas con otra base sin tocar la real.
RUTA_BASE = Path(os.environ.get("TRANSANDES_BASE", CARPETA / "transandes.db"))
RUTA_EXCEL = CARPETA / "datos" / "TransAndes_Logistics_Base.xlsx"
RUTA_ENCARGOS = CARPETA / "encargos.json"
RUTA_EXPORTES = RUTA_BASE.parent / "exportes"
RUTA_ENTREGABLES = RUTA_BASE.parent / "entregables"
RUTA_PRIVADA = RUTA_BASE.parent / "instance"  # clave de la intranet, no va a Git

# Fija el azar de la empresa: con la misma semilla se repite la misma historia.
SEMILLA = "transandes-2026"

# Las fechas se guardan como texto AAAA-MM-DD y las horas como HH:MM.
ESQUEMA = """
CREATE TABLE clientes (
    id_cliente            TEXT PRIMARY KEY,
    cliente               TEXT NOT NULL,
    rubro                 TEXT NOT NULL,
    participacion_volumen REAL NOT NULL,
    tarifa_por_pedido_clp INTEGER NOT NULL,
    sla_horas             INTEGER NOT NULL
);

CREATE TABLE comunas (
    comuna      TEXT PRIMARY KEY,
    zona        TEXT NOT NULL,
    km_desde_cd REAL NOT NULL
);

CREATE TABLE personal (
    id_empleado   TEXT PRIMARY KEY,
    nombre        TEXT NOT NULL,
    area          TEXT NOT NULL,
    cargo         TEXT NOT NULL,
    turno         TEXT,
    tipo_contrato TEXT,
    fecha_ingreso TEXT
);

CREATE TABLE flota (
    id_vehiculo      TEXT PRIMARY KEY,
    patente          TEXT NOT NULL UNIQUE,
    tipo             TEXT NOT NULL,
    anio             INTEGER NOT NULL,
    capacidad_kg     INTEGER NOT NULL,
    capacidad_bultos INTEGER NOT NULL,
    zona_asignada    TEXT NOT NULL,
    id_conductor     TEXT NOT NULL REFERENCES personal (id_empleado),
    estado           TEXT NOT NULL
);

CREATE TABLE pedidos (
    id_pedido          TEXT PRIMARY KEY,
    fecha_pedido       TEXT NOT NULL,
    id_cliente         TEXT NOT NULL REFERENCES clientes (id_cliente),
    comuna             TEXT NOT NULL REFERENCES comunas (comuna),
    bultos             INTEGER NOT NULL,
    peso_kg            REAL NOT NULL,
    id_vehiculo        TEXT NOT NULL REFERENCES flota (id_vehiculo),
    id_conductor       TEXT NOT NULL REFERENCES personal (id_empleado),
    fecha_compromiso   TEXT NOT NULL,
    fecha_entrega_real TEXT,
    hora_entrega       TEXT,
    estado             TEXT NOT NULL CHECK (estado IN ('Entregado', 'Fallido', 'En ruta')),
    motivo_falla       TEXT,
    intentos           INTEGER NOT NULL
);
CREATE INDEX idx_pedidos_fecha ON pedidos (fecha_pedido);
CREATE INDEX idx_pedidos_cliente ON pedidos (id_cliente);
CREATE INDEX idx_pedidos_comuna ON pedidos (comuna);
CREATE INDEX idx_pedidos_estado ON pedidos (estado);

CREATE TABLE insumos (
    fecha         TEXT NOT NULL,
    insumo        TEXT NOT NULL,
    stock_inicial INTEGER NOT NULL,
    recepcion     INTEGER NOT NULL,
    consumo       INTEGER NOT NULL,
    stock_final   INTEGER NOT NULL,
    punto_reorden INTEGER NOT NULL,
    faltante      INTEGER NOT NULL,
    PRIMARY KEY (fecha, insumo)
);

CREATE TABLE horas (
    fecha          TEXT NOT NULL,
    area           TEXT NOT NULL,
    dotacion       INTEGER NOT NULL,
    ausentes       INTEGER NOT NULL,
    horas_normales REAL NOT NULL,
    horas_extra    REAL NOT NULL,
    PRIMARY KEY (fecha, area)
);

CREATE TABLE reclamos (
    id_reclamo   TEXT PRIMARY KEY,
    fecha        TEXT NOT NULL,
    id_pedido    TEXT NOT NULL UNIQUE REFERENCES pedidos (id_pedido),
    id_cliente   TEXT NOT NULL REFERENCES clientes (id_cliente),
    tipo_reclamo TEXT NOT NULL,
    canal        TEXT NOT NULL,
    estado       TEXT NOT NULL CHECK (estado IN ('Abierto', 'En revisión', 'Cerrado'))
);
CREATE INDEX idx_reclamos_fecha ON reclamos (fecha);

CREATE TABLE contactos (
    id_contacto INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha       TEXT NOT NULL,
    nombre      TEXT NOT NULL,
    empresa     TEXT,
    correo      TEXT NOT NULL,
    telefono    TEXT,
    mensaje     TEXT NOT NULL
);

CREATE TABLE encargos (
    id_encargo         INTEGER PRIMARY KEY,
    titulo             TEXT NOT NULL,
    fecha              TEXT NOT NULL,
    instruccion        TEXT NOT NULL,
    entregable         TEXT NOT NULL,
    estado             TEXT NOT NULL DEFAULT 'Pendiente' CHECK (estado IN ('Pendiente', 'Entregado')),
    fecha_entrega      TEXT,
    archivo_entregable TEXT
);

CREATE TABLE novedades (
    id_novedad INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha      TEXT NOT NULL,
    tipo       TEXT NOT NULL,
    detalle    TEXT NOT NULL
);
"""

TABLAS = [
    "clientes", "comunas", "flota", "personal", "pedidos",
    "insumos", "horas", "reclamos", "contactos", "encargos",
    "novedades",
]


def conectar(ruta=RUTA_BASE):
    """Abre la base. Las filas se pueden leer por nombre de columna."""
    con = sqlite3.connect(ruta)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def fecha_del_sistema(con):
    """Último día de operación cerrado en la empresa (AAAA-MM-DD)."""
    return con.execute("SELECT MAX(fecha) FROM horas").fetchone()[0]


def dia_en_curso(con):
    """El día que la empresa está trabajando: el siguiente al último cerrado."""
    return siguiente_habil(a_fecha(fecha_del_sistema(con))).isoformat()


def sincronizar_encargos(con, ruta=RUTA_ENCARGOS):
    """Trae los encargos de encargos.json sin tocar lo que ya se entregó.

    Lanza ValueError con una explicación simple si el archivo está mal escrito.
    """
    try:
        encargos = json.loads(Path(ruta).read_text(encoding="utf-8-sig"))
        for e in encargos:
            faltan = [c for c in ("id", "titulo", "fecha", "instruccion", "entregable") if not e.get(c)]
            if faltan:
                raise ValueError(f"Al encargo {e.get('id', 'sin número')} le falta: {', '.join(faltan)}.")
            if not isinstance(e["id"], int):
                raise ValueError(f"El id {e['id']!r} debe ser un número sin comillas.")
            a_fecha(e["fecha"])
    except json.JSONDecodeError as error:
        raise ValueError(f"Hay un error de escritura cerca de la línea {error.lineno}.") from error
    except (AttributeError, TypeError) as error:
        raise ValueError("El archivo debe ser una lista de encargos.") from error
    except OSError as error:
        raise ValueError("No se pudo leer el archivo.") from error
    for e in encargos:
        con.execute(
            """
            INSERT INTO encargos (id_encargo, titulo, fecha, instruccion, entregable)
            VALUES (:id, :titulo, :fecha, :instruccion, :entregable)
            ON CONFLICT (id_encargo) DO UPDATE SET
                titulo = excluded.titulo,
                fecha = excluded.fecha,
                instruccion = excluded.instruccion,
                entregable = excluded.entregable
            """,
            {c: e[c] for c in ("id", "titulo", "fecha", "instruccion", "entregable")},
        )
    return len(encargos)
