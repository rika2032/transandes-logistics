# TransAndes Logistics

Una empresa de última milla simulada, con sitio web, sistema interno y datos que crecen día a día. Sirve para practicar análisis de operaciones con un caso que se comporta como uno real.

> TransAndes Logistics SpA es ficticia. Sus clientes, personas, patentes y pedidos fueron creados para este proyecto.

![Portada del sitio público](imagenes/sitio.jpg)

## La empresa

TransAndes reparte compras online en 24 comunas de la Región Metropolitana desde un centro de distribución en Pudahuel. Tiene 130 personas, 48 vehículos y 6 tiendas clientes, mueve unos 8.000 pedidos por semana y opera de lunes a sábado.

La gerencia reporta entregas atrasadas, pedidos fallidos, horas extra altas y quiebres de insumos. Mi rol es el de practicante analista de datos: recibo encargos del jefe, saco los datos del sistema y entrego un análisis con recomendaciones.

## Qué incluye

- **Base de datos** en SQLite con 11 tablas: pedidos, clientes, comunas, flota, personal, insumos, horas, reclamos, contactos, encargos y novedades.
- **Simulador** que cierra un día de operación a la vez. Aprende de la historia inicial (34.484 pedidos) y suma temporada alta, lluvia, vehículos en panne, ausentismo y quiebres de insumos.
- **Sitio público** con servicios, cobertura, contacto y seguimiento de pedidos.
- **Intranet** con consultas filtrables, exportación a Excel y CSV, cierre del día y una bandeja de encargos.
- **Carpeta `exportes/`** con un CSV por tabla, lista para conectar Power BI.

El sistema solo muestra registros y totales del día. No calcula indicadores: ese es el trabajo del analista.

![Seguimiento de un pedido, con el recorrido del camión y el mapa de comunas](imagenes/seguimiento.jpg)

![Inicio de la intranet](imagenes/intranet.jpg)

![Consulta de pedidos con filtros y exportación](imagenes/pedidos.jpg)

## Cómo correrlo

Necesitas [Python 3](https://www.python.org/downloads/) (probado con la versión 3.13).

**En Windows:** descarga el repositorio y haz doble clic en `iniciar.bat`. Instala lo que falta, crea la base y abre el navegador.

**En otros sistemas:**

```bash
pip install -r requirements.txt
python crear_base.py
python app.py --abrir
```

El sitio queda en `http://127.0.0.1:5000` y la intranet en `http://127.0.0.1:5000/intranet`. El usuario es `jesus` y la clave se crea en el primer ingreso. Todo corre en tu computador; nada se publica en internet.

Para cerrar varios días seguidos:

```bash
python simular_dia.py --dias 30
```

La guía de uso paso a paso está en [COMO_USAR.md](COMO_USAR.md).

## Datos

```mermaid
erDiagram
    clientes ||--o{ pedidos : compra
    comunas ||--o{ pedidos : destino
    flota ||--o{ pedidos : reparte
    personal ||--o{ pedidos : conduce
    personal ||--o| flota : asignado
    pedidos ||--o| reclamos : genera
```

Las tablas `insumos`, `horas` y `novedades` se relacionan con los pedidos por la fecha. Las fechas se guardan como `AAAA-MM-DD`, y los nombres van en español, sin tildes ni espacios.

| Definición | Regla |
|---|---|
| Entrega a tiempo | `estado = 'Entregado'` y `fecha_entrega_real <= fecha_compromiso` |
| Nivel de servicio | Entregas a tiempo / total de pedidos del periodo |
| Fecha compromiso | Fecha del pedido + 1 día hábil (24 h) o + 2 días hábiles (48 h); el domingo no cuenta |
| En ruta | Pedido que todavía no tiene resultado |

## Estructura

| Archivo | Para qué sirve |
|---|---|
| `iniciar.bat` | Enciende la empresa en Windows |
| `cerrar_dia.bat`, `revisar.bat` | Cierran días y comparan la base con el Excel original |
| `app.py` | Servidor web |
| `sitio.py`, `intranet.py`, `modulos.py` | Páginas públicas, intranet y consultas |
| `crear_base.py`, `base_datos.py`, `leer_excel.py`, `revisar_base.py` | Creación, estructura y revisión de la base |
| `simular_dia.py`, `calibracion.py`, `temporada.py`, `reclamos.py`, `calendario.py` | Simulación de cada día |
| `exportar.py` | Archivos Excel y CSV |
| `mapa.py` | Mapa de comunas de la página de seguimiento |
| `encargos.json` | Encargos del jefe |
| `datos/` | Excel con la historia inicial y límites de las comunas (BCN y OCHA, vía geoBoundaries, CC BY 3.0 IGO) |
| `templates/`, `static/` | Diseño de las páginas |

Hecho con Python, Flask, SQLite, HTML y CSS, sin frameworks de interfaz.

## Cómo se hizo

Soy Jesús, estudiante de Ingeniería Industrial en IACC, Chile. Construí este caso con ayuda de Claude, un asistente de inteligencia artificial: yo definí lo que necesitaba para practicar y Claude Code escribió el código. Los análisis de los encargos los hago yo.
