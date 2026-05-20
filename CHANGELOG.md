# Changelog

## v0.2 — 2026-05-06

Funcionalidades de ubicación GPS y eliminación de imágenes.

### Funcionalidades añadidas

- **Coordenadas GPS en imagen**: las coordenadas se inscriben en la esquina inferior izquierda con texto blanco sobre fondo negro semitransparente
- **Detección EXIF automática**: si la imagen tiene metadatos GPS, se detectan y pre-rellenan en el formulario
- **Flujo de confirmación de dos pasos**: POST /upload guarda el original y redirige a /upload/confirm donde el usuario puede editar o ingresar coordenadas antes de procesar
- **Coordenadas en base de datos**: columnas `latitude` y `longitude` (REAL) añadidas a la tabla `images` con migración automática para DBs existentes
- **Botón Eliminar en galería**: cada imagen tiene un botón "Eliminar" que borra el original, el procesado y el registro en DB
- **Coordenadas en galería**: si una imagen tiene coordenadas, se muestran bajo la fecha

### Tests añadidos (34 total, +14 desde v0.1)

- 5 tests en test_database.py: coordenadas, delete_image, get_image_by_filename
- 2 tests en test_image_processor.py: inscripción de coords, sin coords no falla
- 7 tests en test_routes.py: /upload/confirm GET/POST, /delete, sesión vacía

---

## v0.1 — 2026-05-05

- Versión inicial
- Subida de imágenes con timestamp automático
- Galería básica ordenada por fecha
- Exportación mensual
- Registro en SQLite
