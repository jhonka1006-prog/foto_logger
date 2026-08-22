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
    nav = resp.data.split(b'<nav class="nav"', 1)[1].split(b"</nav>", 1)[0]
    assert nav.count(b'href="/gallery"') == 1
    assert nav.count(b'href="/upload"') == 1
    assert b'href="/mobile"' not in resp.data
    assert b"localStorage.getItem('fl-theme')" not in resp.data
    assert b"document.documentElement.dataset.theme='light'" in resp.data


def test_upload_sin_archivo_redirige_con_mensaje(client):
    resp = client.post(
        "/upload", data={}, content_type="multipart/form-data", follow_redirects=True
    )
    assert b"No se seleccion" in resp.data


def test_upload_extension_invalida_redirige_con_mensaje(client):
    data = {"image": (io.BytesIO(b"fake gif data"), "test.gif")}
    resp = client.post(
        "/upload", data=data, content_type="multipart/form-data", follow_redirects=True
    )
    assert b"Formato no permitido" in resp.data


def test_upload_jpeg_redirige_a_confirm(client):
    data = {"image": (make_jpeg_bytes(), "foto.jpg")}
    resp = client.post("/upload", data=data, content_type="multipart/form-data")
    assert resp.status_code == 302
    assert "confirm" in resp.headers["Location"]


def test_web_raw_is_accepted_and_stored_in_primary_image_backup(client, app, monkeypatch):
    response = client.post(
        "/upload",
        data={"image": (io.BytesIO(b"synthetic dng"), "capture.dng")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 302

    def fake_process(_source, destination, **_kwargs):
        Path(destination).write_bytes(b"processed jpeg")

    monkeypatch.setattr("app.routes.add_timestamp", fake_process)
    confirmed = client.post(
        "/upload/confirm",
        data={"latitude": "", "longitude": ""},
    )

    assert confirmed.status_code == 302
    from app.database import get_all_images

    record = get_all_images(app.config["DB_PATH"])[0]
    assert Path(record["original_path"]).parent == Path(app.config["ORIGINAL_IMAGE_DIR"])
    assert Path(record["original_path"]).suffix == ".dng"


def test_upload_confirm_get_devuelve_200(client):
    data = {"image": (make_jpeg_bytes(), "foto.jpg")}
    client.post("/upload", data=data, content_type="multipart/form-data")
    resp = client.get("/upload/confirm")
    assert resp.status_code == 200


def test_upload_confirm_post_con_coords_redirige_a_gallery(client):
    data = {"image": (make_jpeg_bytes(), "foto.jpg")}
    client.post("/upload", data=data, content_type="multipart/form-data")
    resp = client.post(
        "/upload/confirm",
        data={"latitude": "40.4168", "longitude": "-3.7038"},
        follow_redirects=True,
    )
    assert resp.status_code == 200


def test_upload_confirm_post_sin_coords_redirige_a_gallery(client):
    data = {"image": (make_jpeg_bytes(), "foto.jpg")}
    client.post("/upload", data=data, content_type="multipart/form-data")
    resp = client.post(
        "/upload/confirm", data={"latitude": "", "longitude": ""}, follow_redirects=True
    )
    assert resp.status_code == 200


def test_upload_confirm_sin_sesion_redirige_a_upload(client):
    resp = client.get("/upload/confirm")
    assert resp.status_code == 302
    assert "upload" in resp.headers["Location"]


def test_gallery_vacia_devuelve_200(client):
    resp = client.get("/gallery")
    assert resp.status_code == 200
    assert b"No hay" in resp.data
    assert b'aria-label="Mes anterior"' in resp.data
    assert b'aria-label="Mes siguiente"' in resp.data
    assert b"&#8249;" not in resp.data
    assert b"&#8250;" not in resp.data


def test_gallery_muestra_codigo_arriba_y_coordenadas_a_la_derecha(client, app):
    from app.database import insert_image

    original = Path(app.config["ORIGINAL_DIR"]) / "codigo.jpg"
    processed = Path(app.config["PROCESSED_DIR"]) / "codigo.jpg"
    original.write_bytes(b"original")
    processed.write_bytes(b"processed")
    insert_image(
        "codigo.jpg",
        str(original),
        str(processed),
        "2026-08-22 09:15:00",
        "2026-08-22 09:16:00",
        latitude=6.25944,
        longitude=-75.59236,
        photo_code="FL-20260822-ABC123",
        db_path=app.config["DB_PATH"],
    )

    resp = client.get("/gallery")

    assert resp.status_code == 200
    assert b'<div class="frame-id">FL-20260822-ABC123</div>' in resp.data
    assert b'class="stamp-meta"' in resp.data
    assert b'class="stamp-r"' in resp.data
    assert b'href="/mobile"' not in resp.data
    assert b"localStorage.getItem('fl-theme')" not in resp.data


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


def test_pdf_rechaza_densidad_no_numerica(client):
    resp = client.get("/pdf/2026-08?per_page=muchas")
    assert resp.status_code == 400
    assert "número válido" in resp.get_json()["error"]


def test_delete_elimina_registro_db(client, app):
    from app.database import get_all_images, insert_image

    db_path = app.config["DB_PATH"]
    orig_path = Path(app.config["ORIGINAL_DIR"]) / "del_test.jpg"
    proc_path = Path(app.config["PROCESSED_DIR"]) / "del_test.jpg"
    orig_path.write_bytes(b"x")
    proc_path.write_bytes(b"x")

    insert_image(
        "del_test.jpg",
        str(orig_path),
        str(proc_path),
        "2026-05-06 10:00:00",
        "2026-05-06 10:00:00",
        db_path=db_path,
    )

    resp = client.post("/delete/del_test.jpg", follow_redirects=True)
    assert resp.status_code == 200

    rows = get_all_images(db_path=db_path)
    assert not any(r["filename"] == "del_test.jpg" for r in rows)
    assert not orig_path.exists()
    assert not proc_path.exists()


def test_delete_filename_inexistente_no_falla(client):
    resp = client.post("/delete/no_existe.jpg", follow_redirects=True)
    assert resp.status_code == 200


def test_pdf_mes_sin_imagenes_devuelve_404(client):
    resp = client.get("/pdf/2099-01")
    assert resp.status_code == 404
    data = resp.get_json()
    assert "error" in data


def test_pdf_formato_invalido_devuelve_400(client):
    resp = client.get("/pdf/enero-2026")
    assert resp.status_code == 400
    data = resp.get_json()
    assert "error" in data


def test_pdf_con_imagenes_devuelve_pdf(client, app):
    import io as _io

    from PIL import Image as PILImage

    from app.database import insert_image

    # Crear imagen procesada real en disco
    proc_dir = app.config["PROCESSED_DIR"]
    img = PILImage.new("RGB", (100, 80), color=(200, 100, 50))
    buf = _io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)

    proc_path = str(__import__("pathlib").Path(proc_dir) / "pdf_test.jpg")
    PILImage.open(buf).save(proc_path)

    orig_dir = app.config["ORIGINAL_DIR"]
    orig_path = str(__import__("pathlib").Path(orig_dir) / "pdf_test.jpg")
    PILImage.new("RGB", (100, 80)).save(orig_path)

    insert_image(
        "pdf_test.jpg",
        orig_path,
        proc_path,
        "2026-05-06 12:00:00",
        "2026-05-06 12:00:00",
        db_path=app.config["DB_PATH"],
    )

    resp = client.get("/pdf/2026-05")
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    assert resp.data[:4] == b"%PDF"


def test_download_imagen_existente(client, app):
    from PIL import Image as PILImage

    proc_dir = app.config["PROCESSED_DIR"]
    proc_path = __import__("pathlib").Path(proc_dir) / "dl_test.jpg"
    PILImage.new("RGB", (50, 50), color=(10, 20, 30)).save(str(proc_path))

    resp = client.get("/download/dl_test.jpg")
    assert resp.status_code == 200
    assert "attachment" in resp.headers.get("Content-Disposition", "")


def test_upload_tiff_valido_redirige_a_confirm(client):
    import io as _io

    from PIL import Image as PILImage

    img = PILImage.new("RGB", (100, 80), color=(50, 100, 150))
    buf = _io.BytesIO()
    img.save(buf, format="TIFF")
    buf.seek(0)
    data = {"image": (buf, "foto.tiff")}
    resp = client.post("/upload", data=data, content_type="multipart/form-data")
    assert resp.status_code == 302
    assert "confirm" in resp.headers["Location"]


def test_upload_bmp_valido_redirige_a_confirm(client):
    import io as _io

    from PIL import Image as PILImage

    img = PILImage.new("RGB", (100, 80), color=(200, 50, 50))
    buf = _io.BytesIO()
    img.save(buf, format="BMP")
    buf.seek(0)
    data = {"image": (buf, "foto.bmp")}
    resp = client.post("/upload", data=data, content_type="multipart/form-data")
    assert resp.status_code == 302
    assert "confirm" in resp.headers["Location"]


def test_allowed_extensions_incluyen_heic():
    from app.routes import _allowed

    assert _allowed("foto.heic")
    assert _allowed("foto.HEIC")
    assert _allowed("foto.heif")
    assert _allowed("foto.tiff")
    assert _allowed("foto.bmp")
    assert not _allowed("foto.gif")
    assert not _allowed("foto.pdf")


def test_pdf_con_75_imagenes(client, app):
    """Verifica que el PDF mensual maneja más de 70 imágenes sin errores."""
    from pathlib import Path as P

    from PIL import Image as PILImage

    from app.database import insert_image

    proc_dir = P(app.config["PROCESSED_DIR"])
    orig_dir = P(app.config["ORIGINAL_DIR"])
    db_path = app.config["DB_PATH"]

    N = 75
    for i in range(N):
        filename = f"stress_{i:03d}.jpg"
        color = (i * 3 % 256, i * 5 % 256, i * 7 % 256)
        img = PILImage.new("RGB", (400, 300), color=color)

        orig_path = orig_dir / filename
        proc_path = proc_dir / filename
        img.save(str(orig_path), format="JPEG")
        img.save(str(proc_path), format="JPEG")

        day = (i % 28) + 1
        hour = i % 24
        ts = f"2026-07-{day:02d} {hour:02d}:00:00"

        insert_image(filename, str(orig_path), str(proc_path), ts, ts, db_path=db_path)

    resp = client.get("/pdf/2026-07")

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
    assert resp.mimetype == "application/pdf", f"Expected PDF, got {resp.mimetype}"
    assert resp.data[:4] == b"%PDF", "Response is not a valid PDF"
    assert len(resp.data) > 10_000, f"PDF too small: {len(resp.data)} bytes"
    print(f"\nPDF generado: {len(resp.data):,} bytes con {N} imágenes")


def test_upload_multiples_archivos_redirige_a_confirm(client):
    data = {
        "image": [
            (make_jpeg_bytes(), "foto1.jpg"),
            (make_jpeg_bytes((120, 90), (100, 200, 50)), "foto2.jpg"),
        ]
    }
    resp = client.post("/upload", data=data, content_type="multipart/form-data")
    assert resp.status_code == 302
    assert "confirm" in resp.headers["Location"]


def test_upload_confirm_get_muestra_multiples(client):
    data = {
        "image": [
            (make_jpeg_bytes(), "foto1.jpg"),
            (make_jpeg_bytes(), "foto2.jpg"),
            (make_jpeg_bytes(), "foto3.jpg"),
        ]
    }
    client.post("/upload", data=data, content_type="multipart/form-data")
    resp = client.get("/upload/confirm")
    assert resp.status_code == 200
    assert b"foto1.jpg" in resp.data
    assert b"foto2.jpg" in resp.data
    assert b"foto3.jpg" in resp.data


def test_upload_confirm_post_multiples_procesa_todos(client, app):
    from app.database import get_all_images

    data = {
        "image": [
            (make_jpeg_bytes(), "multi1.jpg"),
            (make_jpeg_bytes(), "multi2.jpg"),
        ]
    }
    client.post("/upload", data=data, content_type="multipart/form-data")
    resp = client.post(
        "/upload/confirm",
        data={"latitude": ["40.1", "41.2"], "longitude": ["-3.5", "-4.6"]},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    rows = get_all_images(db_path=app.config["DB_PATH"])
    assert len(rows) == 2
    assert rows[0]["latitude"] is not None
    assert rows[1]["latitude"] is not None


def test_upload_ignora_formatos_invalidos_entre_multiples(client):
    data = {
        "image": [
            (make_jpeg_bytes(), "buena.jpg"),
            (io.BytesIO(b"fake"), "mala.gif"),
        ]
    }
    resp = client.post("/upload", data=data, content_type="multipart/form-data")
    assert resp.status_code == 302
    assert "confirm" in resp.headers["Location"]


def test_mobile_get_devuelve_200(client):
    resp = client.get("/mobile")
    assert resp.status_code == 200
    assert b"foto_logger" in resp.data


def test_geocode_sin_parametro_devuelve_400(client):
    resp = client.get("/geocode")
    assert resp.status_code == 400


def test_geocode_coordenadas_decimales(client):
    resp = client.get("/geocode?q=40.4168%2C%20-3.7038")
    assert resp.status_code == 200
    data = resp.get_json()
    assert abs(data["lat"] - 40.4168) < 0.001
    assert data["source"] == "coords"


def test_geocode_formato_dms(client):
    # 6°15'34" N 75°35'35" O  →  lat≈6.2594, lon≈-75.5931
    resp = client.get("/geocode?q=6%C2%B015%2734%22%20N%2075%C2%B035%2735%22%20O")
    assert resp.status_code == 200
    data = resp.get_json()
    assert abs(data["lat"] - 6.2594) < 0.01
    assert abs(data["lon"] - (-75.5931)) < 0.01
    assert data["source"] == "coords"


def test_parse_coord_string_decimal():
    from app.routes import _parse_coord_string

    lat, lon = _parse_coord_string("40.4168, -3.7038")
    assert abs(lat - 40.4168) < 0.0001
    assert abs(lon - (-3.7038)) < 0.0001


def test_parse_coord_string_dms():
    from app.routes import _parse_coord_string

    # Con letra O (Oeste)
    lat, lon = _parse_coord_string("6°15'34\" N 75°35'35\" O")
    assert abs(lat - 6.2594) < 0.01
    assert abs(lon - (-75.5931)) < 0.01


def test_parse_coord_string_dms_digito_cero():
    from app.routes import _parse_coord_string

    # Con dígito 0 en lugar de letra O — formato del usuario
    lat, lon = _parse_coord_string("6°15'34\" N 75°35'35\"0")
    assert lat is not None, "El dígito 0 al final debe interpretarse como Oeste"
    assert abs(lat - 6.2594) < 0.01
    assert abs(lon - (-75.5931)) < 0.01


def test_parse_coord_string_vacio():
    from app.routes import _parse_coord_string

    assert _parse_coord_string("") == (None, None)
    assert _parse_coord_string(None) == (None, None)


def test_mobile_upload_post_redirige_a_confirm(client):
    data = {"image": (make_jpeg_bytes(), "movil.jpg")}
    resp = client.post("/mobile/upload", data=data, content_type="multipart/form-data")
    assert resp.status_code == 302
    assert "mobile/confirm" in resp.headers["Location"]


def test_mobile_confirm_get_devuelve_200(client):
    data = {"image": (make_jpeg_bytes(), "movil.jpg")}
    client.post("/mobile/upload", data=data, content_type="multipart/form-data")
    resp = client.get("/mobile/confirm")
    assert resp.status_code == 200


def test_mobile_confirm_post_procesa_y_redirige(client, app):
    from app.database import get_all_images

    data = {"image": (make_jpeg_bytes(), "movil.jpg")}
    client.post("/mobile/upload", data=data, content_type="multipart/form-data")
    resp = client.post(
        "/mobile/confirm",
        data={"location": "", "latitude": "6.259444", "longitude": "-75.592361"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    rows = get_all_images(db_path=app.config["DB_PATH"])
    assert len(rows) == 1
    assert abs(rows[0]["latitude"] - 6.259444) < 0.001


def test_mobile_video_creates_mp4_and_thumbnail(client, app):
    from app.database import get_all_images

    video = (Path(__file__).parent / "fixtures" / "short.mp4").read_bytes()
    uploaded = client.post(
        "/mobile/upload",
        data={"image": (io.BytesIO(video), "clip.mov")},
        content_type="multipart/form-data",
    )
    assert uploaded.status_code == 302

    response = client.post(
        "/mobile/confirm",
        data={"location": "", "latitude": "", "longitude": ""},
    )

    assert response.status_code == 200
    record = get_all_images(app.config["DB_PATH"])[0]
    assert record["media_type"] == "video"
    assert Path(record["original_path"]).parent == Path(app.config["ORIGINAL_VIDEO_DIR"])
    assert Path(record["processed_path"]).suffix == ".mp4"
    assert Path(record["processed_path"]).is_file()
    assert Path(record["thumbnail_path"]).is_file()


# ============================================================
# PDF dinámico: per_page configurable (v0.6)
# ============================================================


def _seed_pdf_image(app, filename, year_month):
    """Helper que inserta una imagen procesada lista para el PDF."""
    from pathlib import Path as _P

    from PIL import Image as PILImage

    from app.database import insert_image

    proc_dir = _P(app.config["PROCESSED_DIR"])
    orig_dir = _P(app.config["ORIGINAL_DIR"])
    proc_path = proc_dir / filename
    orig_path = orig_dir / filename
    PILImage.new("RGB", (200, 150), color=(120, 90, 60)).save(str(proc_path))
    PILImage.new("RGB", (200, 150)).save(str(orig_path))
    ts = f"{year_month}-01 12:00:00"
    insert_image(filename, str(orig_path), str(proc_path), ts, ts, db_path=app.config["DB_PATH"])


def test_pdf_per_page_default_es_6(client, app):
    _seed_pdf_image(app, "pp_default.jpg", "2026-06")
    resp = client.get("/pdf/2026-06")
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    assert "6pp" in resp.headers.get("Content-Disposition", "")


def test_pdf_per_page_4_devuelve_pdf_valido(client, app):
    _seed_pdf_image(app, "pp4.jpg", "2026-06")
    resp = client.get("/pdf/2026-06?per_page=4")
    assert resp.status_code == 200
    assert resp.data[:4] == b"%PDF"
    assert "4pp" in resp.headers.get("Content-Disposition", "")


def test_pdf_per_page_invalido_devuelve_400(client, app):
    _seed_pdf_image(app, "pp_bad.jpg", "2026-06")
    resp = client.get("/pdf/2026-06?per_page=5")
    assert resp.status_code == 400
    data = resp.get_json()
    assert "error" in data
    assert "per_page" in data["error"].lower()


def test_pdf_per_page_9_produce_pdf(client, app):
    _seed_pdf_image(app, "pp9.jpg", "2026-06")
    resp = client.get("/pdf/2026-06?per_page=9")
    assert resp.status_code == 200
    assert resp.data[:4] == b"%PDF"


def test_pdf_per_page_30_contact_sheet(client, app):
    """Layout más denso (5×6) sigue produciendo PDF válido."""
    _seed_pdf_image(app, "pp30.jpg", "2026-06")
    resp = client.get("/pdf/2026-06?per_page=30")
    assert resp.status_code == 200
    assert resp.data[:4] == b"%PDF"
    assert "30pp" in resp.headers.get("Content-Disposition", "")


def test_pdf_layouts_cubren_rango_extendido():
    """Sanity check: el dict de layouts incluye al menos las opciones nuevas."""
    from app.routes import PDF_LAYOUTS

    for n in (1, 2, 4, 6, 9, 12, 16, 20, 25, 30):
        assert n in PDF_LAYOUTS, f"falta layout para {n}"
        cols, rows = PDF_LAYOUTS[n]
        assert cols * rows == n, f"layout {n}: {cols}×{rows} no cuadra"


# ============================================================
# Video upload (v0.6) — solo metadata; el procesado completo es lento
# y queda cubierto en test_video_processor.py.
# ============================================================


def test_upload_rechaza_extension_no_permitida(client):
    import io as _io

    data = {"image": (_io.BytesIO(b"fake"), "archivo.pdf")}
    resp = client.post(
        "/upload", data=data, content_type="multipart/form-data", follow_redirects=True
    )
    assert resp.status_code == 200  # redirige a /upload con flash


def test_allowed_acepta_videos():
    from app.routes import _allowed

    assert _allowed("clip.mp4")
    assert _allowed("IMG_0001.MOV")
    assert _allowed("anim.webm")
    assert not _allowed("documento.pdf")
    assert not _allowed("script.js")
