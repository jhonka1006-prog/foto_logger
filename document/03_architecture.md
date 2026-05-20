---
title: foto_logger — Arquitectura técnica
tags: [proyecto, foto_logger, arquitectura]
version: v0.6
---

# Arquitectura Técnica — v0.6

---

## Visión general

foto_logger es un proceso único de Python con Flask como servidor HTTP. El navegador actúa como interfaz gráfica; todo el procesamiento ocurre localmente en el mismo proceso.

```mermaid
flowchart TB
    subgraph Cliente["Cliente — navegador local"]
        Mob["iPhone Safari /<br/>Android Chrome"]
        Desk["Firefox / Chrome desktop"]
    end

    subgraph Flask["Flask · app/ · proceso único"]
        Main["main.py<br/>create_app · arranque · config"]
        Routes["routes.py<br/>17 endpoints HTTP"]
        ImgProc["image_processor.py<br/>Pillow + DMS"]
        VidProc["video_processor.py<br/>ffmpeg + ffprobe"]
        DB["database.py<br/>SQLite"]
        Backup["backup.py<br/>snapshots daemon"]
        Exporter["exporter.py<br/>copia mensual"]
    end

    subgraph Disco["Disco · data/"]
        Orig[("images_original/<br/>archivos sin procesar")]
        Proc[("images_processed/<br/>JPEG · MP4 · thumbs")]
        DBFile[("database.db")]
        Exports[("exports/YYYY-MM/")]
        Backups[("backups/YYYY-MM-DD_HHMMSS/")]
    end

    Cliente -->|"HTTP :5000 (LAN)"| Routes
    Routes --> Main
    Routes --> ImgProc
    Routes --> VidProc
    Routes --> DB
    Routes --> Exporter
    Routes -.->|"daemon thread"| Backup
    Main --> DB
    Main -.->|"al arrancar"| Backup

    ImgProc --> Orig & Proc
    VidProc --> Orig & Proc
    DB --> DBFile
    Backup --> Backups
    Exporter --> Exports
```

---

## `app/main.py` — Factory y punto de entrada

`create_app(config=None)`:

1. Crea instancia Flask
2. Registra `pillow_heif.register_heif_opener()` para soporte HEIC
3. Configura rutas de datos (`DB_PATH`, `ORIGINAL_DIR`, `PROCESSED_DIR`, `EXPORT_DIR`, **`BACKUP_DIR`**)
4. Crea directorios faltantes (incluyendo `BACKUP_DIR`)
5. Inicializa SQLite + migraciones soft
6. Registra el filtro/global Jinja2 `coords_dms(lat, lon)`
7. Registra el Blueprint de rutas
8. **Dispara backup async al arrancar** (cold start backup)
9. Arranca en `0.0.0.0:5000` (accesible desde red local)

```python
@app.template_global()
def coords_dms(lat, lon):
    if lat is None or lon is None:
        return ""
    return decimal_to_dms(lat, lon)
```

**Cambio v0.6:** `MAX_CONTENT_LENGTH = 200 * 1024 * 1024` (era 20 MB) — para acomodar videos cortos.

---

## `app/routes.py` — 17 rutas HTTP

### Funciones auxiliares internas

| Función | Propósito |
|---|---|
| `_open_exif(path)` | Abre la imagen una vez y devuelve `(exif_top, exif_subifd, gps_ifd)` |
| `_parse_datetime_exif(path)` | Lee fecha del subIFD ExifIFD primero, fallback a top-level |
| `_parse_gps_exif(path)` | Lee el IFD GPS y convierte DMS → decimal |
| `_extract_metadata(path)` | Resumen completo de EXIF para mostrar al usuario |
| `_parse_coord_string(text)` | Parsea decimal o DMS de texto libre |
| `_geocode_address(address)` | Geocodifica con Nominatim (solo si parsing falló) |
| `_allowed(filename)` | True si la extensión está en `_IMAGE_EXTS ∪ VIDEO_EXTS` |
| `_is_image_filename(filename)` | True solo si imagen (no video) |
| `_trigger_backup()` | Dispara backup async usando config de la app actual |

### Flujo de subida

```mermaid
sequenceDiagram
    actor U as Usuario
    participant B as Navegador
    participant R as routes.upload
    participant V as video_processor
    participant I as image_processor
    participant DB as database

    U->>B: POST /upload (multipart)
    B->>R: archivos
    loop por cada archivo
        R->>R: detecta media_type por extensión
        R->>R: guarda original con UUID
        alt es video
            R->>V: extract_video_metadata(path)
            V-->>R: datetime + GPS + duration
        else es imagen
            R->>R: _parse_datetime_exif + _parse_gps_exif
        end
    end
    R-->>B: redirect /upload/confirm

    U->>B: POST /upload/confirm (form coords)
    B->>R: lat/lon por archivo
    loop por cada pendiente
        alt es video
            R->>V: process_video(quema overlay)
            V-->>R: out.mp4
            R->>V: generate_thumbnail
            V-->>R: out_thumb.jpg
        else es imagen
            R->>I: add_timestamp(orientación + quema)
            I-->>R: out.jpg
        end
        R->>DB: insert_image(media_type, thumbnail_path?)
    end
    R->>R: _trigger_backup() async
    R-->>B: redirect /gallery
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
| GET | `/images/<f>` | `serve_image()` — con range support para video |
| GET | `/thumb/<f>` | `thumb()` — thumbnail JPEG del original |
| GET | `/metadata/<f>` | `metadata()` — JSON EXIF completo |
| GET | `/download/<f>` | `download_image()` — descarga con attachment |
| POST | `/delete/<f>` | `delete()` (con modal de confirmación) |
| GET | `/pdf/<YYYY-MM>?per_page=N` | `pdf_export()` — PDF dinámico (1·2·4·6·9·12·16·20·25·30) |
| GET | `/export/<YYYY-MM>` | `export()` — copia a `data/exports/` |
| GET | `/geocode` | `geocode()` |
| GET | `/mobile` | `mobile()` |
| POST | `/mobile/upload` | `mobile_upload()` |
| GET/POST | `/mobile/confirm` | `mobile_confirm()` |
| GET | `/app` | `desktop_app()` |
| GET | `/mobile/app` | `mobile_app()` |

---

## `app/image_processor.py` — Pillow

### `_FONT_CANDIDATES`

Lista de rutas absolutas a fuentes TrueType, probadas en orden. Incluye Fedora 38+, Debian/Ubuntu y macOS. `_get_font(size)` emite `logger.warning` si no encuentra ninguna fuente.

### `decimal_to_dms(lat, lon) → str`

Convierte coordenadas decimales a formato DMS legible:

```python
decimal_to_dms(6.259444, -75.593056)
# → "6°15'34" N 75°35'35" O"
```

### `add_timestamp(input_path, output_path, timestamp, latitude, longitude)`

Pipeline:

```
1. Image.open(input_path)
2. ImageOps.exif_transpose()
3. .convert("RGBA")
4. Crear overlay transparente
5. font_size = max(22, min(w,h) // 32)
6. pad_x = font_size // 4, pad_y = font_size // 5, margin = font_size // 2
7. Esquina inferior derecha: timestamp (anchor="rd")
8. Si lat/lon: coords DMS en inferior izquierda (anchor="ld")
   - Si no caben en una línea → coords se apilan sobre el timestamp
9. alpha_composite(img, overlay)
10. .convert("RGB").save(output_path, format="JPEG", quality=92)
```

---

## `app/video_processor.py` — ffmpeg / ffprobe (v0.6 nuevo)

### Pipeline de video

```mermaid
flowchart LR
    A[Video original<br/>MP4/MOV/M4V/WEBM] --> B[ffprobe -show_format -show_streams]
    B --> C{Metadata}
    C --> C1[creation_time<br/>ISO 8601]
    C --> C2[location<br/>ISO 6709]
    C --> C3[duration<br/>width/height/codec]
    C1 & C2 & C3 --> D[Confirm coordinates UI]
    D --> E[ffmpeg -vf drawtext<br/>enable lte/gte expr]
    E --> F[H.264 encode<br/>libx264 → libopenh264 → mpeg4]
    F --> G[AAC audio + faststart + yuv420p]
    G --> H[output.mp4]
    A --> I[ffmpeg -ss 0 -frames:v 1]
    I --> J[thumb.jpg]
```

### Funciones públicas

| Función | Retorno | Propósito |
|---|---|---|
| `is_video(filename)` | `bool` | Verifica extensión `VIDEO_EXTS = {mp4, mov, m4v, webm}` |
| `extract_video_metadata(path)` | `dict` | datetime, gps, duration_s, size, codec |
| `generate_thumbnail(video, output, at_second=0, max_side=800)` | `None` | Extrae frame como JPEG |
| `process_video(input, output, ts, lat, lon, overlay_seconds=1.5)` | `Path` | Re-encode con overlay |

### Detección de encoder H.264 en runtime

```python
def _pick_h264_encoder() -> tuple[str, list[str]]:
    """Prioridad: libx264 → libopenh264 → mpeg4."""
    # Probe ffmpeg -encoders, cachea resultado
    if "libx264" in out:
        return ("libx264", ["-preset", "fast", "-crf", "22"])
    if "libopenh264" in out:
        return ("libopenh264", ["-b:v", "2M"])
    return ("mpeg4", ["-q:v", "5"])
```

**Por qué:** Fedora 43 viene sin `libx264` (GPL, separado en rpmfusion). Esto hace la app portable entre Fedora, Ubuntu, Arch, etc.

### Overlay timing

El `drawtext` filter de ffmpeg permite `enable='<expr>'` con expresiones de tiempo:

```
drawtext=...:enable='lte(t,1.5)+gte(t,28.5)'
```

Significa: mostrar el texto cuando `t <= 1.5s` O `t >= 28.5s` (para un video de 30s). Resultado: el timestamp + DMS aparecen al inicio y al final, no estorban durante el visionado.

Si el video es muy corto (`duration < overlay_seconds * 2 + 0.5`), se muestra durante todo el clip.

### Escape de caracteres en drawtext

`_escape_for_drawtext(text)` escapa `:`, `'`, `\`, `%` — problemáticos en el filter syntax:

```python
"2026-05-15 12:34:56" → "2026-05-15 12\\:34\\:56"
```

---

## `app/database.py` — SQLite

### Esquema

```sql
CREATE TABLE IF NOT EXISTS images (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    filename        TEXT NOT NULL,         -- nombre del procesado (.jpg o .mp4)
    original_path   TEXT NOT NULL,         -- ruta absoluta al original
    processed_path  TEXT NOT NULL,         -- ruta absoluta al procesado
    created_at      TEXT NOT NULL,         -- "YYYY-MM-DD HH:MM:SS"
    processed_at    TEXT NOT NULL,
    latitude        REAL,                  -- decimal, nullable
    longitude       REAL,                  -- decimal, nullable
    media_type      TEXT NOT NULL          -- 'image' | 'video'  (v0.6)
                    DEFAULT 'image',
    thumbnail_path  TEXT                   -- thumb.jpg para videos (v0.6)
);
```

### Diagrama del schema

```mermaid
erDiagram
    images {
        INTEGER id PK
        TEXT filename
        TEXT original_path
        TEXT processed_path
        TEXT created_at
        TEXT processed_at
        REAL latitude
        REAL longitude
        TEXT media_type "image|video"
        TEXT thumbnail_path "solo videos"
    }
```

### Migraciones soft

`init_db` ejecuta `ALTER TABLE images ADD COLUMN ...` en cada arranque, capturando excepciones silenciosamente. Esto permite que DBs antiguas se actualicen automáticamente sin perder datos.

### Funciones

```python
init_db(db_path=None)
insert_image(filename, original_path, processed_path, created_at, processed_at,
             latitude=None, longitude=None,
             media_type='image', thumbnail_path=None, db_path=None)
get_all_images(db_path=None) → list[dict]
get_images_by_month(year_month, db_path=None) → list[dict]
get_image_by_filename(filename, db_path=None) → dict | None
delete_image(filename, db_path=None)
```

---

## `app/backup.py` (v0.6 nuevo)

### Diagrama de ejecución

```mermaid
flowchart TB
    T1[create_app — cold start] -->|hilo daemon| BACKUP
    T2[upload_confirm exitoso] -->|hilo daemon| BACKUP
    T3[delete exitoso] -->|hilo daemon| BACKUP

    BACKUP[backup_data_async] --> LOCK{Lock<br/>disponible?}
    LOCK -->|no| SKIP[return None<br/>silencioso]
    LOCK -->|sí| EXEC[_do_backup]
    EXEC --> MK[mkdir snapshot YYYY-MM-DD_HH-MM-SS]
    MK --> CP1[copy2 database.db]
    MK --> CP2[copytree images_processed]
    CP1 --> ROT[_rotate]
    CP2 --> ROT
    ROT --> KEEP{Snapshots > keep?}
    KEEP -->|sí| DEL[rmtree los más viejos]
    KEEP -->|no| END[Listo]
    DEL --> END
```

### API

```python
backup_data(db_path, processed_dir, backup_dir, keep=7) → Path | None
backup_data_async(...) → Thread   # daemon=True
```

### Lock

Un `threading.Lock()` global previene backups concurrentes. Si está ocupado, `backup_data` retorna `None` inmediatamente — el siguiente upload disparará uno nuevo.

### Best-effort

Cualquier excepción se loggea y retorna `None`. El backup nunca rompe el flujo de la app — es protección de "más vale tener que no tener", no un requisito hard.

---

## `app/exporter.py`

```python
export_month(year_month, images, export_base) → (int, str)
```

Copia imágenes procesadas a `data/exports/YYYY-MM/` con `shutil.copy2`. Idempotente. Omite silenciosamente archivos faltantes.

---

## Frontend — desktop y móvil

### CSS — `static/styles.css` (~46 KB)

A partir de **v0.5** las plantillas mobile y desktop comparten `styles.css`. v0.6 añade ~12 KB en una sección dedicada:

```
/* === MOBILE OPTIMIZATIONS — v0.6 === */
```

### Breakpoints

| Range | Comportamiento |
|---|---|
| `> 900px` | Desktop completo (sin cambios v0.6) |
| `<= 900px` | Tablet: paddings reducidos, gallery 2col, sidebar abajo |
| `<= 640px` | Móvil: hamburguesa, panel deslizante, touch ≥44px, scrim |
| `<= 380px` | S10/SE: paddings mínimos, tipografía más compacta |

### Hamburguesa móvil

```mermaid
flowchart LR
    A[".nav-burger<br/>display:none<br/>en desktop"] -->|<=640px| B["display:inline-flex<br/>en topbar-right"]
    B --> C{Usuario toca}
    C -->|click| D["fl-nav.js:<br/>body.classList.toggle('is-nav-open')"]
    D --> E["body.is-nav-open .nav<br/>transform: translateX(0)"]
    D --> F["body.is-nav-open .nav-scrim<br/>display: block"]
    D --> G["body.is-nav-open<br/>overflow: hidden"]
    E & F --> H[Panel visible]
    H -->|"tap scrim/<br/>tap nav-link/<br/>Escape/<br/>resize >640"| D
```

### Modales unificados

```mermaid
classDiagram
    class fl-modal {
        +position: fixed
        +inset: 0
        +backdrop blur
        +click outside → close
    }
    class fl-modal-card {
        +border-radius: 18px
        +max-width: 560px
        +padding: 24px
    }
    class fl-modal-card--narrow {
        +max-width: 440px
        +text-align: center
        +para confirmaciones
    }
    class fl-modal-icon--danger {
        +círculo rojo suave
        +icono papelera
    }
    fl-modal-card <|-- fl-modal-card--narrow
    fl-modal o-- fl-modal-card
    fl-modal-card-narrow o-- fl-modal-icon--danger
```

### `fl-nav.js` (~1.7 KB)

JS mínimo, sin frameworks. Maneja:
- click en `.nav-burger` → toggle `body.is-nav-open`
- click en `.nav-scrim` → cerrar
- click en `a.nav-link` dentro del panel → cerrar
- `Escape` → cerrar
- `matchMedia('(max-width:640px)')` change → cerrar al pasar a desktop
- ARIA: `aria-expanded` reflejado en el botón

### Iconos y manifest

| Archivo | Tamaño | Uso |
|---|---|---|
| `favicon.svg` | 604 B | Pestaña del navegador, escalable |
| `apple-touch-icon.png` | 618 B | iOS "Añadir a pantalla de inicio" |
| `icon-192.png` | 676 B | PWA manifest estándar |
| `icon-512.png` | 1.9 KB | PWA manifest maskable |
| `manifest.webmanifest` | 580 B | Configuración "Add to home screen" |

Se generan desde `scripts/generate_icons.py` con Pillow — una sola fuente de verdad (el dict `MOTIF`).

---

## Tests

```mermaid
graph TB
    classDef ok fill:#2a9d4a,stroke:#000,color:#fff

    Total[("72 tests<br/>verde")]:::ok
    Total --> T1["test_database.py<br/>10 tests"]
    Total --> T2["test_image_processor.py<br/>6 tests"]
    Total --> T3["test_video_processor.py<br/>6 tests · v0.6 nuevo"]
    Total --> T4["test_exporter.py<br/>4 tests"]
    Total --> T5["test_backup.py<br/>3 tests · v0.6 nuevo"]
    Total --> T6["test_routes.py<br/>43 tests"]
```

| Archivo | Tests | Cubren |
|---|---|---|
| `test_database.py` | 10 | CRUD, orden DESC, filtro mes, eliminación, migración soft |
| `test_image_processor.py` | 6 | Creación, dimensiones, PNG, coords, sin coords |
| `test_video_processor.py` | 6 | is_video, escape drawtext, metadata, thumbnail, encoder, errores |
| `test_exporter.py` | 4 | Copia mensual, directorio, archivos faltantes |
| `test_backup.py` | 3 | Snapshot completo, rotación 7-keep, lock concurrente |
| `test_routes.py` | 43 | HTTP end-to-end, PDF dinámico, video upload, mobile |
| **Total** | **72** | |

Todos los tests usan `tmp_path` de pytest — aislamiento total, no escriben en `data/`.

---

## Decisiones de diseño

### ¿Por qué el output siempre es JPEG aunque el input sea HEIC?

Los navegadores no pueden mostrar HEIC de forma nativa. Al convertir siempre a JPEG en la etapa de procesamiento, la galería funciona sin plugins. El original HEIC se conserva intacto en `images_original/`.

### ¿Por qué el output de video es MP4 con H.264?

H.264 + AAC en contenedor MP4 es el único combo con soporte nativo en TODOS los navegadores modernos (Safari iOS incluido). Con `+faststart` el moov atom se mueve al inicio, permitiendo reproducción progresiva.

### ¿Por qué coordenadas en DMS en vez de decimal?

El formato DMS es el estándar visual en Colombia y la mayoría del mundo hispanohablante. Es más fácil leer `6°15'34" N` que `6.259444` al verificar una ubicación en campo. El almacenamiento interno sigue siendo decimal.

### ¿Por qué leer la fecha del EXIF y no `datetime.now()`?

Una foto de hace una semana subida hoy tendría `created_at` del día de hoy, no del día en que fue tomada. El EXIF/metadata contiene la fecha real del disparo. Como fallback se usa `datetime.now()` para archivos sin metadata (capturas de pantalla, etc.).

### ¿Por qué thumbnail en memoria y no precalculado?

Los thumbnails se generan on-demand en `/thumb/<filename>` sin escribir a disco. Ventajas: no duplica espacio en disco, siempre refleja el archivo original actual, simple de implementar. La penalidad de performance es despreciable para uso local con pocas imágenes.

**Excepción:** los thumbnails de video sí se persisten en `images_processed/<stem>_thumb.jpg` porque generarlos al vuelo requiere lanzar ffmpeg, costoso por request.

### ¿Por qué backup completo, no incremental?

A 100 fotos JPG quality 92, el backup completo pesa pocos MB. La complejidad de un sistema incremental (qué archivos cambiaron, qué borrar, etc.) no se justifica para el volumen real de uso personal. Si el volumen creciera 100×, se puede pasar a hardlinks con `copy_function=os.link` sin cambiar la API.

### ¿Por qué detección runtime del encoder H.264?

Cada distro Linux tiene una historia distinta con H.264 por su licencia GPL:

- **Fedora base** trae `libopenh264` (Cisco BSD) pero no `libx264`
- **rpmfusion** agrega `libx264`
- **Ubuntu** trae `libx264` en el repo principal
- **mpeg4** es universal pero ineficiente

Detectar en runtime hace la app portable sin requerir setup específico.

### ¿Por qué CSS unificado y no separado por viewport?

Un solo archivo evita divergencia. Las reglas mobile están dentro de `@media (max-width: …)` — el desktop no las ve. Cero overhead. Si el branding cambia, hay una sola fuente de verdad.
