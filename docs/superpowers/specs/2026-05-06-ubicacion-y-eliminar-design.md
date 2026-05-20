# Diseño — Ubicación y Eliminación de Imágenes (v0.2)

## Resumen

Dos funcionalidades nuevas para foto_logger:
1. **Coordenadas GPS** en imagen (esquina inferior izquierda) y en base de datos
2. **Botón eliminar** en la galería

---

## Flujo de subida (dos pasos)

```
POST /upload
  → guarda original en data/images_original/
  → lee EXIF GPS del archivo (si existe, extrae lat/lng)
  → guarda filename + ts + lat/lng en Flask session
  → redirige a GET /upload/confirm

GET /upload/confirm
  → muestra form con lat/lng editables (pre-rellenados si hay EXIF)
  → mensaje "GPS detectado — puedes editarlos" si venían del EXIF

POST /upload/confirm
  → recibe lat/lng del form (pueden ser vacíos)
  → add_timestamp() con coordenadas opcionales
  → insert_image() con latitude/longitude (o NULL)
  → redirige a /gallery
```

---

## Imagen procesada

```
┌──────────────────────────────────────┐
│                                      │
│ 40.4168, -3.7038    2026-05-06 14:30 │
└──────────────────────────────────────┘
  ↑ izquierda (coords)    ↑ derecha (timestamp, sin cambios)
```

Mismo estilo que timestamp: texto blanco sobre rectángulo negro semitransparente.
Si no hay coordenadas → imagen queda igual que hoy.

---

## Base de datos

```sql
ALTER TABLE images ADD COLUMN latitude  REAL;
ALTER TABLE images ADD COLUMN longitude REAL;
```

Migración con try/except OperationalError para DBs existentes.

---

## Eliminación

- Botón "Eliminar" en cada card de la galería
- `POST /delete/<filename>`
- Elimina: archivo original, archivo procesado, registro en DB
- Redirige a /gallery

---

## Archivos afectados

| Archivo | Cambio |
|---|---|
| `app/database.py` | ALTER TABLE, `insert_image()` + lat/lng, `delete_image()`, `get_image_by_filename()` |
| `app/image_processor.py` | `add_timestamp()` acepta `latitude`/`longitude`, dibuja en esquina izquierda |
| `app/routes.py` | POST /upload simplificado, nuevas rutas /upload/confirm y /delete/<filename>, `_parse_gps_exif()` |
| `templates/confirm.html` | Nueva plantilla con campos lat/lng editables |
| `templates/gallery.html` | Botón eliminar, mostrar coords si existen |
| `static/styles.css` | Estilos para btn-delete, .coords, .gps-notice, input[type=text] |
| `tests/test_database.py` | Tests para nuevas funciones DB |
| `tests/test_image_processor.py` | Test para inscripción de coords |
| `tests/test_routes.py` | Tests para /upload/confirm y /delete |
