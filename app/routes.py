import io
import logging
import re
import uuid
from datetime import datetime
from pathlib import Path

from flask import (
    Blueprint,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)
from PIL import Image

from app.database import (
    delete_image,
    get_all_images,
    get_image_by_filename,
    get_images_by_month,
    insert_image,
)
from app.exporter import export_month
from app.image_processor import RAW_EXTENSIONS, add_timestamp, open_image
from app.metadata import extract_image_metadata, image_datetime, image_gps, open_exif
from app.pdf_service import PDF_LAYOUTS, default_pdf_name, generate_pdf_copies
from app.photo_codes import generate_photo_code
from app.video_processor import (
    VIDEO_EXTS,
    extract_video_metadata,
    generate_thumbnail,
    is_video,
    process_video,
)

bp = Blueprint("main", __name__)
logger = logging.getLogger(__name__)

_IMAGE_EXTS = {
    "jpg",
    "jpeg",
    "png",
    "webp",
    "heic",
    "heif",
    "tiff",
    "tif",
    "bmp",
} | set(RAW_EXTENSIONS)
_ALLOWED = _IMAGE_EXTS | VIDEO_EXTS
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def _allowed(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in _ALLOWED


def _is_image_filename(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in _IMAGE_EXTS


def _original_directory(media_type: str) -> Path:
    key = "ORIGINAL_VIDEO_DIR" if media_type == "video" else "ORIGINAL_IMAGE_DIR"
    return Path(current_app.config[key])


def _open_exif(path):
    return open_exif(path)


def _parse_datetime_exif(path):
    return image_datetime(path)


def _parse_gps_exif(path):
    latitude, longitude, _altitude = image_gps(path)
    return latitude, longitude


def _extract_metadata(path):
    return extract_image_metadata(path)


def _parse_coord_string(text):
    """Parsea decimal '40.4168,-3.7038' o DMS '6°15\'34" N 75°35\'35" O'.
    Retorna (lat, lon) o (None, None)."""
    if not text or not text.strip():
        return None, None
    t = text.strip()

    # Intento decimal: "40.4168, -3.7038"
    m = re.match(r"^(-?\d+\.?\d*)\s*[,\s]\s*(-?\d+\.?\d*)$", t)
    if m:
        try:
            return round(float(m.group(1)), 6), round(float(m.group(2)), 6)
        except ValueError:
            pass

    # Intento DMS
    normalized = t.upper()
    for old, new in [
        ("°", " "),
        ("º", " "),
        ("'", " "),
        ("′", " "),
        ('"', " "),
        ("″", " "),
        (",", " "),
        (";", " "),
    ]:
        normalized = normalized.replace(old, new)
    normalized = re.sub(r"\bO\b", "W", normalized)  # Oeste → West
    normalized = re.sub(r"\s+", " ", normalized).strip()
    normalized = re.sub(r" 0$", " W", normalized)  # dígito 0 final = Oeste

    tokens = re.findall(r"\d+\.?\d*|[NSEW]", normalized)
    dirs = [i for i, tk in enumerate(tokens) if tk in "NSEW"]

    if len(dirs) >= 2:
        d1, d2 = dirs[0], dirs[1]
        lat_tk = tokens[: d1 + 1]
        lon_tk = tokens[d1 + 1 : d2 + 1]

        def dms_to_dec(tks):
            try:
                d = float(tks[0])
                m_ = float(tks[1]) if len(tks) > 2 else 0
                s_ = float(tks[2]) if len(tks) > 3 else (float(tks[1]) if len(tks) == 3 else 0)
                ref = tks[-1]
                dec = d + m_ / 60 + s_ / 3600
                return round(-dec if ref in ("S", "W") else dec, 6)
            except (ValueError, IndexError):
                return None

        lat = dms_to_dec(lat_tk)
        lon = dms_to_dec(lon_tk)
        if lat is not None and lon is not None:
            return lat, lon

    return None, None


def _geocode_address(address):
    """Geocodifica una dirección con Nominatim. Retorna (lat, lon, display_name) o (None,None,'')."""
    import json
    import urllib.parse
    import urllib.request

    params = urllib.parse.urlencode(
        {"q": address, "format": "json", "limit": 1, "accept-language": "es"}
    )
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
        flash(
            "Formato no permitido. Imágenes: JPG, PNG, WEBP, HEIC, TIFF, BMP y RAW. "
            "Videos: MP4, MOV, M4V y WEBM."
        )
        return redirect(url_for("main.upload"))

    if invalid_files:
        nombres = ", ".join(f.filename for f in invalid_files)
        flash(f"Archivos ignorados por formato no permitido: {nombres}")

    pending = []

    for file in valid_files:
        ext = file.filename.rsplit(".", 1)[1].lower()
        now_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        name = f"{now_ts.replace(':', '-').replace(' ', '_')}_{uuid.uuid4().hex[:8]}.{ext}"
        media_type = "video" if is_video(file.filename) else "image"
        orig_dir = _original_directory(media_type)
        orig_path = orig_dir / name
        try:
            file.save(str(orig_path))
        except Exception as exc:
            logger.error("Error guardando %s: %s", file.filename, exc)
            flash(f"Error al guardar {file.filename}.")
            continue

        if media_type == "video":
            meta = extract_video_metadata(str(orig_path))
            ts = meta.get("datetime") or now_ts
            lat = meta["gps"]["lat"]
            lon = meta["gps"]["lon"]
        else:
            ts = _parse_datetime_exif(str(orig_path)) or now_ts
            lat, lon = _parse_gps_exif(str(orig_path))

        pending.append(
            {
                "filename": name,
                "original_name": file.filename,
                "media_type": media_type,
                "ts": ts,
                "lat": lat,
                "lon": lon,
                "gps_detected": lat is not None,
                "photo_code": generate_photo_code(ts),
            }
        )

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
    db_path = current_app.config["DB_PATH"]

    processed_count = 0
    for i, item in enumerate(pending):
        name = item["filename"]
        ts = item["ts"]
        media_type = item.get("media_type", "image")
        orig_dir = _original_directory(media_type)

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
                    photo_code=item["photo_code"],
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
                    photo_code=item["photo_code"],
                )
            else:
                proc_name = name.rsplit(".", 1)[0] + ".jpg"
                add_timestamp(
                    str(orig_dir / name),
                    str(proc_dir / proc_name),
                    timestamp=ts,
                    latitude=latitude,
                    longitude=longitude,
                    photo_code=item["photo_code"],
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
                    photo_code=item["photo_code"],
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
    candidates = (
        Path(current_app.config["ORIGINAL_IMAGE_DIR"]) / filename,
        Path(current_app.config["ORIGINAL_VIDEO_DIR"]) / filename,
        Path(current_app.config["ORIGINAL_DIR"]) / filename,
        Path(current_app.config["PROCESSED_DIR"]) / filename,
    )
    path = next((candidate for candidate in candidates if candidate.is_file()), None)
    if path is None:
        return "", 404
    try:
        img = open_image(path)
        img.thumbnail((800, 800), Image.Resampling.LANCZOS)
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

    img = get_image_by_filename(filename, db_path=db_path)
    if img:
        service = current_app.extensions.get("foto_logger_media_service")
        if service is not None and img.get("id") is not None:
            service.delete_record(int(img["id"]), trash=not current_app.testing)
        else:
            Path(img["original_path"]).unlink(missing_ok=True)
            Path(img["processed_path"]).unlink(missing_ok=True)
            delete_image(filename, db_path=db_path)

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
            originals_dir=current_app.config["ORIGINAL_DIR"],
            thumbnails_dir=current_app.config["THUMBNAIL_DIR"],
        )
    except Exception as exc:
        logger.warning("No se pudo disparar backup: %s", exc)


@bp.route("/pdf/<year_month>")
def pdf_export(year_month):
    if not _MONTH_RE.match(year_month):
        return jsonify({"error": f"Formato inválido: '{year_month}'. Use YYYY-MM."}), 400

    # Default 6 preserves old links, but an explicitly invalid value is rejected.
    try:
        per_page = int(request.args.get("per_page", 6))
    except (TypeError, ValueError):
        return jsonify({"error": "Fotos por página debe ser un número válido."}), 400
    if per_page not in PDF_LAYOUTS:
        return jsonify(
            {"error": f"per_page inválido: {per_page}. Opciones: {sorted(PDF_LAYOUTS)}."}
        ), 400

    db_path = current_app.config["DB_PATH"]
    images_data = get_images_by_month(year_month, db_path=db_path)

    if not images_data:
        return jsonify({"error": f"No hay imágenes para {year_month}."}), 404

    try:
        filename = default_pdf_name(year_month, per_page)
        generated, _desktop, _pages = generate_pdf_copies(
            images_data,
            current_app.config["PDF_DIR"],
            current_app.config["DESKTOP_EXPORT_DIR"],
            filename=filename,
            per_page=per_page,
        )
        buf = io.BytesIO(generated.read_bytes())
    except ValueError:
        return jsonify({"error": "No hay fotografías disponibles para generar el PDF."}), 422

    return send_file(
        buf,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=default_pdf_name(year_month, per_page),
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
        return jsonify({"lat": lat, "lon": lon, "source": "coords", "display": f"{lat}, {lon}"})

    # Luego intenta geocodificar como dirección
    lat, lon, display_name = _geocode_address(q)
    if lat is not None:
        return jsonify({"lat": lat, "lon": lon, "source": "geocode", "display": display_name})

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
        return render_template("mobile.html", error="No se seleccionó ninguna imagen válida.")

    pending = []
    for file in valid_files:
        ext = file.filename.rsplit(".", 1)[1].lower()
        now_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        name = f"{now_ts.replace(':', '-').replace(' ', '_')}_{uuid.uuid4().hex[:8]}.{ext}"
        media_type = "video" if is_video(file.filename) else "image"
        orig_dir = _original_directory(media_type)
        orig_path = orig_dir / name
        try:
            file.save(str(orig_path))
        except Exception as exc:
            logger.error("Error guardando %s: %s", file.filename, exc)
            continue
        if media_type == "video":
            metadata = extract_video_metadata(orig_path)
            ts = metadata.get("datetime") or now_ts
            lat = metadata["gps"]["lat"]
            lon = metadata["gps"]["lon"]
        else:
            ts = _parse_datetime_exif(str(orig_path)) or now_ts
            lat, lon = _parse_gps_exif(str(orig_path))
        pending.append(
            {
                "filename": name,
                "original_name": file.filename,
                "media_type": media_type,
                "ts": ts,
                "lat": lat,
                "lon": lon,
                "gps_detected": lat is not None,
                "photo_code": generate_photo_code(ts),
            }
        )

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

    proc_dir = Path(current_app.config["PROCESSED_DIR"])
    db_path = current_app.config["DB_PATH"]

    processed = 0
    for item in pending:
        name, ts = item["filename"], item["ts"]
        media_type = item.get("media_type", "image")
        orig_dir = _original_directory(media_type)
        proc_name = name.rsplit(".", 1)[0] + (".mp4" if media_type == "video" else ".jpg")
        try:
            thumbnail_path = None
            if media_type == "video":
                process_video(
                    orig_dir / name,
                    proc_dir / proc_name,
                    timestamp=ts,
                    latitude=latitude,
                    longitude=longitude,
                    photo_code=item["photo_code"],
                )
                thumbnail = Path(current_app.config["THUMBNAIL_DIR"]) / (
                    name.rsplit(".", 1)[0] + ".jpg"
                )
                generate_thumbnail(proc_dir / proc_name, thumbnail)
                thumbnail_path = str(thumbnail)
            else:
                add_timestamp(
                    str(orig_dir / name),
                    str(proc_dir / proc_name),
                    timestamp=ts,
                    latitude=latitude,
                    longitude=longitude,
                    photo_code=item["photo_code"],
                )
            insert_image(
                filename=proc_name,
                original_path=str(orig_dir / name),
                processed_path=str(proc_dir / proc_name),
                created_at=ts,
                processed_at=ts,
                latitude=latitude,
                longitude=longitude,
                media_type=media_type,
                thumbnail_path=thumbnail_path,
                db_path=db_path,
                photo_code=item["photo_code"],
            )
            processed += 1
        except Exception as exc:
            logger.error("Error procesando %s: %s", name, exc)
            Path(orig_dir / name).unlink(missing_ok=True)

    if processed:
        _trigger_backup()
    return render_template(
        "mobile.html",
        success=f"✓ {processed} foto{'s' if processed != 1 else ''} guardada{'s' if processed != 1 else ''}.",
    )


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
