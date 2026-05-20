<div align="center">
  <img src="static/icon-512.png" alt="foto_logger" width="120" height="120">

  # foto_logger

  **Registro local de fotos y videos con timestamp + GPS quemados en la imagen.**

  Servidor Flask que corre en tu red WiFi local. Subís desde el teléfono, las coordenadas se leen del EXIF, y la marca queda impresa en el archivo final.

  ![Version](https://img.shields.io/badge/version-0.6-c2552a)
  ![Tests](https://img.shields.io/badge/tests-72%20passed-2a9d4a)
  ![Python](https://img.shields.io/badge/python-3.14%2B-3776ab)
  ![Flask](https://img.shields.io/badge/flask-3.0%2B-000)
  ![License](https://img.shields.io/badge/license-private-666)
</div>

---

## Tabla de contenido

- [¿Qué hace?](#qué-hace)
- [Features](#features)
- [Arquitectura](#arquitectura)
- [Flujo de subida](#flujo-de-subida)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Setup](#setup)
- [Uso](#uso)
- [Rutas HTTP](#rutas-http)
- [Tests](#tests)
- [Stack](#stack)

---

## ¿Qué hace?

```
┌─ Tomás una foto / video ─────────────────────────────┐
│                                                       │
│  → la subís a foto_logger desde el navegador móvil   │
│    o desde el escritorio (red WiFi local)            │
│                                                       │
│  → la app lee fecha y coordenadas GPS del EXIF       │
│    (también desde MP4/MOV de iPhone)                 │
│                                                       │
│  → confirmás o ajustás las coordenadas               │
│                                                       │
│  → la marca de tiempo + DMS queda quemada            │
│    en la esquina del archivo (imagen o video)        │
│                                                       │
│  → galería local con todos los registros, filtros,   │
│    metadatos EXIF, eliminación, descarga             │
│                                                       │
│  → exportás un PDF mensual con N fotos por hoja      │
│    (1, 2, 4, 6, 9, 12, 16, 20, 25, 30)               │
└───────────────────────────────────────────────────────┘
```

Pensado para uso personal: trazabilidad de obras, registro de entrenamientos deportivos en lugares geolocalizados, documentación visual con prueba temporal y espacial.

---

## Features

### Captura

| Feature | Detalle |
|---|---|
| Formatos imagen | JPG, PNG, WEBP, **HEIC** (iPhone), TIFF, BMP |
| Formatos video | **MP4, MOV** (iPhone), M4V, WEBM |
| Tamaño máximo | 200 MB por archivo |
| EXIF / metadata | Fecha real del disparo + GPS leído del archivo |
| GPS de iPhone | Coordenadas + altitud en ISO 6709 |
| Orientación | Corregida automáticamente vía EXIF (no más fotos rotadas 90°) |
| Cámara directa | Botón "Capturar" en móvil abre la cámara con `capture="environment"` |

### Procesamiento

| Imagen | Video |
|---|---|
| `Pillow` corrige orientación, quema timestamp + DMS en esquina, guarda JPEG q92 | `ffmpeg drawtext` aplica overlay durante el primer y último 1.5 s del clip |
| Tipografía proporcional al lado corto (≥22 px, ≈3 % del lado) | Re-encode H.264 (libx264 / libopenh264 / mpeg4 según disponibilidad) |
| Fondo negro semitransparente, anchor por esquina | `+faststart` para reproducción progresiva en navegador |
| Conversión a JPEG independientemente del formato de entrada | Audio AAC 128 kbps, contenedor MP4 |

### Visualización

| Feature | Detalle |
|---|---|
| Galería | Grid responsivo, filtro por mes, lightbox con teclado/swipe |
| Móvil | Responsive completo, menú hamburguesa, touch targets ≥44 px |
| PWA-ready | `manifest.webmanifest` + iconos, "Añadir a pantalla de inicio" |
| Lightbox de videos | `<video controls>` con range request support |
| Modal de metadatos | EXIF completo: cámara, lente, ajustes, GPS, altitud |
| Modal de eliminación | Confirmación visual con icono, anti-clic accidental |

### Exportación

| Feature | Detalle |
|---|---|
| PDF mensual | Hoja carta a 200 DPI |
| Layouts | 10 densidades: 1, 2, 4, 6, 9, 12, 16, 20, 25, 30 fotos por página |
| Sin pérdida | Las marcas timestamp+DMS ya están quemadas; el PDF no las pierde |
| Export bruto | Copia los JPG procesados del mes a `data/exports/YYYY-MM/` |

### Persistencia

| Feature | Detalle |
|---|---|
| Base de datos | SQLite, schema con migración soft |
| Backup automático | `data/backups/YYYY-MM-DD_HH-MM-SS/` al arrancar + tras cada upload/delete |
| Rotación | Mantiene los 7 snapshots más recientes (configurable) |
| Threading | Backup en hilo daemon, no bloquea respuestas HTTP |

---

## Arquitectura

```mermaid
flowchart TB
    subgraph Cliente["Cliente — navegador"]
        Mob[":Móvil iPhone/Android"]
        Desk["Escritorio Firefox/Chrome"]
    end

    subgraph Flask["Flask app/ — proceso único Python"]
        Routes[("routes.py<br/>17 endpoints HTTP")]
        ImgProc["image_processor.py<br/>Pillow + EXIF + DMS"]
        VidProc["video_processor.py<br/>ffmpeg overlay"]
        DB["database.py<br/>SQLite"]
        Backup["backup.py<br/>snapshots + rotación"]
        Exporter["exporter.py<br/>copia mensual"]
    end

    subgraph Disco["data/ — disco local"]
        Orig[("images_original/<br/>archivos sin procesar")]
        Proc[("images_processed/<br/>JPEG/MP4 con quema")]
        SQLite[("database.db")]
        Exports[("exports/YYYY-MM/")]
        Backups[("backups/YYYY-MM-DD_HHMMSS/")]
    end

    Cliente -->|"HTTP :5000"| Routes
    Routes --> ImgProc & VidProc & DB & Exporter
    Routes -.->|"async daemon thread"| Backup
    ImgProc --> Orig & Proc
    VidProc --> Orig & Proc
    DB --> SQLite
    Backup --> Backups
    Exporter --> Exports
```

**Filosofía:** un solo proceso Python, sin DB externa, sin colas, sin workers. El navegador es la UI; el backend hace el trabajo pesado en cada request. La complejidad escala con el uso personal real (cientos o miles de fotos al año, no millones).

---

## Flujo de subida

```mermaid
sequenceDiagram
    actor U as Usuario
    participant B as Navegador
    participant F as Flask
    participant P as image_processor / video_processor
    participant D as SQLite

    U->>B: Selecciona archivo(s)
    B->>F: POST /upload (multipart)
    F->>F: Detecta media_type por extensión
    F->>F: Guarda original con UUID
    F->>P: Lee EXIF / metadata
    P-->>F: datetime + lat/lon + altitud
    F-->>B: 302 → /upload/confirm
    B->>F: GET /upload/confirm
    F-->>B: Form con preview, coords pre-rellenas
    U->>B: Ajusta coordenadas (o las deja)
    B->>F: POST /upload/confirm
    F->>P: add_timestamp() / process_video()
    Note over P: Quema marca en imagen o video
    P-->>F: archivo procesado
    F->>D: INSERT INTO images
    F->>F: trigger backup async
    F-->>B: 302 → /gallery
```

---

## Estructura del proyecto

```
foto_logger/
│
├── app/                          ← lógica de la aplicación
│   ├── __init__.py
│   ├── main.py                   ← factory create_app(), arranque
│   ├── routes.py                 ← 17 endpoints HTTP, Blueprint principal
│   ├── database.py               ← SQLite: schema, CRUD, migraciones soft
│   ├── image_processor.py        ← Pillow: orientación EXIF, quema DMS+ts
│   ├── video_processor.py        ← ffmpeg: overlay drawtext, thumbnail
│   ├── exporter.py               ← copia mensual a data/exports/
│   └── backup.py                 ← snapshot daemon + rotación
│
├── static/                       ← assets servidos por Flask
│   ├── styles.css                ← CSS unificado desktop+mobile (~46 KB)
│   ├── fl-nav.js                 ← toggle del hamburguesa móvil
│   ├── favicon.svg               ← icono brand (motif terracota)
│   ├── apple-touch-icon.png      ← 180×180 para iOS home screen
│   ├── icon-192.png              ← PWA estándar
│   ├── icon-512.png              ← PWA maskable
│   ├── manifest.webmanifest      ← config "Add to home screen"
│   ├── mobile.css                ← (legado, no usado tras v0.5)
│   ├── *.jsx                     ← prototipos React/Babel (no rutas activas)
│   └── screens/*.jsx             ← prototipos por pantalla
│
├── templates/                    ← Jinja2 — 8 templates
│   ├── index.html                ← landing
│   ├── gallery.html              ← galería principal (24 KB)
│   ├── upload.html               ← subida desde escritorio
│   ├── confirm.html              ← confirmación de coordenadas (desktop)
│   ├── mobile.html               ← subida desde móvil (/mobile)
│   ├── mobile_confirm.html       ← confirmación móvil
│   ├── desktop_app.html          ← preview tipo mockup React
│   └── mobile_app.html           ← preview tipo mockup React
│
├── tests/                        ← pytest — 72 tests verde
│   ├── conftest.py               ← fixture `app` con BACKUP_DIR
│   ├── test_database.py          ← 10 tests: CRUD, filtros, migración
│   ├── test_image_processor.py   ← 6 tests: orientación, DMS, font, anchors
│   ├── test_video_processor.py   ← 6 tests: metadata, thumb, encoder, errors
│   ├── test_exporter.py          ← 4 tests: copia mensual
│   ├── test_backup.py            ← 3 tests: snapshot, rotación, lock
│   └── test_routes.py            ← 43 tests: HTTP end-to-end
│
├── data/                         ← datos en disco (gitignored)
│   ├── database.db               ← SQLite con todos los registros
│   ├── images_original/          ← archivos tal cual los subió el usuario
│   ├── images_processed/         ← JPEG/MP4 con quema, lo que sirve la galería
│   ├── exports/YYYY-MM/          ← exportaciones mensuales bruto
│   └── backups/YYYY-MM-DD_HHMMSS/← snapshots automáticos rotados (últimos 7)
│
├── scripts/                      ← utilidades del proyecto
│   └── generate_icons.py         ← regenera PNG iconos desde el motif SVG
│
├── docs/                         ← anclas para documentación local
├── requirements.txt              ← flask, pillow, pillow-heif, pytest
├── CHANGELOG.md                  ← historial de versiones
└── README.md                     ← este archivo
```

### ¿Qué hace cada carpeta?

| Carpeta | Función | Versionado en git |
|---|---|---|
| `app/` | Código Python de la aplicación. Lo importante vive acá. | ✓ |
| `static/` | CSS, JS, iconos, manifests. Servido directo por Flask en `/static/*`. | ✓ |
| `templates/` | Plantillas Jinja2 renderizadas en cada request HTTP. | ✓ |
| `tests/` | Suite pytest. Aislada — todos los tests usan `tmp_path`, no tocan `data/`. | ✓ |
| `scripts/` | Utilidades fuera del runtime (regeneración de assets, migraciones futuras). | ✓ |
| `docs/` | Documentación adicional, screenshots futuros. | ✓ |
| `data/` | Datos persistentes del usuario. **Nunca se versiona.** | ✗ (gitignored) |

---

## Setup

### Requisitos del sistema

| Componente | Versión mínima | Notas |
|---|---|---|
| Python | 3.14 | El proyecto usa `from __future__ import annotations` y `|` en type hints |
| ffmpeg + ffprobe | 7.0 | Para procesado de video; `dnf install ffmpeg` (Fedora con rpmfusion) |
| Fuentes TrueType | cualquier ninguna específica | Liberation Sans, DejaVu o Noto — para el quemado de texto |

### Instalación

```bash
git clone <tu-repo>.git foto_logger
cd foto_logger
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Arranque

```bash
python app/main.py
```

La app escucha en `0.0.0.0:5000` (accesible desde la red local).

- Escritorio: <http://127.0.0.1:5000/gallery>
- Móvil (WiFi local): `http://<IP-DE-TU-PC>:5000/gallery`

Para encontrar la IP local: `hostname -I | awk '{print $1}'`.

---

## Uso

### Subida

1. Tocá **Subir fotos** en el header.
2. Seleccioná archivos del carrete o tomá una foto/video con la cámara (en móvil).
3. En la pantalla de confirmación, ajustá las coordenadas si lo querés.
4. Tocá **Guardar todo**. La app procesa cada archivo y te lleva a la galería.

### Generar PDF mensual

1. En el sidebar derecho de la galería, navegá al mes con las flechas.
2. Elegí cuántas fotos por página querés (1 a 30).
3. Tocá **Generar [mes] · [año]**.
4. El PDF se descarga con el nombre `foto_logger_YYYY-MM_Npp.pdf`.

### Eliminar

Tocá el icono de papelera sobre una foto → modal de confirmación → **Eliminar**. Se borra el original, el procesado y el registro de la DB.

---

## Rutas HTTP

| Método | Ruta | Función |
|---|---|---|
| GET | `/` | Landing |
| GET / POST | `/upload` | Formulario y endpoint de subida |
| GET / POST | `/upload/confirm` | Confirmación de coordenadas y procesado |
| GET | `/gallery` | Galería principal |
| GET | `/images/<filename>` | Sirve archivo procesado (con soporte de Range para video) |
| GET | `/thumb/<filename>` | Thumbnail JPEG del original (en memoria) |
| GET | `/metadata/<filename>` | JSON con EXIF completo |
| GET | `/download/<filename>` | Descarga con header `Content-Disposition` |
| POST | `/delete/<filename>` | Elimina archivo + registro |
| GET | `/pdf/<YYYY-MM>?per_page=N` | PDF mensual configurable |
| GET | `/export/<YYYY-MM>` | Copia bruto a `data/exports/` |
| GET | `/geocode?q=...` | Geocoding via Nominatim |
| GET / POST | `/mobile`, `/mobile/upload`, `/mobile/confirm` | Flujo móvil dedicado |

---

## Tests

```bash
python -m pytest tests/ -v
```

### Cobertura por módulo

| Archivo | Tests | Qué cubre |
|---|---|---|
| `test_database.py` | 10 | CRUD, orden DESC, filtro mes, eliminación, migración soft |
| `test_image_processor.py` | 6 | Orientación EXIF, DMS, PNG, sin coords |
| `test_video_processor.py` | 6 | Extension detection, metadata ffprobe, thumbnail, drawtext escape, encoder fallback |
| `test_exporter.py` | 4 | Copia mensual, directorio, archivos faltantes |
| `test_backup.py` | 3 | Snapshot completo, rotación 7-keep, lock concurrente |
| `test_routes.py` | 43 | Upload, gallery, PDF dinámico, video, mobile, geocode, delete |
| **Total** | **72** | Todos verdes |

Los tests usan `tmp_path` de pytest — aislamiento total, nunca tocan `data/`.

---

## Stack

```mermaid
graph LR
    classDef py fill:#3776ab,stroke:#000,color:#fff
    classDef ext fill:#c2552a,stroke:#000,color:#fff
    classDef front fill:#f4f1ea,stroke:#666,color:#222

    Flask["Flask 3+"]:::py
    Pillow["Pillow 11+"]:::py
    PillowHEIF["pillow-heif"]:::py
    Pytest["pytest 8+"]:::py
    SQLite["SQLite stdlib"]:::py

    FFmpeg["ffmpeg + ffprobe"]:::ext
    Nominatim["OpenStreetMap Nominatim"]:::ext

    CSS["styles.css ~46 KB"]:::front
    JS["fl-nav.js ~1.7 KB"]:::front
    Fonts["IBM Plex Sans / Mono<br/>Source Serif 4"]:::front

    Flask --> Pillow & PillowHEIF & SQLite
    Flask --> FFmpeg
    Flask -.->|"opcional"| Nominatim
    Flask --> CSS & JS & Fonts
```

### Decisiones notables

- **Sin Node, sin bundler.** El frontend es CSS+JS plano servido por Flask. Cero build step.
- **JPEG forzado en imágenes.** El usuario sube HEIC; sale JPEG. Compatibilidad universal de navegadores.
- **MP4 H.264 forzado en videos.** El usuario sube MOV; sale MP4 con `+faststart` para streaming progresivo.
- **DMS en texto, decimal en DB.** El humano lee `6°15'34" N`; el código opera con `6.259444`.
- **Backups completos, no incrementales.** El volumen real es de pocos MB; la simplicidad gana.
- **Detección de encoder H.264 en runtime.** `libx264` > `libopenh264` > `mpeg4`, según lo que tenga ffmpeg.

---

## Licencia

Uso personal. Sin licencia pública por ahora.

---

<div align="center">
  <sub>foto_logger v0.6 · construido en Medellín 🇨🇴</sub>
</div>
