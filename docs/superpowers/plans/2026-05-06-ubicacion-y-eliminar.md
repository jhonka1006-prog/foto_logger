# Ubicación y Eliminación — Plan de Implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Añadir coordenadas GPS a imágenes (imagen + DB) con detección EXIF y flujo de confirmación de dos pasos, más botón de eliminación en galería.

**Architecture:** Flujo upload dividido en dos rutas (POST /upload guarda original + lee EXIF, POST /upload/confirm procesa + inserta DB). DB migrada con dos columnas REAL. image_processor recibe coords opcionales y las dibuja en esquina inferior izquierda.

**Tech Stack:** Flask, Pillow, SQLite, Jinja2, pytest

---

### Task 1: database.py — migración y nuevas funciones

**Files:**
- Modify: `app/database.py`
- Modify: `tests/test_database.py`

- [ ] **Step 1: Escribir tests que fallan**

Añadir al final de `tests/test_database.py`:

```python
import pytest
from app.database import (init_db, insert_image, get_all_images,
                          get_images_by_month, delete_image, get_image_by_filename)


def test_insert_con_coordenadas(db):
    insert_image("foto.jpg", "/orig/foto.jpg", "/proc/foto.jpg",
                 "2026-05-06 10:00:00", "2026-05-06 10:00:00",
                 latitude=40.4168, longitude=-3.7038, db_path=db)
    rows = get_all_images(db_path=db)
    assert rows[0]["latitude"] == pytest.approx(40.4168)
    assert rows[0]["longitude"] == pytest.approx(-3.7038)


def test_insert_sin_coordenadas_guarda_null(db):
    insert_image("foto.jpg", "/orig/foto.jpg", "/proc/foto.jpg",
                 "2026-05-06 10:00:00", "2026-05-06 10:00:00", db_path=db)
    rows = get_all_images(db_path=db)
    assert rows[0]["latitude"] is None
    assert rows[0]["longitude"] is None


def test_delete_image(db):
    insert_image("foto.jpg", "/orig/foto.jpg", "/proc/foto.jpg",
                 "2026-05-06 10:00:00", "2026-05-06 10:00:00", db_path=db)
    delete_image("foto.jpg", db_path=db)
    rows = get_all_images(db_path=db)
    assert rows == []


def test_get_image_by_filename_existe(db):
    insert_image("foto.jpg", "/orig/foto.jpg", "/proc/foto.jpg",
                 "2026-05-06 10:00:00", "2026-05-06 10:00:00", db_path=db)
    img = get_image_by_filename("foto.jpg", db_path=db)
    assert img is not None
    assert img["filename"] == "foto.jpg"


def test_get_image_by_filename_no_existe(db):
    img = get_image_by_filename("inexistente.jpg", db_path=db)
    assert img is None
```

Nota: el import en la línea 2 ya existe — solo añadir `delete_image, get_image_by_filename` al import existente.

- [ ] **Step 2: Verificar que los tests fallan**

```bash
cd /home/jhonka17/proyectos/foto_logger
python -m pytest tests/test_database.py -v 2>&1 | tail -20
```

Expected: fallan los 5 tests nuevos.

- [ ] **Step 3: Implementar cambios en database.py**

Reemplazar el contenido completo de `app/database.py`:

```python
import sqlite3
from pathlib import Path

_DEFAULT_DB = Path(__file__).parent.parent / "data" / "database.db"


def get_connection(db_path=None):
    path = db_path or str(_DEFAULT_DB)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path=None):
    conn = get_connection(db_path)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS images (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                filename       TEXT NOT NULL,
                original_path  TEXT NOT NULL,
                processed_path TEXT NOT NULL,
                created_at     TEXT NOT NULL,
                processed_at   TEXT NOT NULL
            )
        """)
        conn.commit()
        for col_def in ("latitude REAL", "longitude REAL"):
            try:
                conn.execute(f"ALTER TABLE images ADD COLUMN {col_def}")
                conn.commit()
            except Exception:
                pass  # column already exists
    finally:
        conn.close()


def insert_image(filename, original_path, processed_path,
                 created_at, processed_at,
                 latitude=None, longitude=None, db_path=None):
    conn = get_connection(db_path)
    try:
        conn.execute(
            """INSERT INTO images
               (filename, original_path, processed_path, created_at, processed_at,
                latitude, longitude)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (filename, original_path, processed_path, created_at, processed_at,
             latitude, longitude)
        )
        conn.commit()
    finally:
        conn.close()


def get_all_images(db_path=None):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM images ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_images_by_month(year_month, db_path=None):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM images WHERE created_at LIKE ? ORDER BY created_at DESC",
            (f"{year_month}%",)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def delete_image(filename, db_path=None):
    conn = get_connection(db_path)
    try:
        conn.execute("DELETE FROM images WHERE filename = ?", (filename,))
        conn.commit()
    finally:
        conn.close()


def get_image_by_filename(filename, db_path=None):
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM images WHERE filename = ?", (filename,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()
```

- [ ] **Step 4: Verificar que todos los tests pasan**

```bash
cd /home/jhonka17/proyectos/foto_logger
python -m pytest tests/test_database.py -v
```

Expected: todos pasan (5 originales + 5 nuevos = 10 passed).

- [ ] **Step 5: Commit**

```bash
cd /home/jhonka17/proyectos/foto_logger
git add app/database.py tests/test_database.py
git commit -m "feat: add latitude/longitude to DB, add delete_image and get_image_by_filename"
```

---

### Task 2: image_processor.py — inscripción de coordenadas

**Files:**
- Modify: `app/image_processor.py`
- Modify: `tests/test_image_processor.py`

- [ ] **Step 1: Escribir test que falla**

Añadir al final de `tests/test_image_processor.py`:

```python
from pathlib import Path


def test_add_timestamp_con_coordenadas(tmp_path):
    from PIL import Image as PILImage
    img = PILImage.new("RGB", (300, 200), color=(100, 150, 200))
    inp = str(tmp_path / "in.jpg")
    out = str(tmp_path / "out.jpg")
    img.save(inp)
    result = add_timestamp(inp, out, latitude=40.4168, longitude=-3.7038)
    assert Path(out).exists()
    processed = PILImage.open(out)
    assert processed.size == (300, 200)


def test_add_timestamp_sin_coordenadas_no_falla(tmp_path):
    from PIL import Image as PILImage
    img = PILImage.new("RGB", (200, 150), color=(80, 80, 80))
    inp = str(tmp_path / "in.jpg")
    out = str(tmp_path / "out.jpg")
    img.save(inp)
    add_timestamp(inp, out)
    assert Path(out).exists()
```

- [ ] **Step 2: Verificar que los tests fallan**

```bash
cd /home/jhonka17/proyectos/foto_logger
python -m pytest tests/test_image_processor.py -v 2>&1 | tail -15
```

Expected: test_add_timestamp_con_coordenadas falla (TypeError: unexpected keyword argument 'latitude').

- [ ] **Step 3: Implementar cambios en image_processor.py**

Reemplazar el contenido completo de `app/image_processor.py`:

```python
import os
import logging
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

_FONT_CANDIDATES = [
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf",
    "/usr/share/fonts/google-noto/NotoSans-Bold.ttf",
]


def _get_font(size):
    for path in _FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default(size=size)


def _draw_label(draw, text, x, y, font, pad=10):
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    draw.rectangle(
        [x - pad, y - pad, x + tw + pad, y + th + pad],
        fill=(0, 0, 0, 160)
    )
    draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))
    return tw, th


def add_timestamp(input_path, output_path, timestamp=None,
                  latitude=None, longitude=None):
    if timestamp is None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    img = Image.open(input_path).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font_size = max(18, img.width // 30)
    font = _get_font(font_size)
    pad = 10

    # Timestamp — esquina inferior derecha (sin cambios)
    bbox = draw.textbbox((0, 0), timestamp, font=font)
    ts_w = bbox[2] - bbox[0]
    ts_h = bbox[3] - bbox[1]
    ts_x = max(0, img.width - ts_w - pad * 2)
    ts_y = max(0, img.height - ts_h - pad * 2)
    _draw_label(draw, timestamp, ts_x, ts_y, font, pad)

    # Coordenadas — esquina inferior izquierda (solo si se proporcionan)
    if latitude is not None and longitude is not None:
        coords_text = f"{latitude:.6f}, {longitude:.6f}"
        bbox_c = draw.textbbox((0, 0), coords_text, font=font)
        ch = bbox_c[3] - bbox_c[1]
        cy = max(0, img.height - ch - pad * 2)
        _draw_label(draw, coords_text, pad, cy, font, pad)

    result = Image.alpha_composite(img, overlay).convert("RGB")
    result.save(str(output_path))
    logger.info("Processed: %s → %s", input_path, output_path)
    return timestamp
```

- [ ] **Step 4: Verificar que todos los tests pasan**

```bash
cd /home/jhonka17/proyectos/foto_logger
python -m pytest tests/test_image_processor.py -v
```

Expected: todos pasan (4 originales + 2 nuevos = 6 passed).

- [ ] **Step 5: Commit**

```bash
cd /home/jhonka17/proyectos/foto_logger
git add app/image_processor.py tests/test_image_processor.py
git commit -m "feat: add optional coordinates stamp on bottom-left of image"
```

---

### Task 3: routes.py — flujo de dos pasos y EXIF

**Files:**
- Modify: `app/routes.py`
- Modify: `tests/test_routes.py`

- [ ] **Step 1: Escribir tests que fallan**

Reemplazar el test `test_upload_jpeg_valido_redirige_a_gallery` y añadir los tests nuevos en `tests/test_routes.py`:

El archivo completo de tests/test_routes.py debe quedar así:

```python
import io
from pathlib import Path
from PIL import Image


def make_jpeg_bytes(size=(100, 80), color=(200, 100, 50)):
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)
    return buf


def test_index_devuelve_200(client):
    resp = client.get("/")
    assert resp.status_code == 200


def test_upload_get_devuelve_200(client):
    resp = client.get("/upload")
    assert resp.status_code == 200


def test_upload_sin_archivo_redirige_con_mensaje(client):
    resp = client.post("/upload", data={},
                       content_type="multipart/form-data",
                       follow_redirects=True)
    assert b"No se seleccion" in resp.data


def test_upload_extension_invalida_redirige_con_mensaje(client):
    data = {"image": (io.BytesIO(b"fake gif data"), "test.gif")}
    resp = client.post("/upload", data=data,
                       content_type="multipart/form-data",
                       follow_redirects=True)
    assert b"Formato no permitido" in resp.data


def test_upload_jpeg_redirige_a_confirm(client):
    data = {"image": (make_jpeg_bytes(), "foto.jpg")}
    resp = client.post("/upload", data=data,
                       content_type="multipart/form-data")
    assert resp.status_code == 302
    assert "confirm" in resp.headers["Location"]


def test_upload_confirm_get_devuelve_200(client):
    data = {"image": (make_jpeg_bytes(), "foto.jpg")}
    client.post("/upload", data=data, content_type="multipart/form-data")
    resp = client.get("/upload/confirm")
    assert resp.status_code == 200


def test_upload_confirm_post_con_coords_redirige_a_gallery(client):
    data = {"image": (make_jpeg_bytes(), "foto.jpg")}
    client.post("/upload", data=data, content_type="multipart/form-data")
    resp = client.post("/upload/confirm",
                       data={"latitude": "40.4168", "longitude": "-3.7038"},
                       follow_redirects=True)
    assert resp.status_code == 200


def test_upload_confirm_post_sin_coords_redirige_a_gallery(client):
    data = {"image": (make_jpeg_bytes(), "foto.jpg")}
    client.post("/upload", data=data, content_type="multipart/form-data")
    resp = client.post("/upload/confirm",
                       data={"latitude": "", "longitude": ""},
                       follow_redirects=True)
    assert resp.status_code == 200


def test_upload_confirm_sin_sesion_redirige_a_upload(client):
    resp = client.get("/upload/confirm")
    assert resp.status_code == 302
    assert "upload" in resp.headers["Location"]


def test_gallery_vacia_devuelve_200(client):
    resp = client.get("/gallery")
    assert resp.status_code == 200
    assert b"No hay" in resp.data


def test_export_mes_sin_imagenes(client):
    resp = client.get("/export/2026-01")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["exported"] == 0


def test_export_formato_invalido_devuelve_400(client):
    resp = client.get("/export/mayo-2026")
    assert resp.status_code == 400
    data = resp.get_json()
    assert "error" in data
```

- [ ] **Step 2: Verificar que los tests nuevos fallan**

```bash
cd /home/jhonka17/proyectos/foto_logger
python -m pytest tests/test_routes.py -v 2>&1 | tail -20
```

Expected: los 5 tests nuevos fallan.

- [ ] **Step 3: Implementar routes.py**

Reemplazar el contenido completo de `app/routes.py`:

```python
import re
import uuid
import logging
from datetime import datetime
from pathlib import Path

from flask import (Blueprint, current_app, flash, jsonify, redirect,
                   render_template, request, send_from_directory, session,
                   url_for)
from PIL import Image

from app.database import (delete_image, get_all_images, get_image_by_filename,
                          get_images_by_month, insert_image)
from app.exporter import export_month
from app.image_processor import add_timestamp

bp = Blueprint("main", __name__)
logger = logging.getLogger(__name__)

_ALLOWED = {"jpg", "jpeg", "png", "webp"}
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def _allowed(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in _ALLOWED


def _parse_gps_exif(path):
    try:
        img = Image.open(path)
        exif = img.getexif()
        gps_ifd = exif.get_ifd(0x8825)
        if not gps_ifd:
            return None, None
        lat_dms = gps_ifd.get(2)
        lat_ref = gps_ifd.get(1)
        lon_dms = gps_ifd.get(4)
        lon_ref = gps_ifd.get(3)
        if not all([lat_dms, lat_ref, lon_dms, lon_ref]):
            return None, None

        def dms_to_dec(dms, ref):
            d, m, s = [float(x) for x in dms]
            dec = d + m / 60 + s / 3600
            if ref in ("S", "W"):
                dec = -dec
            return round(dec, 6)

        return dms_to_dec(lat_dms, lat_ref), dms_to_dec(lon_dms, lon_ref)
    except Exception:
        return None, None


@bp.route("/")
def index():
    return render_template("index.html")


@bp.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == "GET":
        return render_template("upload.html")

    file = request.files.get("image")
    if not file or file.filename == "":
        flash("No se seleccionó ningún archivo.")
        return redirect(url_for("main.upload"))

    if not _allowed(file.filename):
        flash("Formato no permitido. Usa JPG, PNG o WEBP.")
        return redirect(url_for("main.upload"))

    ext = file.filename.rsplit(".", 1)[1].lower()
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    name = f"{ts.replace(':', '-').replace(' ', '_')}_{uuid.uuid4().hex[:8]}.{ext}"

    orig_dir = Path(current_app.config["ORIGINAL_DIR"])
    orig_path = orig_dir / name

    try:
        file.save(str(orig_path))
    except Exception as exc:
        logger.error("Error guardando original: %s", exc)
        flash("Error al guardar la imagen.")
        return redirect(url_for("main.upload"))

    lat, lon = _parse_gps_exif(str(orig_path))

    session["pending_filename"] = name
    session["pending_ts"] = ts
    session["pending_lat"] = lat
    session["pending_lon"] = lon
    session["gps_detected"] = lat is not None

    return redirect(url_for("main.upload_confirm"))


@bp.route("/upload/confirm", methods=["GET", "POST"])
def upload_confirm():
    if "pending_filename" not in session:
        return redirect(url_for("main.upload"))

    if request.method == "GET":
        return render_template(
            "confirm.html",
            gps_detected=session.get("gps_detected"),
            lat=session.get("pending_lat"),
            lon=session.get("pending_lon"),
        )

    name = session.pop("pending_filename")
    ts = session.pop("pending_ts")
    session.pop("pending_lat", None)
    session.pop("pending_lon", None)
    session.pop("gps_detected", None)

    lat_str = request.form.get("latitude", "").strip()
    lon_str = request.form.get("longitude", "").strip()

    latitude = None
    longitude = None
    try:
        if lat_str:
            latitude = float(lat_str)
        if lon_str:
            longitude = float(lon_str)
    except ValueError:
        flash("Coordenadas inválidas.")
        return redirect(url_for("main.gallery"))

    orig_dir = Path(current_app.config["ORIGINAL_DIR"])
    proc_dir = Path(current_app.config["PROCESSED_DIR"])
    db_path = current_app.config["DB_PATH"]

    try:
        add_timestamp(
            str(orig_dir / name),
            str(proc_dir / name),
            timestamp=ts,
            latitude=latitude,
            longitude=longitude,
        )
        insert_image(
            filename=name,
            original_path=str(orig_dir / name),
            processed_path=str(proc_dir / name),
            created_at=ts,
            processed_at=ts,
            latitude=latitude,
            longitude=longitude,
            db_path=db_path,
        )
    except Exception as exc:
        logger.error("Error procesando imagen: %s", exc)
        Path(orig_dir / name).unlink(missing_ok=True)
        flash("Error al procesar la imagen.")
        return redirect(url_for("main.upload"))

    return redirect(url_for("main.gallery"))


@bp.route("/gallery")
def gallery():
    images = get_all_images(db_path=current_app.config["DB_PATH"])
    return render_template("gallery.html", images=images)


@bp.route("/images/<filename>")
def serve_image(filename):
    return send_from_directory(current_app.config["PROCESSED_DIR"], filename)


@bp.route("/delete/<filename>", methods=["POST"])
def delete(filename):
    db_path = current_app.config["DB_PATH"]
    orig_dir = Path(current_app.config["ORIGINAL_DIR"])
    proc_dir = Path(current_app.config["PROCESSED_DIR"])

    img = get_image_by_filename(filename, db_path=db_path)
    if img:
        Path(img["original_path"]).unlink(missing_ok=True)
        Path(img["processed_path"]).unlink(missing_ok=True)
        delete_image(filename, db_path=db_path)

    return redirect(url_for("main.gallery"))


@bp.route("/export/<year_month>")
def export(year_month):
    if not _MONTH_RE.match(year_month):
        return jsonify({"error": f"Formato inválido: '{year_month}'. Use YYYY-MM."}), 400

    db_path = current_app.config["DB_PATH"]
    export_dir = current_app.config["EXPORT_DIR"]
    images = get_images_by_month(year_month, db_path=db_path)

    if not images:
        return jsonify({"exported": 0, "message": "No hay imágenes para ese mes."})

    try:
        count, dest = export_month(year_month, images, export_dir)
        return jsonify({"exported": count, "path": dest})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.error("Error exportando: %s", exc)
        return jsonify({"error": "Error interno al exportar."}), 500
```

- [ ] **Step 4: Verificar que todos los tests de rutas pasan**

```bash
cd /home/jhonka17/proyectos/foto_logger
python -m pytest tests/test_routes.py -v
```

Expected: todos pasan (12 tests).

- [ ] **Step 5: Verificar suite completa**

```bash
cd /home/jhonka17/proyectos/foto_logger
python -m pytest tests/ -v
```

Expected: todos pasan.

- [ ] **Step 6: Commit**

```bash
cd /home/jhonka17/proyectos/foto_logger
git add app/routes.py tests/test_routes.py
git commit -m "feat: two-step upload with EXIF GPS detection and delete route"
```

---

### Task 4: routes.py — test de eliminación

**Files:**
- Modify: `tests/test_routes.py`

- [ ] **Step 1: Añadir test de eliminación al final de tests/test_routes.py**

```python
def test_delete_elimina_registro_db(client, app):
    from app.database import insert_image, get_all_images

    db_path = app.config["DB_PATH"]
    orig_path = Path(app.config["ORIGINAL_DIR"]) / "del_test.jpg"
    proc_path = Path(app.config["PROCESSED_DIR"]) / "del_test.jpg"
    orig_path.write_bytes(b"x")
    proc_path.write_bytes(b"x")

    insert_image("del_test.jpg", str(orig_path), str(proc_path),
                 "2026-05-06 10:00:00", "2026-05-06 10:00:00",
                 db_path=db_path)

    resp = client.post("/delete/del_test.jpg", follow_redirects=True)
    assert resp.status_code == 200

    rows = get_all_images(db_path=db_path)
    assert not any(r["filename"] == "del_test.jpg" for r in rows)
    assert not orig_path.exists()
    assert not proc_path.exists()


def test_delete_filename_inexistente_no_falla(client):
    resp = client.post("/delete/no_existe.jpg", follow_redirects=True)
    assert resp.status_code == 200
```

- [ ] **Step 2: Verificar que los tests pasan**

```bash
cd /home/jhonka17/proyectos/foto_logger
python -m pytest tests/test_routes.py -v 2>&1 | tail -20
```

Expected: todos pasan incluyendo los 2 nuevos.

- [ ] **Step 3: Commit**

```bash
cd /home/jhonka17/proyectos/foto_logger
git add tests/test_routes.py
git commit -m "test: add delete route tests"
```

---

### Task 5: Templates y CSS

**Files:**
- Create: `templates/confirm.html`
- Modify: `templates/gallery.html`
- Modify: `static/styles.css`

- [ ] **Step 1: Crear templates/confirm.html**

```html
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>Confirmar ubicación — foto_logger</title>
  <link rel="stylesheet" href="/static/styles.css">
</head>
<body>
  <h1>Confirmar ubicación</h1>
  <nav>
    <a href="/">Inicio</a>
    <a href="/gallery">Galería</a>
  </nav>

  {% if gps_detected %}
  <p class="gps-notice">GPS detectado en la imagen — puedes usar estas coordenadas o modificarlas.</p>
  {% else %}
  <p>Puedes agregar coordenadas a esta imagen (opcional).</p>
  {% endif %}

  <form method="POST">
    <label for="latitude">Latitud:</label><br>
    <input id="latitude" type="text" name="latitude"
           value="{{ lat if lat is not none else '' }}"
           placeholder="ej: 40.4168"><br><br>
    <label for="longitude">Longitud:</label><br>
    <input id="longitude" type="text" name="longitude"
           value="{{ lon if lon is not none else '' }}"
           placeholder="ej: -3.7038"><br><br>
    <button type="submit">Procesar imagen</button>
  </form>

  <p><small>Deja los campos vacíos para guardar sin ubicación.</small></p>
</body>
</html>
```

- [ ] **Step 2: Actualizar templates/gallery.html**

Reemplazar el contenido completo:

```html
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>Galería — foto_logger</title>
  <link rel="stylesheet" href="/static/styles.css">
</head>
<body>
  <h1>Galería</h1>
  <nav>
    <a href="/upload">Subir imagen</a>
    <a href="/">Inicio</a>
  </nav>

  {% if images %}
  <div class="gallery">
    {% for img in images %}
    <div class="card">
      <img src="/images/{{ img.filename }}" alt="{{ img.filename }}">
      <p class="meta">{{ img.created_at }}</p>
      {% if img.latitude is not none and img.longitude is not none %}
      <p class="coords">{{ img.latitude }}, {{ img.longitude }}</p>
      {% endif %}
      <p class="filename">{{ img.filename }}</p>
      <form method="POST" action="/delete/{{ img.filename }}"
            onsubmit="return confirm('¿Eliminar esta imagen?')">
        <button type="submit" class="btn-delete">Eliminar</button>
      </form>
    </div>
    {% endfor %}
  </div>
  {% else %}
  <p>No hay imágenes todavía. <a href="/upload">Sube la primera.</a></p>
  {% endif %}
</body>
</html>
```

- [ ] **Step 3: Actualizar static/styles.css**

Añadir al final de `static/styles.css`:

```css
.btn-delete {
  background: #cc0000;
  color: #fff;
  border: none;
  padding: 0.4rem 0.8rem;
  cursor: pointer;
  font-size: 0.85rem;
  border-radius: 4px;
  margin-top: 0.5rem;
  width: 100%;
}
.btn-delete:hover { background: #aa0000; }

.card .coords {
  font-size: 0.8rem;
  color: #444;
  margin: 0.2rem 0 0;
  font-family: monospace;
}

.gps-notice {
  background: #e8f5e9;
  border: 1px solid #a5d6a7;
  padding: 0.75rem;
  border-radius: 4px;
  margin-bottom: 1rem;
  color: #1b5e20;
}

form input[type="text"] {
  padding: 0.4rem;
  border: 1px solid #ccc;
  border-radius: 4px;
  font-size: 1rem;
  width: 220px;
  margin-top: 0.25rem;
}
```

- [ ] **Step 4: Verificar suite completa**

```bash
cd /home/jhonka17/proyectos/foto_logger
python -m pytest tests/ -v
```

Expected: todos pasan.

- [ ] **Step 5: Commit**

```bash
cd /home/jhonka17/proyectos/foto_logger
git add templates/confirm.html templates/gallery.html static/styles.css
git commit -m "feat: add confirm template, delete button in gallery, coordinates display and styles"
```

---

### Task 6: Smoke test y documentación

**Files:**
- Modify: `CHANGELOG.md`
- Modify: `docs/obsidian/02_usage.md`
- Modify: `docs/obsidian/00_overview.md`

- [ ] **Step 1: Verificar suite completa una última vez**

```bash
cd /home/jhonka17/proyectos/foto_logger
python -m pytest tests/ -v
```

Expected: todos pasan (mínimo 28 tests).

- [ ] **Step 2: Arrancar el servidor y verificar manualmente**

```bash
cd /home/jhonka17/proyectos/foto_logger
python app/main.py &
```

Verificar:
- GET http://127.0.0.1:5000/upload → muestra formulario
- POST /upload con JPEG → redirige a /upload/confirm
- GET /upload/confirm → muestra campos lat/lng editables
- POST /upload/confirm con coords → redirige a /gallery con imagen procesada
- Imagen procesada tiene timestamp (derecha) y coords (izquierda)
- Botón "Eliminar" visible en cada card
- Clic "Eliminar" → confirmación del navegador → imagen eliminada de galería

```bash
kill %1  # detener servidor
```

- [ ] **Step 3: Actualizar CHANGELOG.md**

Añadir nueva sección al inicio (después de la línea `# Changelog — foto_logger`):

```markdown
## v0.2 — 2026-05-06

### Funcionalidades añadidas

- **Coordenadas GPS en imagen**: las coordenadas se inscriben en la esquina inferior izquierda con el mismo estilo que el timestamp (texto blanco, fondo semitransparente negro)
- **Detección EXIF**: si la imagen contiene metadatos GPS, se detectan automáticamente y se pre-rellenan en el formulario de confirmación
- **Flujo de confirmación de dos pasos**: POST /upload guarda el original y redirige a /upload/confirm donde el usuario puede editar o ingresar coordenadas antes de procesar
- **Coordenadas en base de datos**: columnas `latitude` y `longitude` (REAL) añadidas a la tabla `images`, compatibles con bases de datos existentes (migración automática)
- **Botón Eliminar en galería**: cada imagen muestra un botón "Eliminar" que elimina el original, el procesado y el registro en DB
- **Coordenadas en galería**: si una imagen tiene coordenadas, se muestran bajo la fecha en formato `lat, lon`

### Tests añadidos

- 5 tests nuevos en test_database.py (coordenadas, delete_image, get_image_by_filename)
- 2 tests nuevos en test_image_processor.py (inscripción de coords)
- 7 tests nuevos en test_routes.py (/upload/confirm, /delete)
```

- [ ] **Step 4: Commit final**

```bash
cd /home/jhonka17/proyectos/foto_logger
git add CHANGELOG.md docs/obsidian/
git commit -m "docs: update changelog and obsidian docs for v0.2"
```
