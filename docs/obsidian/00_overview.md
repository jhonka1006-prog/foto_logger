# foto_logger — Visión General

**Versión actual:** v0.4  
**Estado:** Funcional — producción local  
**Fecha de inicio:** 2026-05-05  
**Última actualización:** 2026-05-08  
**Ubicación del código:** `/home/jhonka17/proyectos/foto_logger/`

---

## ¿Qué es foto_logger?

Aplicación web local (sin internet, sin servidores externos) para registrar imágenes con marca de tiempo, coordenadas GPS en formato DMS y orientación original preservada.

**El problema que resuelve:** cuando se toman fotos con el teléfono o cámara, los metadatos están embebidos en el EXIF pero no son visibles en la imagen. foto_logger extrae esa información (fecha real de la foto, GPS) y la quema de forma legible directamente sobre la imagen, guardando siempre el original intacto.

---

## ¿Qué hace exactamente?

1. **Recibe imágenes** desde el navegador (JPG, PNG, WEBP, HEIC/HEIF, TIFF, BMP) — subida individual o múltiple
2. **Lee el EXIF automáticamente** — extrae fecha/hora original y coordenadas GPS
3. **Muestra pantalla de confirmación** con preview de la imagen y las coordenadas detectadas
4. **Quema la marca** sobre la imagen:
   - Esquina inferior derecha: fecha y hora (`YYYY-MM-DD HH:MM:SS`)
   - Esquina inferior izquierda: coordenadas en formato DMS (`6°15'34" N 75°35'35" O`)
5. **Guarda el original** sin modificar en `data/images_original/`
6. **Guarda la versión procesada siempre como JPEG** en `data/images_processed/`
7. **Corrige la orientación** usando el tag EXIF Orientation (las fotos de iPhone ya no salen rotadas)
8. **Registra metadatos** en SQLite local
9. **Galería** con filtro por mes, lightbox, descarga individual
10. **Exporta PDF** por mes (6 fotos por hoja carta, timestamp + GPS visibles)
11. **Versión móvil** accesible desde cualquier dispositivo en la red local (`http://192.168.1.53:5000`)

---

## ¿Qué NO hace?

- No sube nada a internet ni a servicios en la nube
- No requiere cuenta, login ni autenticación
- No modifica el archivo original de la imagen
- No procesa video, PDF ni documentos
- No envía notificaciones

---

## Stack tecnológico

| Componente | Tecnología | Razón de elección |
|---|---|---|
| Servidor web | Flask 3.x | Ligero, sin magia, ideal para apps locales |
| Base de datos | SQLite (stdlib Python) | Sin instalación, sin servidor |
| Procesamiento de imagen | Pillow 11.x + pillow-heif 1.3.x | Pillow para procesamiento, pillow-heif para HEIC/HEIF (iPhone) |
| Frontend | HTML + CSS puro | Sin frameworks JS — simplicidad total |
| Tests | pytest 8.x | Estándar Python |
| Python | 3.14.3 | Versión del sistema |

---

## Estructura del proyecto

```
/home/jhonka17/proyectos/foto_logger/
│
├── app/
│   ├── __init__.py
│   ├── main.py                  ← Factory create_app() + filtro Jinja2 coords_dms
│   ├── routes.py                ← 12 rutas HTTP (Blueprint Flask)
│   ├── database.py              ← CRUD SQLite
│   ├── image_processor.py       ← Pillow: timestamp + DMS + orientación EXIF
│   └── exporter.py              ← Copia mensual
│
├── templates/
│   ├── index.html
│   ├── upload.html
│   ├── confirm.html             ← Paso 2: confirmación de coordenadas por imagen
│   ├── gallery.html             ← Galería con filtro mes + PDF sidebar
│   ├── mobile.html
│   ├── mobile_confirm.html
│   ├── mobile_app.html
│   └── desktop_app.html
│
├── static/
│   ├── styles.css
│   └── mobile.css
│
├── data/
│   ├── images_original/         ← Originales intactos (cualquier formato)
│   ├── images_processed/        ← Procesados siempre en JPEG
│   ├── exports/YYYY-MM/         ← Exportaciones mensuales
│   └── database.db
│
├── tests/
│   ├── conftest.py
│   ├── test_database.py
│   ├── test_image_processor.py
│   ├── test_exporter.py
│   └── test_routes.py
│
├── docs/obsidian/               ← Mirror de esta documentación
├── requirements.txt
└── CHANGELOG.md
```

---

## Resumen por versión

| Versión | Fecha | Hito |
|---|---|---|
| v0.1 | 2026-05-05 | Base funcional: upload, timestamp, galería, SQLite, 21 tests TDD |
| v0.2 | 2026-05-06 | GPS EXIF, coordenadas en imagen, paso de confirmación, eliminar, PDF, descarga |
| v0.3 | 2026-05-06 | HEIC/iPhone, multi-subida, móvil, DMS parser, Nominatim, calendario PDF |
| v0.4 | 2026-05-08 | Preview correcto (thumb JPEG), DMS en galería e imagen, fecha del EXIF, orientación corregida, output siempre JPEG |

---

## Cómo arrancar

```bash
cd /home/jhonka17/proyectos/foto_logger
python app/main.py
```

- Local: **http://127.0.0.1:5000**
- Red local: **http://192.168.1.53:5000**
