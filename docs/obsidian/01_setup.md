# Setup — Instalación y Configuración

---

## Requisitos del sistema

| Requisito | Versión mínima | Versión en uso |
|---|---|---|
| Python | 3.10+ | 3.14.3 |
| Flask | 3.0+ | 3.1.3 |
| Pillow | 11.0+ | 11.3.0 |
| pillow-heif | 0.16+ | 1.3.0 |
| pytest | 8.0+ | 9.0.3 |

El proyecto fue desarrollado y probado en **Fedora Linux**. Funciona en cualquier Linux con Python 3.10+.

---

## Instalación paso a paso

### 1. Ir a la carpeta del proyecto

```bash
cd /home/jhonka17/proyectos/foto_logger
```

### 2. Instalar dependencias

```bash
pip3 install -r requirements.txt
```

Contenido de `requirements.txt`:
```
flask>=3.0.0
pillow>=11.0.0
pytest>=8.0.0
pillow-heif>=0.16.0
```

> **pillow-heif** habilita la apertura de archivos HEIC/HEIF (formato de fotos de iPhone). Se registra automáticamente al arrancar la app con `register_heif_opener()`.

### 3. Verificar instalación

```bash
python3 -c "import flask, PIL, pillow_heif, pytest; print('Todo OK')"
```

---

## Arrancar el servidor

```bash
cd /home/jhonka17/proyectos/foto_logger
python app/main.py
```

Salida esperada:
```
 * Serving Flask app 'main'
 * Debug mode: off
 * Running on http://127.0.0.1:5000
 * Running on http://192.168.1.53:5000
```

- **Escritorio:** http://127.0.0.1:5000
- **Red local (móvil):** http://192.168.1.53:5000/mobile

Para detener: `Ctrl + C`

---

## Qué hace la app al arrancar

Cuando se ejecuta `python app/main.py`, `create_app()` realiza automáticamente:

1. Registra el opener HEIC/HEIF de pillow-heif
2. Crea los directorios de datos si no existen:
   - `data/images_original/`
   - `data/images_processed/`
   - `data/exports/`
3. Inicializa la base de datos SQLite (`data/database.db`)
4. Registra el filtro Jinja2 `coords_dms(lat, lon)` para formato DMS en templates
5. Registra todas las rutas HTTP
6. Arranca en `0.0.0.0:5000` (accesible desde la red local)

---

## Ejecutar los tests

```bash
cd /home/jhonka17/proyectos/foto_logger
python -m pytest tests/ -v
```

---

## Estructura de directorios de datos

```
data/
├── images_original/    ← originales intactos en cualquier formato
├── images_processed/   ← siempre JPEG con timestamp + GPS quemados
├── exports/
│   └── 2026-05/        ← generado por el exportador PDF/mensual
└── database.db
```

---

## Consultar la base de datos

```bash
sqlite3 data/database.db "SELECT id, filename, created_at, latitude, longitude FROM images ORDER BY created_at DESC LIMIT 10;"
```

---

## Solución de problemas

### Puerto 5000 en uso

```bash
fuser -k 5000/tcp
python app/main.py
```

### HEIC no se procesa

Verificar que `pillow-heif` esté instalado:
```bash
pip3 show pillow-heif
```

### La galería no muestra imágenes

Verificar que existan archivos `.jpg` en `data/images_processed/`. Si hay HEIC huérfanos de versiones anteriores (v0.3 y antes), las imágenes nuevas sí se guardarán como JPEG.

### Imagen rotada en la galería

A partir de v0.4, `ImageOps.exif_transpose()` se aplica automáticamente al procesar y al generar thumbnails. Si hay imágenes antiguas con orientación incorrecta, se deben re-subir.
