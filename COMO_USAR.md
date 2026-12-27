# Cómo usar TransAndes

Guía para usar la empresa sin saber programar. Todo ocurre en tu computador.

## Encender y apagar

1. Abre la carpeta del proyecto.
2. Haz doble clic en **`iniciar.bat`**. Se abre una ventana negra y luego el navegador.
3. Deja la ventana negra abierta mientras trabajas.
4. Para apagar, cierra esa ventana. Tus datos quedan guardados.

La primera vez demora un poco más, porque instala lo que falta y crea la base.

| Página | Dirección |
|---|---|
| Sitio público | http://127.0.0.1:5000 |
| Intranet | http://127.0.0.1:5000/intranet |

Si Windows dice que falta Python, instálalo con este comando en PowerShell y vuelve a empezar:

```powershell
winget install -e --id Python.Python.3.13 --source winget
```

## Entrar a la intranet

Tu usuario es `jesus`. La primera vez eliges tu clave.

**Si la olvidas:** borra el archivo `usuario.json` de la carpeta `instance` y entra de nuevo para crear otra. No pierdes datos.

## Cerrar un día

En **Inicio**, aprieta **Cerrar día**. Se registran los pedidos, entregas, insumos, horas y reclamos de ese día, y se actualiza la carpeta `exportes`. No se puede deshacer.

Para cerrar varios días seguidos:

1. Abre la carpeta del proyecto.
2. Haz clic en la barra de dirección de la ventana, escribe `powershell` y presiona Enter.
3. Escribe el comando con la cantidad de días que quieras:

```powershell
.\cerrar_dia.bat --dias 5
```

Los pedidos de los últimos días aparecen **En ruta**, sin resultado y con 0 intentos. Tenlo en cuenta antes de calcular un indicador.

## Exportar a Excel

1. Entra a un módulo, por ejemplo **Pedidos**.
2. Elige las fechas y los filtros, y aprieta **Filtrar**. Para ver todo, usa **toda la historia**.
3. Aprieta **Excel (.xlsx)**. Se descarga justo lo que filtraste.
4. Sube el archivo a [OneDrive](https://onedrive.live.com) y ábrelo con Excel web.

El botón **CSV** sirve para otros programas. Usa punto y coma para separar columnas y coma para los decimales, como Windows en Chile.

## Entregar un encargo

1. Entra a **Bandeja del jefe** y lee la instrucción.
2. Cuando termines, adjunta tus archivos. Puedes elegir varios a la vez, por ejemplo el Excel y la slide.
3. Aprieta **Marcar como entregado**.

Tus archivos quedan en la carpeta `entregables`. Si te equivocaste, usa **Volver a pendiente** y entrega de nuevo: la versión anterior no se borra.

## Agregar encargos nuevos

Abre `encargos.json` con el Bloc de notas y agrega el encargo al final de la lista. Este es un ejemplo con dos encargos:

```json
[
  {
    "id": 1,
    "titulo": "Primer encargo",
    "fecha": "2026-11-16",
    "instruccion": "Qué hay que hacer.",
    "entregable": "Excel + 1 slide"
  },
  {
    "id": 2,
    "titulo": "Segundo encargo",
    "fecha": "2026-11-23",
    "instruccion": "Qué hay que hacer.",
    "entregable": "Excel"
  }
]
```

- Va una coma entre un encargo y otro, pero no después del último.
- Cada encargo lleva un `id` distinto, sin comillas.
- La fecha se escribe año-mes-día.

Guarda y recarga la Bandeja del jefe. Si algo quedó mal escrito, la página te dice qué revisar.

## Ver la base con DB Browser y practicar SQL

Instálalo una sola vez:

```powershell
winget install -e --id DBBrowserForSQLite.DBBrowserForSQLite --source winget
```

1. Abre DB Browser for SQLite.
2. Elige **Archivo → Abrir base de datos como solo lectura** y busca `transandes.db` en la carpeta del proyecto. Así no cambias nada por error.
3. En **Hoja de datos** eliges una tabla y la recorres.
4. En **Ejecutar SQL** escribes tus consultas. Prueba con esta, que muestra 10 pedidos de una comuna:

```sql
SELECT id_pedido, fecha_pedido, estado
FROM pedidos
WHERE comuna = 'Maipú'
LIMIT 10;
```

Ejecútala con `Ctrl + Enter`.

## Conectar Power BI

La carpeta `exportes` tiene un archivo por tabla y se actualiza cada vez que cierras un día. Power BI Desktop se instala una sola vez:

```powershell
winget install -e --id Microsoft.PowerBI --source winget
```

1. En Power BI Desktop, elige **Obtener datos → Texto o CSV**.
2. Abre `pedidos.csv` desde la carpeta `exportes`. En la vista previa revisa que el delimitador sea **punto y coma** y que las columnas se vean separadas.
3. Aprieta **Cargar**.
4. Repite con las otras tablas que necesites, como `clientes.csv` y `comunas.csv`.
5. En la vista **Modelo**, revisa que las tablas se unan por sus columnas comunes, como `id_cliente` y `comuna`.
6. Después de cerrar un día en la intranet, aprieta **Actualizar** en Power BI para traer lo nuevo.

Carga cada archivo por separado. La opción **Carpeta** de Power BI junta archivos iguales entre sí, y aquí cada uno es una tabla distinta.

## Volver al inicio

Devuelve la empresa al 14-nov-2026. Antes guarda un respaldo llamado `transandes_respaldo_...db`. Los encargos vuelven a quedar pendientes y se borran los mensajes del sitio, pero tus archivos de `entregables` se mantienen.

Cierra TransAndes, abre PowerShell en la carpeta del proyecto y escribe:

```powershell
py crear_base.py --reiniciar
```

Para recuperar un respaldo, borra `transandes.db` y cambia el nombre del respaldo a `transandes.db`.

## Si algo falla

| Qué ves | Qué hacer |
|---|---|
| La página no carga | Revisa que la ventana negra siga abierta. Si no, haz doble clic en `iniciar.bat` |
| "La base está ocupada" | Cierra DB Browser o guarda los cambios que tengas ahí, e intenta de nuevo |
| "No se actualizaron estos archivos de exportes" | Un archivo está abierto en otro programa. Ciérralo; se pondrá al día con el próximo cierre |
| "Otro programa está usando el puerto 5000" | Abre PowerShell en la carpeta del proyecto, escribe `py app.py --abrir --puerto 5001` y usa `http://127.0.0.1:5001` |
| "No se reconoce el comando" en PowerShell | Estás en otra carpeta. Abre PowerShell desde la carpeta del proyecto, como en "Cerrar un día" |
| Dudas sobre los datos | Haz doble clic en `revisar.bat`. Compara la historia con el Excel original y debe terminar en "TODO CALZA CON EL EXCEL" |

## Archivos con spoilers

Si quieres descubrir los problemas de la empresa por tu cuenta, no abras `simular_dia.py` ni `reclamos.py`: muestran cómo se generan los datos.
