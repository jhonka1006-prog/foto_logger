# foto_logger v0.1 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construir una aplicación web local Flask que suba imágenes, les inserte un timestamp en la esquina inferior derecha con Pillow, registre metadatos en SQLite y permita exportar por mes.

**Architecture:** Proceso Flask único con backend modular (database.py, image_processor.py, exporter.py). Las rutas leen su configuración de `current_app.config` para ser testeables con client de prueba. Entry point: `python app/main.py` desde la raíz del proyecto.

**Tech Stack:** Python 3.14, Flask ≥ 3.0, Pillow 11.x (ya instalado), SQLite (stdlib), pytest ≥ 8.0, HTML/CSS sin frameworks JS.

---

## File Map

| Archivo | Responsabilidad |
|---|---|
| `app/__init__.py` | Paquete vacío |
| `app/main.py` | Factory `create_app()` + entry point |
| `app/routes.py` | Todas las rutas HTTP (`Blueprint`) |
| `app/database.py` | CRUD SQLite; acepta `db_path` opcional |
| `app/image_processor.py` | Añadir timestamp con Pillow |
| `app/exporter.py` | Copia mensual de imágenes |
| `templates/index.html` | Página principal |
| `templates/upload.html` | Formulario de subida |
| `templates/gallery.html` | Galería de imágenes procesadas |
| `static/styles.css` | CSS mínimo |
| `tests/conftest.py` | Fixtures pytest + app de prueba |
| `tests/test_database.py` | Tests unitarios de database.py |
| `tests/test_image_processor.py` | Tests unitarios de image_processor.py |
| `tests/test_exporter.py` | Tests unitarios de exporter.py |
| `tests/test_routes.py` | Tests de integración vía Flask test client |
| `requirements.txt` | Dependencias |
| `docs/obsidian/` | 5 archivos de documentación |

---

## Task 1: Scaffolding del proyecto

**Files:**
- Create: `app/__init__.py`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`
- Create: `requirements.txt`
- Create: `README.md`
- Create: `CHANGELOG.md`
- Directories: `data/images_original/`, `data/images_processed/`, `data/exports/`

- [ ] **Step 1: Crear directorios**

```bash
cd /home/jhonka17/Documentos/Proyectos/foto_logger
mkdir -p app templates static data/images_original data/images_processed data/exports tests docs/obsidian
```

- [ ] **Step 2: Crear archivos vacíos de paquete**

```bash
touch app/__init__.py tests/__init__.py
```

- [ ] **Step 3: Crear requirements.txt**

Contenido exacto de `requirements.txt`:
```
flask>=3.0.0
pillow>=11.0.0
pytest>=8.0.0
```

- [ ] **Step 4: Instalar dependencias**

```bash
pip3 install flask pytest
```

Salida esperada: `Successfully installed flask-X.X.X ...`

- [ ] **Step 5: Crear tests/conftest.py**

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from app.main import create_app


@pytest.fixture
def app(tmp_path):
    (tmp_path / "orig").mkdir()
    (tmp_path / "proc").mkdir()
    (tmp_path / "exports").mkdir()
    test_app = create_app({
        "TESTING": True,
        "DB_PATH": str(tmp_path / "test.db"),
        "ORIGINAL_DIR": str(tmp_path / "orig"),
        "PROCESSED_DIR": str(tmp_path / "proc"),
        "EXPORT_DIR": str(tmp_path / "exports"),
    })
    yield test_app


@pytest.fixture
def client(app):
    return app.test_client()
```

- [ ] **Step 6: Crear README.md**

```markdown
# foto_logger v0.1

Aplicación web local para registrar imágenes con timestamp automático.

## Requisitos

- Python 3.14+
- pip3 install -r requirements.txt

## Uso

```bash
python app/main.py
```

Abrir http://127.0.0.1:5000
```

- [ ] **Step 7: Crear CHANGELOG.md**

```markdown
# Changelog

## v0.1 — 2026-05-05

- Versión inicial
- Subida de imágenes con timestamp automático
- Galería básica ordenada por fecha
- Exportación mensual
- Registro en SQLite
```

- [ ] **Step 8: Commit inicial**

```bash
cd /home/jhonka17/Documentos/Proyectos/foto_logger
git init
git add requirements.txt README.md CHANGELOG.md app/__init__.py tests/__init__.py tests/conftest.py
git commit -m "chore: scaffolding inicial foto_logger v0.1"
```

---

## Task 2: database.py (TDD)

**Files:**
- Create: `tests/test_database.py`
- Create: `app/database.py`

- [ ] **Step 1: Escribir tests/test_database.py (deben fallar)**

```python
import pytest
from app.database import init_db, insert_image, get_all_images, get_images_by_month


@pytest.fixture
def db(tmp_path):
    db_path = str(tmp_path / "test.db")
    init_db(db_path=db_path)
    return db_path


def test_init_crea_tabla(db):
    import sqlite3
    conn = sqlite3.connect(db)
    tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    conn.close()
    assert ("images",) in tables


def test_insert_y_get_all(db):
    insert_image("foto.jpg", "/orig/foto.jpg", "/proc/foto.jpg",
                 "2026-05-05 10:00:00", "2026-05-05 10:00:00", db_path=db)
    rows = get_all_images(db_path=db)
    assert len(rows) == 1
    assert rows[0]["filename"] == "foto.jpg"
    assert rows[0]["original_path"] == "/orig/foto.jpg"


def test_get_all_ordenado_desc(db):
    insert_image("a.jpg", "/orig/a.jpg", "/proc/a.jpg",
                 "2026-05-05 09:00:00", "2026-05-05 09:00:00", db_path=db)
    insert_image("b.jpg", "/orig/b.jpg", "/proc/b.jpg",
                 "2026-05-05 11:00:00", "2026-05-05 11:00:00", db_path=db)
    rows = get_all_images(db_path=db)
    assert rows[0]["filename"] == "b.jpg"


def test_get_by_month_filtra_correctamente(db):
    insert_image("may.jpg", "/orig/may.jpg", "/proc/may.jpg",
                 "2026-05-10 08:00:00", "2026-05-10 08:00:00", db_path=db)
    insert_image("jun.jpg", "/orig/jun.jpg", "/proc/jun.jpg",
                 "2026-06-01 08:00:00", "2026-06-01 08:00:00", db_path=db)
    rows = get_images_by_month("2026-05", db_path=db)
    assert len(rows) == 1
    assert rows[0]["filename"] == "may.jpg"


def test_get_by_month_vacio(db):
    rows = get_images_by_month("2099-01", db_path=db)
    assert rows == []
```

- [ ] **Step 2: Ejecutar tests — verificar que fallan**

```bash
cd /home/jhonka17/Documentos/Proyectos/foto_logger
python -m pytest tests/test_database.py -v
```

Salida esperada: `ERROR` o `ImportError` (database.py no existe aún).

- [ ] **Step 3: Implementar app/database.py**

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
    conn.close()


def insert_image(filename, original_path, processed_path,
                 created_at, processed_at, db_path=None):
    conn = get_connection(db_path)
    conn.execute(
        """INSERT INTO images
           (filename, original_path, processed_path, created_at, processed_at)
           VALUES (?, ?, ?, ?, ?)""",
        (filename, original_path, processed_path, created_at, processed_at)
    )
    conn.commit()
    conn.close()


def get_all_images(db_path=None):
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT * FROM images ORDER BY created_at DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_images_by_month(year_month, db_path=None):
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT * FROM images WHERE created_at LIKE ? ORDER BY created_at DESC",
        (f"{year_month}%",)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
```

- [ ] **Step 4: Ejecutar tests — verificar que pasan**

```bash
python -m pytest tests/test_database.py -v
```

Salida esperada: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add app/database.py tests/test_database.py
git commit -m "feat: database.py con CRUD SQLite (TDD)"
```

---

## Task 3: image_processor.py (TDD)

**Files:**
- Create: `tests/test_image_processor.py`
- Create: `app/image_processor.py`

- [ ] **Step 1: Escribir tests/test_image_processor.py (deben fallar)**

```python
import tempfile
from pathlib import Path
from PIL import Image
from app.image_processor import add_timestamp


def make_test_image(path, size=(200, 150), color=(120, 180, 60)):
    img = Image.new("RGB", size, color=color)
    img.save(str(path))


def test_add_timestamp_crea_archivo(tmp_path):
    src = tmp_path / "input.jpg"
    dst = tmp_path / "output.jpg"
    make_test_image(src)
    add_timestamp(str(src), str(dst))
    assert dst.exists()


def test_add_timestamp_devuelve_timestamp_usado(tmp_path):
    src = tmp_path / "input.jpg"
    dst = tmp_path / "output.jpg"
    make_test_image(src)
    result = add_timestamp(str(src), str(dst), timestamp="2026-05-05 10:30:00")
    assert result == "2026-05-05 10:30:00"


def test_add_timestamp_imagen_valida(tmp_path):
    src = tmp_path / "input.jpg"
    dst = tmp_path / "output.jpg"
    make_test_image(src, size=(400, 300))
    add_timestamp(str(src), str(dst))
    out = Image.open(str(dst))
    assert out.size == (400, 300)


def test_add_timestamp_acepta_png(tmp_path):
    src = tmp_path / "input.png"
    dst = tmp_path / "output.png"
    img = Image.new("RGBA", (200, 150), color=(100, 100, 200, 255))
    img.save(str(src))
    add_timestamp(str(src), str(dst))
    assert dst.exists()
```

- [ ] **Step 2: Ejecutar tests — verificar que fallan**

```bash
python -m pytest tests/test_image_processor.py -v
```

Salida esperada: `ImportError` (image_processor.py no existe).

- [ ] **Step 3: Implementar app/image_processor.py**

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
    return ImageFont.load_default()


def add_timestamp(input_path, output_path, timestamp=None):
    if timestamp is None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    img = Image.open(input_path).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font_size = max(18, img.width // 30)
    font = _get_font(font_size)

    bbox = draw.textbbox((0, 0), timestamp, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]

    pad = 10
    x = img.width - text_w - pad * 2
    y = img.height - text_h - pad * 2

    draw.rectangle(
        [x - pad, y - pad, x + text_w + pad, y + text_h + pad],
        fill=(0, 0, 0, 160)
    )
    draw.text((x, y), timestamp, font=font, fill=(255, 255, 255, 255))

    result = Image.alpha_composite(img, overlay).convert("RGB")
    result.save(str(output_path))
    logger.info("Processed: %s → %s", input_path, output_path)
    return timestamp
```

- [ ] **Step 4: Ejecutar tests — verificar que pasan**

```bash
python -m pytest tests/test_image_processor.py -v
```

Salida esperada: `4 passed`

- [ ] **Step 5: Commit**

```bash
git add app/image_processor.py tests/test_image_processor.py
git commit -m "feat: image_processor.py con timestamp Pillow (TDD)"
```

---

## Task 4: exporter.py (TDD)

**Files:**
- Create: `tests/test_exporter.py`
- Create: `app/exporter.py`

- [ ] **Step 1: Escribir tests/test_exporter.py (deben fallar)**

```python
import pytest
from pathlib import Path
from app.exporter import export_month


def make_fake_image(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(b"fake image data")


def test_export_copia_archivos(tmp_path):
    proc = tmp_path / "processed"
    exports = tmp_path / "exports"
    proc.mkdir()

    img_path = proc / "foto.jpg"
    make_fake_image(str(img_path))

    images = [{"filename": "foto.jpg", "processed_path": str(img_path)}]
    count, dest = export_month("2026-05", images, str(exports))

    assert count == 1
    assert (Path(dest) / "foto.jpg").exists()


def test_export_crea_directorio_mes(tmp_path):
    exports = tmp_path / "exports"
    proc = tmp_path / "processed"
    proc.mkdir()

    img_path = proc / "x.jpg"
    make_fake_image(str(img_path))

    images = [{"filename": "x.jpg", "processed_path": str(img_path)}]
    count, dest = export_month("2026-06", images, str(exports))

    assert Path(dest).name == "2026-06"
    assert Path(dest).exists()


def test_export_ignora_archivos_faltantes(tmp_path):
    exports = tmp_path / "exports"
    images = [{"filename": "ghost.jpg", "processed_path": "/no/existe/ghost.jpg"}]
    count, dest = export_month("2026-05", images, str(exports))
    assert count == 0


def test_export_formato_invalido_lanza_error(tmp_path):
    with pytest.raises(ValueError):
        export_month("mayo-2026", [], str(tmp_path))
```

- [ ] **Step 2: Ejecutar tests — verificar que fallan**

```bash
python -m pytest tests/test_exporter.py -v
```

Salida esperada: `ImportError` (exporter.py no existe).

- [ ] **Step 3: Implementar app/exporter.py**

```python
import re
import shutil
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def export_month(year_month, images, export_base):
    if not _MONTH_RE.match(year_month):
        raise ValueError(f"Formato inválido: '{year_month}'. Use YYYY-MM.")

    dest_dir = Path(export_base) / year_month
    dest_dir.mkdir(parents=True, exist_ok=True)

    count = 0
    for img in images:
        src = Path(img["processed_path"])
        if src.exists():
            shutil.copy2(str(src), str(dest_dir / src.name))
            count += 1
        else:
            logger.warning("Archivo no encontrado: %s", src)

    return count, str(dest_dir)
```

- [ ] **Step 4: Ejecutar tests — verificar que pasan**

```bash
python -m pytest tests/test_exporter.py -v
```

Salida esperada: `4 passed`

- [ ] **Step 5: Commit**

```bash
git add app/exporter.py tests/test_exporter.py
git commit -m "feat: exporter.py con exportación mensual (TDD)"
```

---

## Task 5: Flask app — main.py + routes.py (TDD)

**Files:**
- Create: `tests/test_routes.py`
- Create: `app/main.py`
- Create: `app/routes.py`

- [ ] **Step 1: Escribir tests/test_routes.py (deben fallar)**

```python
import io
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


def test_upload_jpeg_valido_redirige_a_gallery(client):
    data = {"image": (make_jpeg_bytes(), "foto.jpg")}
    resp = client.post("/upload", data=data,
                       content_type="multipart/form-data",
                       follow_redirects=True)
    assert resp.status_code == 200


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

- [ ] **Step 2: Ejecutar tests — verificar que fallan**

```bash
python -m pytest tests/test_routes.py -v
```

Salida esperada: `ImportError` (main.py no existe).

- [ ] **Step 3: Implementar app/main.py**

```python
import sys
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BASE_DIR))

from flask import Flask


def create_app(config=None):
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )
    app.secret_key = "foto_logger_v01_secret"

    app.config["DB_PATH"] = str(BASE_DIR / "data" / "database.db")
    app.config["ORIGINAL_DIR"] = str(BASE_DIR / "data" / "images_original")
    app.config["PROCESSED_DIR"] = str(BASE_DIR / "data" / "images_processed")
    app.config["EXPORT_DIR"] = str(BASE_DIR / "data" / "exports")

    if config:
        app.config.update(config)

    for key in ("ORIGINAL_DIR", "PROCESSED_DIR", "EXPORT_DIR"):
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)

    from app.database import init_db
    init_db(db_path=app.config["DB_PATH"])

    from app.routes import bp
    app.register_blueprint(bp)

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, host="127.0.0.1", port=5000)
```

- [ ] **Step 4: Implementar app/routes.py**

```python
import uuid
import logging
from datetime import datetime
from pathlib import Path

from flask import (Blueprint, current_app, flash, jsonify, redirect,
                   render_template, request, send_from_directory, url_for)

from app.database import get_all_images, get_images_by_month, insert_image
from app.exporter import export_month
from app.image_processor import add_timestamp

bp = Blueprint("main", __name__)
logger = logging.getLogger(__name__)

_ALLOWED = {"jpg", "jpeg", "png", "webp"}


def _allowed(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in _ALLOWED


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
    proc_dir = Path(current_app.config["PROCESSED_DIR"])
    db_path = current_app.config["DB_PATH"]

    try:
        file.save(str(orig_dir / name))
        add_timestamp(str(orig_dir / name), str(proc_dir / name), timestamp=ts)
        insert_image(
            filename=name,
            original_path=str(orig_dir / name),
            processed_path=str(proc_dir / name),
            created_at=ts,
            processed_at=ts,
            db_path=db_path,
        )
    except Exception as exc:
        logger.error("Error procesando imagen: %s", exc)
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


@bp.route("/export/<year_month>")
def export(year_month):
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

- [ ] **Step 5: Ejecutar todos los tests — verificar que pasan**

```bash
python -m pytest tests/ -v
```

Salida esperada: `17 passed` (5 database + 4 image_processor + 4 exporter + 8 routes)

- [ ] **Step 6: Commit**

```bash
git add app/main.py app/routes.py tests/test_routes.py
git commit -m "feat: Flask app con rutas upload/gallery/export (TDD)"
```

---

## Task 6: Templates HTML

**Files:**
- Create: `templates/index.html`
- Create: `templates/upload.html`
- Create: `templates/gallery.html`

- [ ] **Step 1: Crear templates/index.html**

```html
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>foto_logger</title>
  <link rel="stylesheet" href="/static/styles.css">
</head>
<body>
  <h1>foto_logger</h1>
  <nav>
    <a href="/upload">Subir imagen</a>
    <a href="/gallery">Galería</a>
  </nav>
  <p>Registra tus imágenes con fecha y hora automática.</p>
</body>
</html>
```

- [ ] **Step 2: Crear templates/upload.html**

```html
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>Subir imagen — foto_logger</title>
  <link rel="stylesheet" href="/static/styles.css">
</head>
<body>
  <h1>Subir imagen</h1>

  {% with messages = get_flashed_messages() %}
  {% if messages %}
  <ul class="messages">
    {% for msg in messages %}<li>{{ msg }}</li>{% endfor %}
  </ul>
  {% endif %}
  {% endwith %}

  <form method="POST" enctype="multipart/form-data">
    <label for="image">Seleccionar imagen (JPG, PNG, WEBP):</label><br>
    <input id="image" type="file" name="image"
           accept=".jpg,.jpeg,.png,.webp" required>
    <br><br>
    <button type="submit">Subir y procesar</button>
  </form>

  <p><a href="/">← Volver</a></p>
</body>
</html>
```

- [ ] **Step 3: Crear templates/gallery.html**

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
      <p class="filename">{{ img.filename }}</p>
    </div>
    {% endfor %}
  </div>
  {% else %}
  <p>No hay imágenes todavía. <a href="/upload">Sube la primera.</a></p>
  {% endif %}
</body>
</html>
```

- [ ] **Step 4: Commit**

```bash
git add templates/
git commit -m "feat: templates HTML para index, upload y gallery"
```

---

## Task 7: CSS

**Files:**
- Create: `static/styles.css`

- [ ] **Step 1: Crear static/styles.css**

```css
*, *::before, *::after { box-sizing: border-box; }

body {
  font-family: sans-serif;
  max-width: 1100px;
  margin: 0 auto;
  padding: 1.5rem;
  background: #f5f5f5;
  color: #222;
}

h1 { margin-bottom: 0.5rem; }

nav { margin-bottom: 1.5rem; }
nav a { margin-right: 1rem; color: #0066cc; text-decoration: none; }
nav a:hover { text-decoration: underline; }

.messages { color: #c00; padding: 0; list-style: none; }
.messages li { background: #fff0f0; border: 1px solid #fcc; padding: 0.5rem; margin-bottom: 0.5rem; }

form label { font-weight: bold; }
form input[type="file"] { display: block; margin: 0.5rem 0; }
form button {
  background: #0066cc;
  color: #fff;
  border: none;
  padding: 0.5rem 1.2rem;
  cursor: pointer;
  font-size: 1rem;
  border-radius: 4px;
}
form button:hover { background: #0055aa; }

.gallery {
  display: flex;
  flex-wrap: wrap;
  gap: 1rem;
  margin-top: 1rem;
}

.card {
  background: #fff;
  border: 1px solid #ddd;
  border-radius: 6px;
  padding: 0.75rem;
  max-width: 320px;
}

.card img {
  width: 100%;
  height: auto;
  display: block;
  border-radius: 4px;
}

.card .meta { font-size: 0.85rem; color: #555; margin: 0.4rem 0 0; }
.card .filename { font-size: 0.75rem; color: #888; margin: 0.2rem 0 0; word-break: break-all; }
```

- [ ] **Step 2: Commit**

```bash
git add static/styles.css
git commit -m "feat: CSS mínimo para galería y formulario"
```

---

## Task 8: Smoke test end-to-end

- [ ] **Step 1: Ejecutar todos los tests automatizados**

```bash
cd /home/jhonka17/Documentos/Proyectos/foto_logger
python -m pytest tests/ -v
```

Salida esperada: todos los tests en `passed`. Si alguno falla, corregir antes de continuar.

- [ ] **Step 2: Arrancar el servidor**

```bash
python app/main.py
```

Salida esperada:
```
 * Running on http://127.0.0.1:5000
 * Debug mode: on
```

- [ ] **Step 3: Verificar página principal**

Abrir http://127.0.0.1:5000 — debe mostrar "foto_logger" con links de navegación.

- [ ] **Step 4: Subir una imagen de prueba**

- Ir a http://127.0.0.1:5000/upload
- Seleccionar cualquier JPG o PNG del sistema
- Hacer clic en "Subir y procesar"
- Verificar que redirige a la galería y la imagen aparece con el timestamp visible

- [ ] **Step 5: Verificar archivos creados**

```bash
ls data/images_original/
ls data/images_processed/
```

Ambos directorios deben contener el archivo subido.

- [ ] **Step 6: Verificar base de datos**

```bash
python3 -c "
import sqlite3
conn = sqlite3.connect('data/database.db')
rows = conn.execute('SELECT id, filename, created_at FROM images').fetchall()
for r in rows: print(r)
"
```

Salida esperada: una fila con el nombre de archivo y el timestamp.

- [ ] **Step 7: Probar exportación mensual**

```bash
# Sustituir 2026-05 por el mes actual si es diferente
curl http://127.0.0.1:5000/export/2026-05
```

Salida esperada: `{"exported": 1, "path": ".../data/exports/2026-05"}` (o el número de imágenes subidas).

```bash
ls data/exports/2026-05/
```

- [ ] **Step 8: Commit de smoke test**

```bash
git add .
git commit -m "test: smoke test end-to-end superado — v0.1 funcional"
```

---

## Task 9: Documentación Obsidian

**Files:**
- Create: `docs/obsidian/00_overview.md`
- Create: `docs/obsidian/01_setup.md`
- Create: `docs/obsidian/02_usage.md`
- Create: `docs/obsidian/03_architecture.md`
- Create: `docs/obsidian/CHANGELOG.md`

- [ ] **Step 1: Crear docs/obsidian/00_overview.md**

```markdown
# foto_logger — Overview

Aplicación web local para registrar imágenes fotográficas con timestamp automático.

## Qué hace

- Recibe imágenes vía formulario web (localhost:5000)
- Inserta fecha y hora en la esquina inferior derecha de cada imagen
- Guarda original y versión procesada por separado
- Registra metadatos en SQLite
- Permite exportar las imágenes de un mes a una carpeta organizada

## Qué NO hace

- No sube nada a internet
- No requiere cuenta ni autenticación
- No procesa video ni documentos

## Estado actual

v0.1 — funcional básico
```

- [ ] **Step 2: Crear docs/obsidian/01_setup.md**

```markdown
# Setup

## Requisitos

- Python 3.10 o superior
- pip3

## Instalación

```bash
cd /home/jhonka17/Documentos/Proyectos/foto_logger
pip3 install -r requirements.txt
```

## Arrancar el servidor

```bash
python app/main.py
```

Abrir: http://127.0.0.1:5000

## Ejecutar tests

```bash
python -m pytest tests/ -v
```
```

- [ ] **Step 3: Crear docs/obsidian/02_usage.md**

```markdown
# Uso

## Subir una imagen

1. Ir a http://127.0.0.1:5000/upload
2. Seleccionar un archivo JPG, PNG o WEBP
3. Hacer clic en "Subir y procesar"
4. La aplicación redirige automáticamente a la galería

## Ver la galería

- http://127.0.0.1:5000/gallery
- Las imágenes aparecen ordenadas de más reciente a más antigua
- Cada imagen muestra el timestamp que tiene inscrito

## Exportar imágenes de un mes

Abrir en el navegador:

```
http://127.0.0.1:5000/export/YYYY-MM
```

Ejemplo: `http://127.0.0.1:5000/export/2026-05`

Respuesta JSON:
```json
{"exported": 3, "path": "/home/.../data/exports/2026-05"}
```

Las imágenes se copian a `data/exports/YYYY-MM/`.
```

- [ ] **Step 4: Crear docs/obsidian/03_architecture.md**

```markdown
# Arquitectura

## Módulos

| Archivo | Rol |
|---|---|
| `app/main.py` | Factory de Flask, configura directorios y DB al arrancar |
| `app/routes.py` | Rutas HTTP. Lee configuración de `current_app.config` |
| `app/database.py` | CRUD SQLite. Acepta `db_path` opcional para tests |
| `app/image_processor.py` | Abre imagen con Pillow, dibuja timestamp en overlay RGBA |
| `app/exporter.py` | Copia archivos procesados a `data/exports/YYYY-MM/` |

## Flujo de subida

```
POST /upload
  → validar extensión
  → guardar original en data/images_original/
  → add_timestamp() → guardar en data/images_processed/
  → insert_image() en SQLite
  → redirect /gallery
```

## Rutas disponibles

| Método | Ruta | Descripción |
|---|---|---|
| GET | / | Página principal |
| GET/POST | /upload | Formulario de subida |
| GET | /gallery | Galería de imágenes |
| GET | /images/<filename> | Servir imagen procesada |
| GET | /export/<YYYY-MM> | Exportar mes → JSON |

## Datos

```
data/
  images_original/   # originales sin modificar
  images_processed/  # con timestamp inscrito
  exports/YYYY-MM/   # copias organizadas por mes
  database.db        # SQLite con tabla images
```
```

- [ ] **Step 5: Crear docs/obsidian/CHANGELOG.md**

```markdown
# Changelog

## v0.1 — 2026-05-05

### Añadido
- Servidor Flask local (127.0.0.1:5000)
- Subida de imágenes JPG, PNG, WEBP
- Inserción de timestamp (YYYY-MM-DD HH:MM:SS) en esquina inferior derecha
- Fondo semitransparente para legibilidad del texto
- Registro de metadatos en SQLite (tabla `images`)
- Galería ordenada por fecha descendente
- Exportación mensual vía `/export/YYYY-MM`
- Suite de tests automatizados con pytest
```

- [ ] **Step 6: Commit final**

```bash
git add docs/obsidian/
git commit -m "docs: documentación Obsidian completa para v0.1"
```

---

## Self-Review

**Cobertura del spec:**

| Requisito spec | Tarea que lo implementa |
|---|---|
| Servidor Flask localhost:5000 | Task 5 (main.py) |
| Subida de imágenes | Task 5 (routes.py POST /upload) |
| Timestamp esquina inferior derecha | Task 3 (image_processor.py) |
| Fondo semitransparente | Task 3 (image_processor.py, overlay RGBA) |
| Guardar original y procesada | Task 5 (routes.py, dos directorios) |
| Tabla images en SQLite | Task 2 (database.py) |
| Galería ordenada por fecha desc | Task 5 (routes.py GET /gallery) |
| Exportación mensual /export/YYYY-MM | Task 4 + Task 5 |
| Manejo de formatos inválidos | Task 5 (_allowed + flash messages) |
| Manejo de errores Pillow | Task 5 (try/except en upload) |
| Logs en consola | Tasks 3,4,5 (logging.getLogger) |
| Ejecutar con python app/main.py | Task 5 (if __name__ == "__main__") |
| Documentación Obsidian 5 archivos | Task 9 |
| requirements.txt | Task 1 |
| README.md + CHANGELOG.md | Task 1 + Task 9 |

**Sin placeholders, sin TBDs, sin "similar al task N".**

**Consistencia de tipos:**
- `db_path` es siempre `str` o `None` en todas las funciones de database.py
- `add_timestamp` devuelve siempre `str` (el timestamp usado)
- `export_month` devuelve siempre `(int, str)`
- Las rutas leen siempre de `current_app.config` — consistente entre routes.py y tests/conftest.py
