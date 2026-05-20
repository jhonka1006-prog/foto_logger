# Changelog — foto_logger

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
