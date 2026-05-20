---
title: foto_logger — Guía de uso
tags: [proyecto, foto_logger, manual]
version: v0.6
---

# Uso — Guía Completa de la Aplicación

## Iniciar la aplicación

```bash
cd /home/jhonka17/proyectos/foto_logger
python app/main.py
```

- **Escritorio:** http://127.0.0.1:5000
- **Móvil / red local:** `http://<IP-LAN>:5000/gallery`

Para encontrar tu IP local:

```bash
hostname -I | awk '{print $1}'
```

---

## Mapa de navegación

```mermaid
flowchart LR
    Inicio["/"] -->|Galería| Gal["/gallery"]
    Inicio -->|Subir fotos| Up["/upload"]
    Gal -->|Subir más| Up
    Up -->|paso 1·POST| Conf["/upload/confirm"]
    Conf -->|paso 2·POST| Gal
    Gal -->|click foto| LB[Lightbox in-page]
    Gal -->|generar PDF| PDF["/pdf/YYYY-MM?per_page=N"]
    Gal -->|exportar bruto| Exp["/export/YYYY-MM"]
    Gal -->|info modal| Meta["/metadata/<f>"]
    Gal -->|eliminar modal| Del["POST /delete/<f>"]
```

---

## Flujo principal de subida — `/upload`

El proceso tiene 3 pasos:

```
1. Seleccionar fotos / videos
       ↓
2. Confirmar coordenadas (por imagen)
       ↓
3. Guardar → Galería
```

### Paso 1 — Seleccionar

- Se pueden subir **múltiples archivos a la vez**
- **Imágenes:** JPG, JPEG, PNG, WEBP, **HEIC, HEIF** (iPhone), TIFF, BMP
- **Videos:** MP4, MOV, M4V, WEBM
- Límite: **200 MB** por archivo

### Paso 2 — Confirmar coordenadas (`/upload/confirm`)

Para cada archivo se muestra:

- **Preview** (thumbnail JPEG; primer frame del video; orientación corregida)
- **Nombre original** del archivo
- **Fecha y hora** extraída del EXIF o metadata del video
- **Latitud y Longitud** en decimal, pre-rellenadas si el archivo tiene GPS
- Indicador `✓ GPS del archivo` si se detectaron coordenadas
- Botón **GPS del navegador** para capturar la ubicación actual

El usuario puede:
- Dejar las coordenadas del archivo
- Editarlas manualmente
- Dejarlas vacías (se guarda sin ubicación)

### Paso 3 — Guardar

Al confirmar:

**Para imágenes:**
1. Se aplica la orientación EXIF (fotos de iPhone no aparecen rotadas)
2. Se quema el timestamp en la esquina inferior derecha
3. Si hay GPS, se queman las coordenadas en DMS en la esquina inferior izquierda
4. Se guarda como **JPEG** en `data/images_processed/`
5. Se registra en la base de datos con `media_type='image'`

**Para videos:**
1. ffprobe lee duración y metadata
2. ffmpeg aplica `drawtext` overlay con timestamp + DMS durante el primer y último 1.5 s
3. Re-encode H.264 (libx264 / libopenh264 / mpeg4) + AAC + faststart
4. Se genera un thumbnail JPEG del primer frame
5. Se guarda el MP4 + thumb en `data/images_processed/`
6. Se registra en la DB con `media_type='video'` y `thumbnail_path`

---

## Formato de coordenadas — DMS

Las coordenadas se muestran y queman en formato **Grados, Minutos, Segundos**:

```
6°15'34" N  75°35'35" O
```

- `N/S` = Norte/Sur (latitud)
- `E/O` = Este/Oeste (longitud)
- Conversión a decimal: `decimal = grados + (minutos/60) + (segundos/3600)`
- Oeste y Sur llevan signo negativo en decimal

La conversión a decimal (para almacenamiento en DB) se hace automáticamente.

---

## Galería — `/gallery`

Muestra todos los registros ordenados de más reciente a más antiguo.

**Filtros:** chips por mes en la parte superior (scroll horizontal en móvil)
**Cada tarjeta muestra:**
- Thumbnail (foto o primer frame del video)
- Badge "VIDEO" si es video
- Fecha y hora (`YYYY-MM-DD HH:MM`)
- Coordenadas GPS en DMS (si existen)
- Botón **ⓘ Metadatos** — abre un modal con todos los metadatos EXIF
- Botón de descarga
- Botón de eliminar (con modal de confirmación)

Los tres botones están siempre visibles en móvil y aparecen en hover en desktop.

**Lightbox:**
- Clic en la imagen → ver a pantalla completa
- Clic en video → reproduce `<video controls>`
- Navegación con flechas o teclado (←/→, Escape)
- En móvil: info panel debajo, swipe entre archivos

### Modal de metadatos EXIF

El botón **ⓘ** consulta `GET /metadata/<filename>` y muestra:

- Archivo (nombre)
- Cámara (Make + Model, ej: `Apple iPhone 16 Pro`)
- Lente (LensModel)
- Fecha (DateTimeOriginal del subIFD)
- Tamaño (`6048 × 8064 px`)
- Formato (HEIF, JPEG, etc.)
- Ajustes (`f/2.2 · 1/710s · ISO 16 · 2.2mm · (14mm eq.)`)
- GPS (DMS · altitud m, ej: `6°15'19" N 75°35'27" O · 1483.3 m`)

### Modal de eliminar

El botón de papelera abre un modal con:

- Icono de papelera en círculo rojo suave
- Título serif "¿Eliminar esta foto?"
- Texto explicativo (se borra el original, el procesado y el registro)
- Chip mono con el nombre del archivo
- Botones `Cancelar` (ghost) y `Eliminar` (rojo)

Cierre con click fuera, botón `×` o tecla `Esc`.

---

## Exportar PDF — sidebar de galería

```mermaid
flowchart TB
    A[Sidebar PDF] --> B[Navegar al mes con flechas]
    B --> C{Elegir densidad}
    C -->|Generosas 1·2·4·6·9| D1[Fotos grandes,<br/>hasta página completa]
    C -->|Contact sheet<br/>12·16·20·25·30| D2[Densidad alta,<br/>revisión rápida]
    D1 --> E[GET /pdf/YYYY-MM?per_page=N]
    D2 --> E
    E --> F[Descarga<br/>foto_logger_YYYY-MM_Npp.pdf]
```

1. Navegar al mes deseado con las flechas del calendario
2. Los días con fotos aparecen resaltados
3. Elegir cuántas fotos por página (1, 2, 4, 6, 9, 12, 16, 20, 25, 30)
4. Clic en **"Generar [mes] · [año]"**
5. Se descarga un PDF con el nombre `foto_logger_YYYY-MM_Npp.pdf`

### Layouts disponibles

| Per page | Grid | Estilo | Uso típico |
|---|---|---|---|
| 1 | 1×1 | Página completa | Portfolio, fotos clave |
| 2 | 1×2 | Pareja vertical | Antes/después |
| 4 | 2×2 | Cuadrícula | Reporte estándar |
| 6 | 2×3 | Cuadrícula | **Default histórico** |
| 9 | 3×3 | Cuadrícula | Compacto generoso |
| 12 | 3×4 | Contact sheet | Densidad media |
| 16 | 4×4 | Contact sheet | — |
| 20 | 4×5 | Contact sheet | — |
| 25 | 5×5 | Contact sheet | Alta densidad |
| 30 | 5×6 | Contact sheet | Máxima densidad |

---

## Móvil — `/gallery` desde el teléfono

La galería principal `/gallery` es **totalmente responsive** desde v0.6. La ruta `/mobile` también existe como flujo dedicado de subida.

### Navegación móvil

```mermaid
sequenceDiagram
    actor U as Usuario
    participant T as Topbar
    participant H as Hamburguesa
    participant P as Panel deslizante
    participant S as Scrim
    U->>T: Toca ☰ (icono hamburguesa)
    T->>H: click
    H->>P: agrega body.is-nav-open
    P->>P: transform translateX(0) — entra desde la derecha
    P->>S: muestra scrim oscuro
    U->>P: toca un nav-link o toca el scrim
    P->>P: cierra panel
    S->>S: oculta scrim
```

**Detalles:**
- Hamburguesa visible en `<=640px`
- Panel desliza desde la derecha con animación de 260 ms
- z-index ordenado: contenido < scrim (25) < panel (28) < topbar (30)
- Cierra al tocar el scrim, un link, o presionar `Esc`
- Auto-cierra al cambiar a desktop (resize del viewport)

### Optimizaciones móviles

- Touch targets ≥44×44 px (estándar Apple HIG / WCAG)
- Inputs a 16px (evita zoom automático en iOS Safari)
- `safe-area-inset` en sticky bars (notch de iPhone, home indicator)
- `overscroll-behavior-y: contain` (sin bounce molesto)
- `overflow-x: clip` defensivo en body
- Filterbar con scroll horizontal + fade en bordes
- Sidebar de PDF al final de la galería en móvil
- Confirm cards apiladas verticalmente
- Lightbox con info-panel debajo en lugar de a la derecha

---

## Nomenclatura de archivos

```
YYYY-MM-DD_HH-MM-SS_XXXXXXXX.ext
```

- La fecha/hora es la del **momento de subida al servidor** (no la del EXIF)
- Los 8 caracteres hex son UUID4 truncado para evitar colisiones
- `.ext` es la extensión original del archivo

El **nombre visible** del procesado:
- Imagen: siempre `.jpg`
- Video: siempre `.mp4`
- Thumbnail de video: mismo stem + `_thumb.jpg`

**Ejemplo (imagen):**
- Original: `2026-05-15_09-15-22_77f1dc93.heic`
- Procesado: `2026-05-15_09-15-22_77f1dc93.jpg`

**Ejemplo (video):**
- Original: `2026-05-15_09-20-14_a1b2c3d4.mov`
- Procesado: `2026-05-15_09-20-14_a1b2c3d4.mp4`
- Thumb: `2026-05-15_09-20-14_a1b2c3d4_thumb.jpg`

---

## Rutas disponibles

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/` | Página principal |
| GET | `/upload` | Formulario de subida |
| POST | `/upload` | Procesa subida (imagen o video) |
| GET | `/upload/confirm` | Confirmación de coordenadas |
| POST | `/upload/confirm` | Guarda archivos procesados |
| GET | `/gallery` | Galería principal |
| GET | `/images/<filename>` | Sirve archivo procesado (range support para video) |
| GET | `/thumb/<filename>` | Thumbnail JPEG del original (en memoria) |
| GET | `/metadata/<filename>` | JSON con EXIF completo |
| GET | `/download/<filename>` | Descarga con header `Content-Disposition` |
| POST | `/delete/<filename>` | Elimina archivo + registro |
| GET | `/pdf/<YYYY-MM>?per_page=N` | PDF mensual configurable |
| GET | `/export/<YYYY-MM>` | Copia bruto a `data/exports/` |
| GET | `/geocode?q=...` | Geocodifica dirección o parsea coordenadas |
| GET | `/mobile` | Página móvil dedicada |
| POST | `/mobile/upload` | Subida desde móvil |
| GET / POST | `/mobile/confirm` | Confirmación desde móvil |

---

## Backup automático

Se ejecuta automáticamente en tres momentos:

1. **Al arrancar la app** (cold start, una vez por proceso)
2. **Después de cada upload exitoso** (en `upload_confirm`)
3. **Después de cada delete** (en `delete`)

Todo corre en un hilo daemon — la respuesta HTTP no espera.

### Política de rotación

- Mantiene los últimos **7 snapshots** (configurable vía `BACKUP_KEEP`)
- Los más antiguos se borran al crear uno nuevo
- Cada snapshot contiene: `database.db` + `images_processed/` completo

### Estructura

```
data/backups/
├── 2026-05-15_08-21-56/
│   ├── database.db
│   └── images_processed/
│       ├── 2026-05-08_07-51-03_77f1dc93.jpg
│       └── ...
├── 2026-05-15_09-22-08/
│   └── ...
└── ...
```

### Restaurar desde un backup

```bash
# Detener Flask
kill $(pgrep -f "python app/main.py")

# Copiar snapshot deseado de vuelta
cp data/backups/2026-05-15_09-22-08/database.db data/database.db
cp -r data/backups/2026-05-15_09-22-08/images_processed/* data/images_processed/

# Reiniciar
python app/main.py
```

---

## Geocodificación manual — `/geocode`

El endpoint acepta:

**Coordenadas decimales:**
```
/geocode?q=6.259444,-75.593056
```

**Formato DMS:**
```
/geocode?q=6°15'34" N 75°35'35" O
```

**Dirección de texto** (requiere internet, usa Nominatim/OpenStreetMap):
```
/geocode?q=Medellín, Colombia
```

Respuesta JSON con `lat`, `lon`, `source` y `display`.

---

## PWA — "Añadir a pantalla de inicio"

Desde v0.6 la app tiene `manifest.webmanifest` + iconos. En el iPhone:

1. Abrí Safari y andá a `http://<IP>:5000/gallery`
2. Botón compartir → **"Añadir a pantalla de inicio"**
3. Aparece el icono terracota en el home
4. Al abrirlo, se ve sin barra de URL (modo `standalone`)

Lo mismo aplica en Android con Chrome / Edge.
