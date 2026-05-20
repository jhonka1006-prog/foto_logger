# Changelog — foto_logger

---

## v0.6 — 2026-05-15

Versión grande. Optimización móvil completa de toda la plataforma + 3 features nuevas (video, backup automático, PDF dinámico) + identidad PWA. Listo para publicar en GitHub.

### Resumen visual

```mermaid
flowchart LR
    A[v0.5<br/>desktop responsive parcial] --> B(["v0.6<br/>todo móvil + video<br/>+ backup + PDF dinámico"])
    B --> C[features]
    B --> D[móvil]
    B --> E[infra]
    C --> C1[video MP4/MOV<br/>overlay primer/último frame]
    C --> C2[PDF dinámico<br/>1·2·4·6·9·12·16·20·25·30]
    C --> C3[backup automático<br/>rotación 7 días]
    D --> D1[hamburguesa con scrim]
    D --> D2[safe-area iOS]
    D --> D3[touch targets ≥44 px]
    D --> D4[overflow-x clip]
    E --> E1[favicon SVG + PNG]
    E --> E2[manifest.webmanifest]
    E --> E3[apple-touch-icon]
    E --> E4[72 tests verdes]
```

### Features nuevas

**1. Soporte de video corto** — `app/video_processor.py` (nuevo, 245 líneas)
- Acepta MP4, MOV, M4V, WEBM (limite subido a 200 MB)
- `ffprobe` extrae `creation_time` + GPS ISO 6709 de videos de iPhone/Android
- `ffmpeg drawtext` quema timestamp + DMS durante el primer y último 1.5 s del clip
- Re-encode H.264 con detección dinámica de encoder: `libx264` → `libopenh264` → `mpeg4`
- Audio AAC 128 kbps, `+faststart` para reproducción progresiva, `yuv420p` para iOS
- Thumbnail JPEG del primer frame para la galería
- Nueva columna `media_type` y `thumbnail_path` en la tabla `images` (migración soft)
- Lightbox con `<video controls playsinline>` y range request support
- Badge "VIDEO" en frames de la galería

**2. Backup automático** — `app/backup.py` (nuevo, 117 líneas)
- Snapshot de `database.db` + `images_processed/` a `data/backups/YYYY-MM-DD_HH-MM-SS/`
- Disparado al arrancar la app + tras cada upload + tras cada delete
- Hilo daemon (`threading.Thread`) — no bloquea respuestas HTTP
- Lock global previene backups simultáneos (los duplicados retornan `None` silenciosos)
- Rotación: mantiene los 7 snapshots más recientes (configurable vía `BACKUP_KEEP`)
- Best-effort: cualquier excepción se loggea pero no rompe el flujo

**3. PDF dinámico** — modificación a `app/routes.py`
- Endpoint acepta `?per_page=N` con 10 layouts: 1, 2, 4, 6, 9, 12, 16, 20, 25, 30
- Cada layout calcula `(COLS, ROWS)` para hoja carta 200 DPI
- 1–9: "generosas" — fotos grandes. 12–30: "contact sheet"
- Nombre del archivo incluye sufijo (`foto_logger_2026-05_9pp.pdf`)
- UI: `<select>` con `<optgroup>` en el sidebar de `/gallery`

### Optimización móvil

**CSS** — `static/styles.css` (~46 KB tras esta versión)
- Nueva sección `/* === MOBILE OPTIMIZATIONS — v0.6 === */`
- Tres breakpoints: `<=900px` (tablet), `<=640px` (móvil), `<=380px` (S10/SE)
- Hamburguesa puro CSS + JS mínimo (`static/fl-nav.js`, ~1.7 KB)
- Panel deslizante desde la derecha con scrim oscuro
- z-index ordenado: scrim (25) < panel (28) < topbar (30)
- Inputs a `font-size: 16px` en móvil → evita zoom automático de iOS Safari
- Touch targets ≥44×44 px (Apple HIG / WCAG 2.5.5)
- `safe-area-inset-bottom` en sticky bars y footer (notch / home indicator)
- `overscroll-behavior-y: contain` (sin bounce molesto)
- Sidebar del PDF se reordena al final de la galería en móvil
- Confirm card apilada (preview arriba, form abajo)
- Lightbox responsive con info-panel debajo
- Filterbar con scroll horizontal + `mask-image` fade en bordes
- `prefers-reduced-motion` respetado

**Templates** — gallery, upload, confirm, mobile, mobile_confirm
- `<meta name="viewport" content="... viewport-fit=cover">` para iOS notch
- `<meta name="theme-color">` con variantes light/dark
- Markup del hamburguesa + scrim agregado a los 5 templates
- Cache-busters `?v=YYYYMMDD<letra>` en `styles.css` y `fl-nav.js`

### Bugs encontrados y resueltos durante la sesión

**Panel del hamburguesa cortado por backdrop-filter**
- El `.topbar` tenía `backdrop-filter: blur(20px)`. `backdrop-filter` crea un *containing block* para descendientes con `position: fixed`. El panel `.nav` quedaba relativizado al header, no al viewport → se veía asomado a la derecha sin scrim.
- Fix: en `<=640px`, removido `backdrop-filter` del topbar y reemplazado por fondo sólido.

**Overflow horizontal en móvil — header truncado, contenido desplazado**
- Causa raíz: items de grid `1fr` sin `min-width: 0` permitían que el contenido empuje el grid a anchos > viewport. `position: sticky` se ancla al ancho del documento (no al viewport), por eso el topbar parecía "moverse" con el scroll horizontal.
- Fix: `overflow-x: clip` + `max-width: 100vw` en `html, body`, `.page`; `min-width: 0` en `.gallery > *`, `.gallery-layout > *`, etc.

**Iconos del header no pegados al borde derecho**
- El margen negativo en `.topbar-right` era poco predecible con el padding heredado del `.shell`.
- Fix: override directo `.shell.topbar-inner { padding-right: 6px }` en móvil (4px en S10/SE).

**ffmpeg `libx264` no instalado en Fedora 43**
- Fedora compila sin `libx264` (es GPL y lo separan en rpmfusion).
- Fix: detección runtime del encoder disponible — `libx264` > `libopenh264` > `mpeg4`.

### Identidad de marca y PWA

- `static/favicon.svg` con el motif terracota del brand (cuadrado anidado)
- `static/apple-touch-icon.png` 180×180 generado con Pillow desde el motif
- `static/icon-192.png` y `static/icon-512.png` para web manifest
- `static/manifest.webmanifest` con `display: standalone` + iconos maskable
- `scripts/generate_icons.py` para regenerar PNG iconos desde el motif si cambia el brand

### Documentación

- `README.md` del repo reescrito completo — listo para publicar en GitHub
- Diagramas Mermaid (flujo de subida, arquitectura, stack)
- Árbol de carpetas detallado con descripción de cada archivo
- Tabla de rutas HTTP, cobertura de tests, decisiones de diseño
- Badges, banner con el logo, sección de licencia

### Estado

- 72/72 tests pytest verdes (57 antiguos + 15 nuevos: 6 video + 3 backup + 4 PDF + 2 routes)
- Cero modificaciones al lenguaje visual, branding, colores, fuentes ni lógica EXIF/PDF original
- Cero modificaciones al desktop (todos los cambios responsive aislados en `@media (max-width: …)`)

---

## v0.5 — 2026-05-14

Sesión de pulido: render del overlay arreglado, extracción EXIF robustecida, endpoint y modal de metadatos, modal propio de eliminar, y unificación del lenguaje visual entre desktop y móvil.

### Bugs encontrados y resueltos

**Render del sello (causa principal del "se ve mal")**
- Ninguna de las 4 rutas de fuente en `_FONT_CANDIDATES` existía en Fedora 43: la ruta correcta lleva `liberation-sans-fonts/` (plural), no `liberation-sans/`. La app caía silenciosamente a `ImageFont.load_default()`, que es una fuente bitmap pésima a tamaño grande.
- `_draw_label` ignoraba el offset de top en `draw.textbbox((0,0), …)` (~21 px en negrita 100 px). El rectángulo de fondo no cubría los descenders y, en imágenes verticales, el texto se salía de la imagen por la parte inferior.
- Doble espacio entre lat y lon en `decimal_to_dms` — formato salía como `6°15'34" N  75°35'35" O` cuando debía ser `6°15'34" N 75°35'35" O`.

**Extracción EXIF**
- `_parse_datetime_exif` solo leía el top-level. El iPhone (y muchas otras cámaras) almacena `DateTimeOriginal` (36867) en el subIFD ExifIFD (`0x8769`), no en el top. Funcionaba en algunos casos por hidratación implícita de Pillow pero era frágil.

### Cambios

**`app/image_processor.py`**
- `_FONT_CANDIDATES` reordenado: rutas reales de Fedora 38+ primero (`liberation-sans-fonts/LiberationSans-Bold.ttf`), luego Debian/Ubuntu y macOS como fallbacks.
- `_get_font(size)` ahora emite `logger.warning` si tiene que caer a `load_default` — el problema deja de ser silencioso.
- `_draw_label` reescrito: usa `anchor` de PIL (`"rd"` / `"ld"`), calcula el bbox real con `anchor` para que el fondo cubra ascenders y descenders correctamente.
- `add_timestamp`: tamaño de fuente proporcional al lado corto (`max(22, short_side // 32)`); `pad_x`, `pad_y` y `margin` derivados de la fuente; coords se apilan sobre el timestamp cuando los dos no caben en una línea inferior.
- `decimal_to_dms`: un solo espacio entre lat y lon (`6°15'34" N 75°35'35" O`).

**`app/routes.py`**
- Nuevo helper `_open_exif(path)` que retorna `(exif_top, exif_subifd, gps_ifd)` — DRY para todos los lectores EXIF.
- `_parse_datetime_exif`: ahora prueba primero el subIFD (`36867` y `36868` en `0x8769`) antes del top-level. Resuelve el caso iPhone definitivamente.
- Nueva función `_extract_metadata(path)` que devuelve dict con cámara, lente, fecha, GPS (decimal + DMS + altitud), ajustes (f/, exposición, ISO, focal, 35 mm eq.), tamaño y formato.
- Nueva ruta `GET /metadata/<filename>` — retorna JSON con los metadatos del original. Si no existe el archivo o no está en DB, retorna 404 con `{"error": …}`.

**`templates/gallery.html`**
- Botón "ℹ" en cada tarjeta para abrir modal de metadatos.
- Modal propio de confirmación de eliminar — reemplaza el `confirm()` nativo del navegador. Tipografía serif, icono de papelera en rojo suave, nombre del archivo en chip mono, cierre con click fuera / `Esc` / botón `×`.
- Modales unificados con la clase `.fl-modal` y los estilos `.fl-modal-card`, `.fl-modal-head`, `.fl-modal-icon--danger`, `.fl-modal-actions`, `.fl-meta-row`.
- JS del fetch de `/metadata/` detecta respuestas no-JSON (`Content-Type`) y muestra un mensaje claro en lugar del críptico `Unexpected token '<'`.

**`static/styles.css`**
- `.frame-actions` ahora estiliza tanto `button` como `a`: los tres botones de la tarjeta (info, descarga, eliminar) comparten chip circular oscuro semitransparente con `backdrop-filter: blur(8px)` y hover con elevación sutil. La clase `.danger` pinta rojo al hover en eliminar.

**`templates/mobile.html` y `templates/mobile_confirm.html` (reescritos)**
- Ahora cargan `styles.css` (no `mobile.css`). Mismo `topbar` con marca `foto_logger v0.4`, nav `Galería · Subir fotos · Móvil`, toggle de tema.
- Mismo `stepper` numerado, título serif con palabra en cursiva terracota, `dropzone` con icono + chips de formatos, CTA con `btn btn--accent btn--lg`, footer común.
- Ajustes móvil-específicos en `<style>` inline: grid 4-col de thumbnails cuadrados, botón sticky con fade al fondo, media query `< 640px` (nav compacto, badge v0.4 oculto, title 32 px, dropzone padding reducido).
- Captura de cámara mantiene `capture="environment"` en el input file.
- `mobile_confirm.html`: tarjetas `m-card`, `geo-pill` con estados `ok` / `error` / `loading`, botón "Guardar sin ubicación" como `btn--ghost`.

### Estado

- `mobile.css` queda huérfano (puede eliminarse en una limpieza futura).
- 57/57 tests pytest pasan.
- Las 5 imágenes existentes en la galería fueron regeneradas con el render arreglado.

---

## v0.4 — 2026-05-08

Correcciones de calidad visual y de datos: preview correcto de HEIC en la confirmación, formato DMS en galería e imagen, fecha real del EXIF, orientación correcta, output siempre JPEG.

### Cambios

**`app/image_processor.py`**
- `ImageOps.exif_transpose()` aplicado antes de procesar — corrige fotos de iPhone rotadas 90°
- Nueva función `decimal_to_dms(lat, lon)` — convierte coordenadas decimales a `6°15'34" N  75°35'35" O`
- El sello de coordenadas ahora usa formato DMS en vez de decimal
- El output se guarda explícitamente como `format="JPEG", quality=92` — independiente de la extensión del archivo destino

**`app/routes.py`**
- Nueva función `_parse_datetime_exif(path)` — lee `DateTimeOriginal`, `DateTimeDigitized` o `DateTime` del EXIF; fallback a `datetime.now()`
- `upload()` y `mobile_upload()` usan la fecha del EXIF como `ts` de la imagen
- Nueva ruta `GET /thumb/<filename>` — genera thumbnail JPEG en memoria desde el original, con orientación EXIF corregida; permite preview de HEIC en el navegador
- En `upload_confirm()` y `mobile_confirm()`: el nombre del procesado se fuerza a `.jpg` (`proc_name = name.rsplit(".", 1)[0] + ".jpg"`)
- `ImageOps` añadido a los imports de Pillow

**`app/main.py`**
- Nuevo template global Jinja2 `coords_dms(lat, lon)` — disponible en todos los templates para mostrar DMS

**`templates/confirm.html`**
- Preview de imagen usa `/thumb/{{ item.filename }}` en vez de `/images/` — resuelve el HEIC roto en navegador

**`templates/gallery.html`**
- Coordenadas en el stamp usan `{{ coords_dms(img.latitude, img.longitude) }}` — muestra DMS en vez de decimal

---

## v0.3 — 2026-05-06

Soporte HEIC/iPhone, subida múltiple, versión móvil, DMS parser, geocodificación por dirección, calendario PDF, acceso en red local.

### Cambios

- `pillow-heif` integrado en `create_app()` con `register_heif_opener()` — soporte para HEIC, HEIF, TIFF, BMP
- Subida múltiple simultánea de imágenes con confirmación individual por imagen (`confirm.html`)
- Servidor vinculado a `0.0.0.0` — accesible desde cualquier dispositivo en la red local
- `debug=False` en producción
- PDF mensual optimizado: imágenes redimensionadas a máx 2000px para evitar problemas de memoria en lotes grandes
- Calendario visual en el sidebar de la galería para seleccionar el mes del PDF
- Versión móvil completa en `/mobile` con CSS aislado (`static/mobile.css`)
- `_parse_coord_string()` en routes.py — parsea tanto decimal como DMS (incluyendo variante con `O` para Oeste)
- Fix: dígito `0` al final del DMS parseado se interpreta correctamente como `W` (Oeste)
- Integración con Nominatim/OpenStreetMap para geocodificar direcciones de texto
- Endpoint `GET /geocode?q=...` con soporte para coordenadas y direcciones

---

## v0.2 — 2026-05-06

GPS, coordenadas en imagen, flujo de confirmación de 2 pasos, eliminar imágenes, exportar PDF, descarga individual.

### Cambios

- Campos `latitude` y `longitude` (REAL, nullable) añadidos a la tabla `images`
- `_parse_gps_exif(path)` en routes.py — extrae GPS del IFD EXIF automáticamente al subir
- Paso 2 de confirmación (`/upload/confirm`) — permite ver y editar las coordenadas antes de guardar
- El sello de coordenadas se quema en la esquina inferior izquierda de la imagen (decimal, 6 decimales)
- Botón GPS del navegador en la confirmación
- Indicador `✓ GPS del archivo` si se detectaron coordenadas del EXIF
- Ruta `POST /delete/<filename>` — elimina original, procesado y registro en DB
- Botón de eliminar en cada tarjeta de la galería
- Coordenadas (decimal 4 dec) mostradas en el stamp de cada tarjeta
- `GET /pdf/<YYYY-MM>` — genera PDF de hoja carta (8.5"×11") con 6 fotos por hoja en PIL
- `GET /download/<filename>` — descarga la imagen procesada como attachment
- `get_image_by_filename()` y `delete_image()` añadidos a database.py
- Tests añadidos para las nuevas rutas y funciones

---

## v0.1 — 2026-05-05 / 2026-05-06

Primera versión funcional completa. Desarrollada con metodología TDD usando subagentes de IA.

### Resumen

- Servidor Flask local en `http://127.0.0.1:5000`
- Subida de imágenes JPG, PNG y WEBP desde el navegador
- Timestamp (`YYYY-MM-DD HH:MM:SS`) quemado en esquina inferior derecha con fondo semitransparente
- Original y procesado guardados por separado
- Registro en SQLite local
- Galería ordenada por fecha descendente
- Exportación mensual vía `GET /export/YYYY-MM`
- 21 tests automatizados (TDD: test → implementación → revisión)
- Límite de subida de 20 MB

### Commits

| SHA | Fecha | Descripción |
|---|---|---|
| `094a6a2` | 2026-05-05 | Scaffolding inicial |
| `d317e34` | 2026-05-05 | Fix: stub main.py, .gitignore, .gitkeep |
| `6baa8b2` | 2026-05-05 | database.py con CRUD SQLite (TDD) |
| `1487fca` | 2026-05-05 | Fix: proteger conexiones DB con try/finally |
| `74741cc` | 2026-05-05 | image_processor.py con timestamp Pillow (TDD) |
| `7e14fe3` | 2026-05-05 | Fix: font default size, clamp coords, import unused |
| `d3a0be4` | 2026-05-06 | exporter.py con exportación mensual (TDD) |
| `5314cba` | 2026-05-06 | Flask app completa: main.py + routes.py (TDD) |
| `1d16989` | 2026-05-06 | Templates HTML completos |
| `7ad1cff` | 2026-05-06 | CSS mínimo para galería y formulario |
| `5b79241` | 2026-05-06 | Smoke test end-to-end superado |
| `15c45a9` | 2026-05-06 | Documentación Obsidian v0.1 |
| `ecfd649` | 2026-05-06 | Fix: limpieza archivos huérfanos + MAX_CONTENT_LENGTH 20MB |
