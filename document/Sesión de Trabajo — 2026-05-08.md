---
title: Sesión de Trabajo — 2026-05-08
tags: [sesion, registro, foto_logger]
fecha: 2026-05-08
proyecto: "[[foto_logger/00_overview|foto_logger]]"
version: v0.4
---

# Sesión de Trabajo — 2026-05-08

**Proyecto:** foto_logger  
**Versión resultante:** v0.4  
**Estado al terminar:** Funcional. Servidor corriendo en `http://127.0.0.1:5000`.

---

## Qué se hizo

Cuatro correcciones de calidad detectadas visualmente en la galería:

---

### 1. Preview roto en la confirmación (HEIC)

**Problema:** en el paso 2 de confirmación, la imagen mostraba el nombre del archivo en vez de la foto porque:
- La ruta apuntaba a `/images/` (directorio de procesados), pero la imagen todavía no había sido procesada
- Los archivos HEIC no pueden ser mostrados nativamente por el navegador

**Solución:** nueva ruta `GET /thumb/<filename>` en `routes.py`:
- Lee el archivo original desde `ORIGINAL_DIR`
- Aplica `ImageOps.exif_transpose()` para corregir orientación
- Convierte a JPEG en memoria (`io.BytesIO`)
- Sirve directamente sin escribir a disco
- `confirm.html` actualizado para usar `/thumb/` en vez de `/images/`

---

### 2. Coordenadas en formato DMS

**Problema:** las coordenadas se mostraban en decimal (`6.2524, -75.5874`) tanto en la galería como quemadas en la imagen.

**Solución:**
- Nueva función `decimal_to_dms(lat, lon)` en `image_processor.py`
  - Formato: `6°15'34" N  75°35'35" O`
  - Maneja carry (60 seg → 1 min, 60 min → 1 grad)
  - `O` para Oeste en vez de `W` (convención Colombia)
- `add_timestamp()` actualizado para usar `decimal_to_dms()` en el sello
- Nuevo template global Jinja2 `coords_dms(lat, lon)` registrado en `main.py`
- `gallery.html` actualizado para mostrar DMS en el stamp de cada tarjeta

---

### 3. Fecha y hora extraída del EXIF

**Problema:** la fecha mostrada era la del momento de subida (`datetime.now()`), no la fecha real en que se tomó la foto.

**Solución:** nueva función `_parse_datetime_exif(path)` en `routes.py`:
- Lee tags `DateTimeOriginal` (36867), `DateTimeDigitized` (36868), `DateTime` (306) en ese orden
- Retorna `"YYYY-MM-DD HH:MM:SS"` o `None`
- `upload()` y `mobile_upload()` usan el resultado como `ts`; fallback a `datetime.now()` si no hay EXIF

---

### 4. Orientación original de la imagen

**Problema:** las fotos tomadas en vertical con iPhone aparecían rotadas 90° en la galería y en el lightbox.

**Solución:** `ImageOps.exif_transpose()` aplicado en dos puntos:
- En `add_timestamp()` — antes de procesar la imagen final
- En `thumb()` — antes de generar el preview de confirmación

---

### 5. Output siempre JPEG (bonus)

**Problema detectado:** las imágenes procesadas se guardaban con la extensión original (`.heic`, `.tiff`, etc.), lo que causaba que la galería no pudiera mostrarlas.

**Solución:**
- En `add_timestamp()`: `result.save(output_path, format="JPEG", quality=92)` — fuerza JPEG independientemente de la extensión
- En `upload_confirm()` y `mobile_confirm()`: `proc_name = name.rsplit(".", 1)[0] + ".jpg"` — el archivo procesado siempre tiene extensión `.jpg`
- El original se conserva con su extensión y formato nativo

---

## Archivos modificados

| Archivo | Cambio |
|---|---|
| `app/image_processor.py` | + `decimal_to_dms()`, + `ImageOps.exif_transpose()`, + `format="JPEG"` en save |
| `app/routes.py` | + `_parse_datetime_exif()`, + `/thumb/` route, proc_name → `.jpg`, `ImageOps` import |
| `app/main.py` | + `coords_dms()` como template global Jinja2 |
| `templates/confirm.html` | src `/images/` → `/thumb/` |
| `templates/gallery.html` | coordenadas: decimal → `coords_dms()` |

---

## Cómo queda el flujo de subida

```
Foto.HEIC subida
  ↓
Guardada como: 2026-05-08_07-51-03_77f1dc93.heic  (original)
  ↓
_parse_datetime_exif() → "2026-05-07 21:23:52"  (fecha real del EXIF)
_parse_gps_exif()      → (6.252442, -75.587372)
  ↓
/upload/confirm → preview: /thumb/77f1dc93.heic → JPEG en memoria, orientado
  ↓
Guardar:
  add_timestamp(heic, proc_name.jpg, ts, lat, lon)
    → exif_transpose → orientación correcta
    → decimal_to_dms → "6°15'08\" N  75°35'14\" O"  quemado en imagen
    → save(format="JPEG", quality=92)
  insert_image(filename="77f1dc93.jpg", ...)
  ↓
Galería muestra: thumbnail .jpg, DMS, fecha del EXIF
```
