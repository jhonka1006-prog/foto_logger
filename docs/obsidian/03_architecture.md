# Arquitectura Técnica — v0.4

---

## Visión general

foto_logger es un proceso único de Python con Flask como servidor HTTP. El navegador actúa como interfaz gráfica; todo el procesamiento ocurre localmente en el mismo proceso.

```
Navegador (Firefox / móvil en red local)
       ↕  HTTP en 0.0.0.0:5000
Flask (app/main.py)
       ↕  llamadas directas a funciones Python
┌───────────────────────────────────────────┐
│  routes.py        → orquesta el flujo     │
│  database.py      → lee/escribe SQLite    │
│  image_processor.py → Pillow + orientación│
│  exporter.py      → copia de archivos     │
└───────────────────────────────────────────┘
       ↕  archivos en disco
data/ (images_original/ · images_processed/ · database.db)
```

---

## `app/main.py` — Factory y punto de entrada

`create_app(config=None)`:

1. Crea instancia Flask
2. Registra `pillow_heif.register_heif_opener()` para soporte HEIC
3. Configura rutas de datos (`DB_PATH`, `ORIGINAL_DIR`, `PROCESSED_DIR`, `EXPORT_DIR`)
4. Crea directorios faltantes
5. Inicializa SQLite
6. Registra el filtro/global Jinja2 `coords_dms(lat, lon)` — convierte decimal a DMS para los templates
7. Registra el Blueprint de rutas
8. Arranca en `0.0.0.0:5000` (accesible desde red local)

```python
@app.template_global()
def coords_dms(lat, lon):
    if lat is None or lon is None:
        return ""
    return decimal_to_dms(lat, lon)
```

---

## `app/routes.py` — 16 rutas HTTP

### Funciones auxiliares internas

```python
_parse_datetime_exif(path) → str | None
```
Lee tags EXIF `DateTimeOriginal` (36867), `DateTimeDigitized` (36868), `DateTime` (306) en ese orden de prioridad. Retorna `"YYYY-MM-DD HH:MM:SS"` o `None` si no hay metadato.

```python
_parse_gps_exif(path) → (float, float) | (None, None)
```
Lee el IFD GPS (tag `0x8825`) y convierte DMS → decimal. Retorna `(lat, lon)` o `(None, None)`.

```python
_parse_coord_string(text) → (float, float) | (None, None)
```
Parsea texto libre: acepta decimal `"6.25,-75.59"` o DMS `"6°15'34\" N 75°35'35\" O"`. Normaliza `O` → `W` internamente para el cálculo, pero almacena el decimal resultante.

```python
_geocode_address(address) → (float, float, str) | (None, None, "")
```
Geocodifica con Nominatim (OpenStreetMap). Solo se llama si `_parse_coord_string` no encuentra coordenadas — minimiza llamadas a internet.

### Flujo de subida desktop

```
POST /upload
  ├── Guarda original con nombre: YYYY-MM-DD_HH-MM-SS_XXXXXXXX.ext
  ├── Lee fecha del EXIF → ts (fallback: datetime.now())
  ├── Lee GPS del EXIF → lat, lon
  └── Redirige a GET /upload/confirm

POST /upload/confirm
  ├── Para cada imagen:
  │   ├── proc_name = stem + ".jpg"  ← siempre JPEG
  │   ├── add_timestamp(original, proc_name, ts, lat, lon)
  │   └── insert_image(proc_name, ...)
  └── Redirige a /gallery
```

### Ruta `/thumb/<filename>`

Genera thumbnails JPEG en tiempo real desde el directorio original:

```python
img = ImageOps.exif_transpose(Image.open(path))
img.thumbnail((800, 800), Image.LANCZOS)
buf = io.BytesIO()
img.convert("RGB").save(buf, format="JPEG", quality=85)
```

- Corrige la orientación EXIF antes de mostrar
- Convierte HEIC/TIFF/BMP a JPEG para que el navegador pueda mostrarlo
- Usado por `confirm.html` para el preview antes de guardar
- No escribe archivos en disco (responde directo desde memoria)

### Tabla de rutas

| Método | Ruta | Función |
|---|---|---|
| GET | `/` | `index()` |
| GET/POST | `/upload` | `upload()` |
| GET/POST | `/upload/confirm` | `upload_confirm()` |
| GET | `/gallery` | `gallery()` |
| GET | `/images/<f>` | `serve_image()` — desde PROCESSED_DIR |
| GET | `/thumb/<f>` | `thumb()` — thumbnail JPEG del original |
| GET | `/download/<f>` | `download_image()` — descarga con attachment |
| POST | `/delete/<f>` | `delete()` |
| GET | `/pdf/<YYYY-MM>` | `pdf_export()` — PDF hoja carta |
| GET | `/export/<YYYY-MM>` | `export()` — copia a data/exports/ |
| GET | `/geocode` | `geocode()` |
| GET | `/mobile` | `mobile()` |
| POST | `/mobile/upload` | `mobile_upload()` |
| GET/POST | `/mobile/confirm` | `mobile_confirm()` |
| GET | `/app` | `desktop_app()` |
| GET | `/mobile/app` | `mobile_app()` |

---

## `app/image_processor.py` — Pillow

### `decimal_to_dms(lat, lon) → str`

Convierte coordenadas decimales a formato DMS legible:

```python
decimal_to_dms(6.259444, -75.593056)
# → "6°15'34" N  75°35'35" O"
```

Reglas:
- Latitud negativa → `S`, positiva → `N`
- Longitud negativa → `O` (Oeste), positiva → `E`
- Propagación de carry: si segundos = 60 → incrementa minutos; si minutos = 60 → incrementa grados

### `add_timestamp(input_path, output_path, timestamp, latitude, longitude)`

**Pipeline (v0.4):**

```
1. Image.open(input_path)
2. ImageOps.exif_transpose()   ← NUEVO v0.4: corrige rotación EXIF
3. .convert("RGBA")
4. Crear overlay transparente
5. Calcular font_size = max(18, img.width // 30)
6. Esquina inferior derecha: timestamp "YYYY-MM-DD HH:MM:SS"
7. Esquina inferior izquierda: decimal_to_dms(lat, lon)  ← NUEVO v0.4: formato DMS
8. alpha_composite(img, overlay)
9. .convert("RGB").save(output_path, format="JPEG", quality=92)  ← NUEVO v0.4: siempre JPEG
```

**¿Por qué `ImageOps.exif_transpose()`?**  
Los iPhones graban las fotos siempre en orientación sensor (paisaje) y usan el tag EXIF Orientation para indicar al visor cómo rotarlas. Sin aplicar ese tag, las fotos aparecen rotadas 90°. `exif_transpose` aplica la rotación física en píxeles y elimina el tag.

**¿Por qué siempre JPEG en el output?**  
HEIC/TIFF no son soportados por todos los navegadores para visualización directa. Al guardar siempre como JPEG, la galería funciona sin plugins en cualquier browser.

---

## `app/database.py` — SQLite

### Esquema

```sql
CREATE TABLE IF NOT EXISTS images (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    filename       TEXT NOT NULL,   -- nombre del procesado (siempre .jpg desde v0.4)
    original_path  TEXT NOT NULL,   -- ruta absoluta al original (puede ser .heic, etc.)
    processed_path TEXT NOT NULL,   -- ruta absoluta al procesado (.jpg)
    created_at     TEXT NOT NULL,   -- "YYYY-MM-DD HH:MM:SS" — fecha EXIF o servidor
    processed_at   TEXT NOT NULL,   -- mismo valor que created_at
    latitude       REAL,            -- decimal, puede ser NULL
    longitude      REAL             -- decimal, puede ser NULL
);
```

### Funciones

```python
init_db(db_path=None)
insert_image(filename, original_path, processed_path, created_at, processed_at,
             latitude, longitude, db_path=None)
get_all_images(db_path=None) → list[dict]
get_images_by_month(year_month, db_path=None) → list[dict]
get_image_by_filename(filename, db_path=None) → dict | None
delete_image(filename, db_path=None)
```

---

## `app/exporter.py`

```python
export_month(year_month, images, export_base) → (int, str)
```

Copia imágenes procesadas (`.jpg`) a `data/exports/YYYY-MM/` con `shutil.copy2`. Idempotente. Omite silenciosamente archivos faltantes.

---

## Tests

| Archivo | Tests | Cubren |
|---|---|---|
| `test_database.py` | 5 | CRUD, orden DESC, filtro mes, vacío |
| `test_image_processor.py` | 4 | Creación, valor retornado, dimensiones, PNG |
| `test_exporter.py` | 4 | Copia, directorio, faltantes, formato inválido |
| `test_routes.py` | 8 | GET/POST upload, galería, export, formatos |
| **Total** | **21** | |

Todos los tests usan `tmp_path` de pytest — aislamiento total, no escriben en `data/`.

---

## Decisiones de diseño

### ¿Por qué el output siempre es JPEG aunque el input sea HEIC?

Los navegadores no pueden mostrar HEIC de forma nativa. Al convertir siempre a JPEG en la etapa de procesamiento, la galería funciona sin plugins. El original HEIC se conserva intacto en `images_original/`.

### ¿Por qué coordenadas en DMS en vez de decimal?

El formato DMS es el estándar visual en Colombia y la mayoría del mundo hispanohablante. Es más fácil leer `6°15'34" N` que `6.259444` al verificar una ubicación en campo. El almacenamiento interno sigue siendo decimal (más fácil de operar matemáticamente).

### ¿Por qué leer la fecha del EXIF y no `datetime.now()`?

Una foto de hace una semana subida hoy tendría `created_at` del día de hoy, no del día en que fue tomada. El EXIF contiene la fecha real del disparo. Como fallback se usa `datetime.now()` para imágenes sin metadatos (capturas de pantalla, etc.).

### ¿Por qué thumbnail en memoria y no precalculado?

Los thumbnails se generan on-demand en `/thumb/<filename>` sin escribir a disco. Ventajas: no duplica espacio en disco, siempre refleja el archivo original actual, simple de implementar. La penalidad de performance es despreciable para uso local con pocas imágenes.
