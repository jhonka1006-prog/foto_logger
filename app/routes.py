import io
import re
import uuid
import logging
from datetime import datetime
from pathlib import Path

from flask import (Blueprint, current_app, flash, jsonify, redirect,
                   render_template, request, send_file, send_from_directory,
                   session, url_for)
from PIL import Image, ImageOps

from app.database import (delete_image, get_all_images, get_image_by_filename,
                          get_images_by_month, insert_image)
from app.exporter import export_month
from app.image_processor import add_timestamp, decimal_to_dms
from app.video_processor import (VIDEO_EXTS, extract_video_metadata,
                                 generate_thumbnail, is_video, process_video)

bp = Blueprint("main", __name__)
logger = logging.getLogger(__name__)

_IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "heic", "heif", "tiff", "tif", "bmp"}
_ALLOWED = _IMAGE_EXTS | VIDEO_EXTS
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def _allowed(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in _ALLOWED


def _is_image_filename(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in _IMAGE_EXTS


def _open_exif(path):
    """Devuelve (exif_top, exif_subifd, gps_ifd) usando Pillow.
    El subIFD ExifIFD (0x8769) contiene tags como DateTimeOriginal en muchas
    cámaras (iPhone, Canon, etc.). El GPS está en 0x8825.
    """
    img = Image.open(path)
    exif = img.getexif()
    try:
        sub = exif.get_ifd(0x8769) or {}
    except Exception:
        sub = {}
    try:
        gps = exif.get_ifd(0x8825) or {}
    except Exception:
        gps = {}
    return exif, sub, gps


def _parse_datetime_exif(path):
    """Lee la fecha/hora original. Busca primero en ExifIFD (subIFD), luego en
    el top-level. Retorna 'YYYY-MM-DD HH:MM:SS' o None."""
    try:
        exif, sub, _ = _open_exif(path)
    except Exception:
        return None
    candidates = (
        sub.get(36867),   # DateTimeOriginal (subIFD)
        sub.get(36868),   # DateTimeDigitized (subIFD)
        exif.get(36867),
        exif.get(36868),
        exif.get(306),    # DateTime (top-level)
    )
    for val in candidates:
        if not val:
            continue
        try:
            dt = datetime.strptime(str(val).strip(), "%Y:%m:%d %H:%M:%S")
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return None


def _parse_gps_exif(path):
    try:
        _, _, gps_ifd = _open_exif(path)
    except Exception:
        return None, None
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
        if str(ref).upper() in ("S", "W"):
            dec = -dec
        return round(dec, 6)

    try:
        return dms_to_dec(lat_dms, lat_ref), dms_to_dec(lon_dms, lon_ref)
    except (TypeError, ValueError):
        return None, None


def _extract_metadata(path):
    """Extrae un resumen útil de metadatos EXIF para mostrar al usuario.
    Retorna dict con claves: camera, lens, datetime, gps, settings, size."""
    try:
        img = Image.open(path)
        exif, sub, gps = _open_exif(path)
    except Exception as exc:
        return {"error": f"No se pudo leer el archivo: {exc}"}

    def _fmt_frac(v):
        try:
            f = float(v)
        except (TypeError, ValueError):
            return None
        if f == 0:
            return "0"
        if f >= 1:
            return f"{f:.1f}".rstrip("0").rstrip(".")
        return f"1/{round(1 / f)}"

    make = exif.get(271)
    model = exif.get(272)
    camera = " ".join(p for p in (make, model) if p) or None

    lens = sub.get(42036) or exif.get(42036)
    fnum = sub.get(33437)
    exposure = sub.get(33434)
    iso = sub.get(34855)
    focal = sub.get(37386)
    focal_35 = sub.get(41989)

    settings = []
    if fnum:
        try: settings.append(f"f/{float(fnum):g}")
        except Exception: pass
    if exposure:
        s = _fmt_frac(exposure)
        if s: settings.append(f"{s}s")
    if iso:
        settings.append(f"ISO {iso}")
    if focal:
        try: settings.append(f"{float(focal):.1f}mm")
        except Exception: pass
    if focal_35 and focal_35 != focal:
        try: settings.append(f"({float(focal_35):.0f}mm eq.)")
        except Exception: pass

    lat, lon = _parse_gps_exif(path)
    altitude = gps.get(6)
    try:
        altitude = float(altitude) if altitude is not None else None
    except (TypeError, ValueError):
        altitude = None

    return {
        "size": list(img.size),
        "format": img.format,
        "camera": camera,
        "lens": lens,
        "datetime": _parse_datetime_exif(path),
        "settings": " · ".join(settings) if settings else None,
        "gps": {
            "lat": lat,
            "lon": lon,
            "altitude_m": round(altitude, 1) if altitude is not None else None,
            "dms": decimal_to_dms(lat, lon) if lat is not None and lon is not None else None,
        },
    }


def _parse_coord_string(text):
    """Parsea decimal '40.4168,-3.7038' o DMS '6°15\'34" N 75°35\'35" O'.
    Retorna (lat, lon) o (None, None)."""
    if not text or not text.strip():
        return None, None
    t = text.strip()

    # Intento decimal: "40.4168, -3.7038"
    m = re.match(r'^(-?\d+\.?\d*)\s*[,\s]\s*(-?\d+\.?\d*)$', t)
    if m:
        try:
            return round(float(m.group(1)), 6), round(float(m.group(2)), 6)
        except ValueError:
            pass

    # Intento DMS
    normalized = t.upper()
    for old, new in [('°', ' '), ('º', ' '), ("'", ' '), ('′', ' '),
                     ('"', ' '), ('″', ' '), (',', ' '), (';', ' ')]:
        normalized = normalized.replace(old, new)
    normalized = re.sub(r'\bO\b', 'W', normalized)   # Oeste → West
    normalized = re.sub(r'\s+', ' ', normalized).strip()
    normalized = re.sub(r' 0$', ' W', normalized)    # dígito 0 final = Oeste

    tokens = re.findall(r'\d+\.?\d*|[NSEW]', normalized)
    dirs = [i for i, tk in enumerate(tokens) if tk in 'NSEW']

    if len(dirs) >= 2:
        d1, d2 = dirs[0], dirs[1]
        lat_tk = tokens[:d1 + 1]
        lon_tk = tokens[d1 + 1:d2 + 1]

        def dms_to_dec(tks):
            try:
                d = float(tks[0])
                m_ = float(tks[1]) if len(tks) > 2 else 0
                s_ = float(tks[2]) if len(tks) > 3 else (float(tks[1]) if len(tks) == 3 else 0)
                ref = tks[-1]
                dec = d + m_ / 60 + s_ / 3600
                return round(-dec if ref in ('S', 'W') else dec, 6)
            except (ValueError, IndexError):
                return None

        lat = dms_to_dec(lat_tk)
        lon = dms_to_dec(lon_tk)
        if lat is not None and lon is not None:
            return lat, lon

    return None, None


def _geocode_address(address):
    """Geocodifica una dirección con Nominatim. Retorna (lat, lon, display_name) o (None,None,'')."""
    import json, urllib.request, urllib.parse
    params = urllib.parse.urlencode({"q": address, "format": "json", "limit": 1,
                                     "accept-language": "es"})
    url = f"https://nominatim.openstreetmap.org/search?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "foto_logger/0.2 personal-app"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode())
            if data:
                return float(data[0]["lat"]), float(data[0]["lon"]), data[0].get("display_name", "")
    except Exception as exc:
        logger.warning("Geocoding error: %s", exc)
    return None, None, ""


@bp.route("/")
def index():
    return render_template("index.html")


@bp.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == "GET":
        return render_template("upload.html")

    files = request.files.getlist("image")
    valid_files = [f for f in files if f and f.filename != "" and _allowed(f.filename)]
    invalid_files = [f for f in files if f and f.filename != "" and not _allowed(f.filename)]

    if not valid_files and not files:
        flash("No se seleccionó ningún archivo.")
        return redirect(url_for("main.upload"))

    if not valid_files:
        flash("Formato no permitido. Imágenes: JPG, PNG, WEBP, HEIC, TIFF, BMP. Videos: MP4, MOV, M4V, WEBM.")
        return redirect(url_for("main.upload"))

    if invalid_files:
        nombres = ", ".join(f.filename for f in invalid_files)
        flash(f"Archivos ignorados por formato no permitido: {nombres}")

    orig_dir = Path(current_app.config["ORIGINAL_DIR"])
    pending = []

    for file in valid_files:
        ext = file.filename.rsplit(".", 1)[1].lower()
        now_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        name = f"{now_ts.replace(':', '-').replace(' ', '_')}_{uuid.uuid4().hex[:8]}.{ext}"
        orig_path = orig_dir / name
        try:
            file.save(str(orig_path))
        except Exception as exc:
            logger.error("Error guardando %s: %s", file.filename, exc)
            flash(f"Error al guardar {file.filename}.")
            continue

        media_type = "video" if is_video(file.filename) else "image"
        if media_type == "video":
            meta = extract_video_metadata(str(orig_path))
            ts = meta.get("datetime") or now_ts
            lat = meta["gps"]["lat"]
            lon = meta["gps"]["lon"]
        else:
            ts = _parse_datetime_exif(str(orig_path)) or now_ts
            lat, lon = _parse_gps_exif(str(orig_path))

        pending.append({
            "filename": name,
            "original_name": file.filename,
            "media_type": media_type,
            "ts": ts,
            "lat": lat,
            "lon": lon,
            "gps_detected": lat is not None,
        })

    if not pending:
        flash("No se pudo guardar ningún archivo.")
        return redirect(url_for("main.upload"))

    session["pending_files"] = pending
    return redirect(url_for("main.upload_confirm"))


@bp.route("/upload/confirm", methods=["GET", "POST"])
def upload_confirm():
    if "pending_files" not in session:
        return redirect(url_for("main.upload"))

    if request.method == "GET":
        return render_template(
            "confirm.html",
            pending=session.get("pending_files", []),
        )

    pending = session.pop("pending_files", [])
    if not pending:
        return redirect(url_for("main.upload"))

    latitudes = request.form.getlist("latitude")
    longitudes = request.form.getlist("longitude")

    proc_dir = Path(current_app.config["PROCESSED_DIR"])
    orig_dir = Path(current_app.config["ORIGINAL_DIR"])
    db_path = current_app.config["DB_PATH"]

    processed_count = 0
    for i, item in enumerate(pending):
        name = item["filename"]
        ts = item["ts"]
        media_type = item.get("media_type", "image")

        lat_str = latitudes[i].strip() if i < len(latitudes) else ""
        lon_str = longitudes[i].strip() if i < len(longitudes) else ""

        latitude = None
        longitude = None
        try:
            if lat_str:
                latitude = float(lat_str)
            if lon_str:
                longitude = float(lon_str)
        except ValueError:
            pass  # coords inválidas — se guarda sin coordenadas

        try:
            if media_type == "video":
                # Salida MP4 + thumb JPG (mismo stem). El thumb se sirve por /thumb_video/
                stem = name.rsplit(".", 1)[0]
                proc_name = stem + ".mp4"
                thumb_name = stem + "_thumb.jpg"
                process_video(
                    str(orig_dir / name),
                    str(proc_dir / proc_name),
                    timestamp=ts,
                    latitude=latitude,
                    longitude=longitude,
                )
                generate_thumbnail(
                    str(proc_dir / proc_name),
                    str(proc_dir / thumb_name),
                )
                insert_image(
                    filename=proc_name,
                    original_path=str(orig_dir / name),
                    processed_path=str(proc_dir / proc_name),
                    created_at=ts,
                    processed_at=ts,
                    latitude=latitude,
                    longitude=longitude,
                    media_type="video",
                    thumbnail_path=str(proc_dir / thumb_name),
                    db_path=db_path,
                )
            else:
                proc_name = name.rsplit(".", 1)[0] + ".jpg"
                add_timestamp(
                    str(orig_dir / name),
                    str(proc_dir / proc_name),
                    timestamp=ts,
                    latitude=latitude,
                    longitude=longitude,
                )
                insert_image(
                    filename=proc_name,
                    original_path=str(orig_dir / name),
                    processed_path=str(proc_dir / proc_name),
                    created_at=ts,
                    processed_at=ts,
                    latitude=latitude,
                    longitude=longitude,
                    media_type="image",
                    db_path=db_path,
                )
            processed_count += 1
        except Exception as exc:
            logger.error("Error procesando %s: %s", name, exc)
            Path(orig_dir / name).unlink(missing_ok=True)

    if processed_count == 0:
        flash("No se pudo procesar ninguna imagen.")
    elif processed_count < len(pending):
        flash(f"Procesadas {processed_count} de {len(pending)} imágenes.")

    _trigger_backup()
    return redirect(url_for("main.gallery"))


@bp.route("/gallery")
def gallery():
    images = get_all_images(db_path=current_app.config["DB_PATH"])
    return render_template("gallery.html", images=images)


@bp.route("/images/<filename>")
def serve_image(filename):
    return send_from_directory(current_app.config["PROCESSED_DIR"], filename)


@bp.route("/thumb/<filename>")
def thumb(filename):
    """Sirve un thumbnail JPEG de la imagen original (con orientación EXIF corregida)."""
    orig_dir = Path(current_app.config["ORIGINAL_DIR"])
    path = orig_dir / filename
    if not path.exists():
        path = Path(current_app.config["PROCESSED_DIR"]) / filename
    if not path.exists():
        return "", 404
    try:
        img = ImageOps.exif_transpose(Image.open(str(path)))
        img.thumbnail((800, 800), Image.LANCZOS)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        buf.seek(0)
        return send_file(buf, mimetype="image/jpeg")
    except Exception as exc:
        logger.warning("Error generando thumb %s: %s", filename, exc)
        return "", 500


@bp.route("/metadata/<filename>")
def metadata(filename):
    """Devuelve los metadatos EXIF de la imagen original como JSON."""
    img = get_image_by_filename(filename, db_path=current_app.config["DB_PATH"])
    if not img:
        return jsonify({"error": "Imagen no encontrada."}), 404
    original = Path(img["original_path"])
    if not original.exists():
        return jsonify({"error": "Archivo original no existe."}), 404
    return jsonify(_extract_metadata(str(original)))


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
        _trigger_backup()

    return redirect(url_for("main.gallery"))


def _trigger_backup():
    """Dispara un backup async usando la config de la app actual.
    No bloquea la respuesta — corre en un hilo daemon. Errores silenciados."""
    try:
        from app.backup import backup_data_async
        backup_data_async(
            db_path=current_app.config["DB_PATH"],
            processed_dir=current_app.config["PROCESSED_DIR"],
            backup_dir=current_app.config["BACKUP_DIR"],
            keep=current_app.config.get("BACKUP_KEEP", 7),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo disparar backup: %s", exc)


# PDF: layouts disponibles según fotos por página.
# Cada entrada define (COLS, ROWS). El usuario elige desde un select en la UI.
# Densidades pensadas para hoja carta a 200 DPI: ≤9 dejan fotos generosas,
# 12–30 entran en modo "contact sheet" para ver muchas de un vistazo.
PDF_LAYOUTS = {
    1:  (1, 1),
    2:  (1, 2),
    4:  (2, 2),
    6:  (2, 3),    # default histórico
    9:  (3, 3),
    12: (3, 4),
    16: (4, 4),
    20: (4, 5),
    25: (5, 5),
    30: (5, 6),
}


@bp.route("/pdf/<year_month>")
def pdf_export(year_month):
    if not _MONTH_RE.match(year_month):
        return jsonify({"error": f"Formato inválido: '{year_month}'. Use YYYY-MM."}), 400

    # Fotos por página (1, 2, 4, 6 o 9). Default 6 para no romper enlaces antiguos.
    try:
        per_page = int(request.args.get("per_page", 6))
    except (TypeError, ValueError):
        per_page = 6
    if per_page not in PDF_LAYOUTS:
        return jsonify({
            "error": f"per_page inválido: {per_page}. Opciones: {sorted(PDF_LAYOUTS)}."
        }), 400

    db_path = current_app.config["DB_PATH"]
    images_data = get_images_by_month(year_month, db_path=db_path)

    if not images_data:
        return jsonify({"error": f"No hay imágenes para {year_month}."}), 404

    from PIL import Image as PILImage

    # Hoja carta a 200 DPI: 8.5" × 11" → 1700 × 2200 px
    PAGE_W, PAGE_H = 1700, 2200
    MARGIN_X, MARGIN_Y = 80, 80
    GAP_X, GAP_Y = 24, 24
    COLS, ROWS = PDF_LAYOUTS[per_page]
    CELL_W = (PAGE_W - 2 * MARGIN_X - (COLS - 1) * GAP_X) // COLS
    CELL_H = (PAGE_H - 2 * MARGIN_Y - (ROWS - 1) * GAP_Y) // ROWS

    def _load_img(path):
        img = PILImage.open(path).convert("RGB")
        img.thumbnail((CELL_W, CELL_H), PILImage.LANCZOS)
        return img

    def _build_page(chunk):
        page = PILImage.new("RGB", (PAGE_W, PAGE_H), (255, 255, 255))
        for idx, img in enumerate(chunk):
            row, col = divmod(idx, COLS)
            cell_x = MARGIN_X + col * (CELL_W + GAP_X)
            cell_y = MARGIN_Y + row * (CELL_H + GAP_Y)
            paste_x = cell_x + (CELL_W - img.width) // 2
            paste_y = cell_y + (CELL_H - img.height) // 2
            page.paste(img, (paste_x, paste_y))
        return page

    pil_images = []
    for rec in images_data:
        try:
            pil_images.append(_load_img(rec["processed_path"]))
        except Exception as exc:
            logger.warning("No se pudo cargar imagen para PDF: %s — %s",
                           rec["processed_path"], exc)

    if not pil_images:
        return jsonify({"error": "No se pudieron cargar las imágenes del mes."}), 500

    pages = []
    for i in range(0, len(pil_images), per_page):
        pages.append(_build_page(pil_images[i : i + per_page]))

    buf = io.BytesIO()
    pages[0].save(buf, format="PDF", save_all=True, append_images=pages[1:], resolution=200)
    buf.seek(0)

    return send_file(
        buf,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"foto_logger_{year_month}_{per_page}pp.pdf",
    )


@bp.route("/download/<filename>")
def download_image(filename):
    return send_from_directory(
        current_app.config["PROCESSED_DIR"],
        filename,
        as_attachment=True,
        download_name=filename,
    )


@bp.route("/geocode")
def geocode():
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"error": "Parámetro 'q' requerido."}), 400

    # Primero intenta parsear como coordenadas (no requiere internet)
    lat, lon = _parse_coord_string(q)
    if lat is not None and lon is not None:
        return jsonify({"lat": lat, "lon": lon, "source": "coords",
                        "display": f"{lat}, {lon}"})

    # Luego intenta geocodificar como dirección
    lat, lon, display_name = _geocode_address(q)
    if lat is not None:
        return jsonify({"lat": lat, "lon": lon, "source": "geocode",
                        "display": display_name})

    return jsonify({"error": "No se encontraron resultados para esa dirección."}), 404


@bp.route("/mobile")
def mobile():
    return render_template("mobile.html")


@bp.route("/app")
def desktop_app():
    return render_template("desktop_app.html")


@bp.route("/mobile/app")
def mobile_app():
    return render_template("mobile_app.html")


@bp.route("/mobile/upload", methods=["POST"])
def mobile_upload():
    files = request.files.getlist("image")
    valid_files = [f for f in files if f and f.filename != "" and _allowed(f.filename)]

    if not valid_files:
        return render_template("mobile.html",
                               error="No se seleccionó ninguna imagen válida.")

    orig_dir = Path(current_app.config["ORIGINAL_DIR"])
    pending = []
    for file in valid_files:
        ext = file.filename.rsplit(".", 1)[1].lower()
        now_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        name = f"{now_ts.replace(':', '-').replace(' ', '_')}_{uuid.uuid4().hex[:8]}.{ext}"
        orig_path = orig_dir / name
        try:
            file.save(str(orig_path))
        except Exception as exc:
            logger.error("Error guardando %s: %s", file.filename, exc)
            continue
        ts = _parse_datetime_exif(str(orig_path)) or now_ts
        lat, lon = _parse_gps_exif(str(orig_path))
        pending.append({"filename": name, "original_name": file.filename,
                        "ts": ts, "lat": lat, "lon": lon,
                        "gps_detected": lat is not None})

    if not pending:
        return render_template("mobile.html", error="No se pudo guardar ninguna imagen.")

    # Coordenada de referencia: EXIF del primer archivo que tenga GPS
    ref_lat = next((p["lat"] for p in pending if p["gps_detected"]), None)
    ref_lon = next((p["lon"] for p in pending if p["gps_detected"]), None)
    gps_any = ref_lat is not None

    session["mobile_pending"] = pending
    session["mobile_ref_lat"] = ref_lat
    session["mobile_ref_lon"] = ref_lon
    session["mobile_gps_any"] = gps_any
    return redirect(url_for("main.mobile_confirm"))


@bp.route("/mobile/confirm", methods=["GET", "POST"])
def mobile_confirm():
    if "mobile_pending" not in session:
        return redirect(url_for("main.mobile"))

    if request.method == "GET":
        return render_template(
            "mobile_confirm.html",
            pending=session["mobile_pending"],
            ref_lat=session.get("mobile_ref_lat"),
            ref_lon=session.get("mobile_ref_lon"),
            gps_any=session.get("mobile_gps_any"),
        )

    pending = session.pop("mobile_pending", [])
    session.pop("mobile_ref_lat", None)
    session.pop("mobile_ref_lon", None)
    session.pop("mobile_gps_any", None)

    loc_input = request.form.get("location", "").strip()
    lat_str = request.form.get("latitude", "").strip()
    lon_str = request.form.get("longitude", "").strip()

    # Intentar obtener coordenadas: primero campos ocultos (ya parseados),
    # luego parsear el campo de texto libre
    latitude = longitude = None
    try:
        if lat_str and lon_str:
            latitude = float(lat_str)
            longitude = float(lon_str)
        elif loc_input:
            latitude, longitude = _parse_coord_string(loc_input)
    except ValueError:
        pass

    orig_dir = Path(current_app.config["ORIGINAL_DIR"])
    proc_dir = Path(current_app.config["PROCESSED_DIR"])
    db_path = current_app.config["DB_PATH"]

    processed = 0
    for item in pending:
        name, ts = item["filename"], item["ts"]
        proc_name = name.rsplit(".", 1)[0] + ".jpg"
        try:
            add_timestamp(str(orig_dir / name), str(proc_dir / proc_name),
                          timestamp=ts, latitude=latitude, longitude=longitude)
            insert_image(filename=proc_name,
                         original_path=str(orig_dir / name),
                         processed_path=str(proc_dir / proc_name),
                         created_at=ts, processed_at=ts,
                         latitude=latitude, longitude=longitude,
                         db_path=db_path)
            processed += 1
        except Exception as exc:
            logger.error("Error procesando %s: %s", name, exc)
            Path(orig_dir / name).unlink(missing_ok=True)

    return render_template("mobile.html",
                           success=f"✓ {processed} foto{'s' if processed != 1 else ''} guardada{'s' if processed != 1 else ''}.")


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
