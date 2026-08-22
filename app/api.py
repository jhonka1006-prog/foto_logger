from __future__ import annotations

import hmac
import json
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from flask import Blueprint, current_app, jsonify, request, send_file, url_for
from werkzeug.utils import secure_filename

from app.database import get_image_by_code, query_images
from app.image_processor import decimal_to_dms
from app.media_service import MediaService, make_candidate
from app.photo_codes import generate_photo_code, is_photo_code

api = Blueprint("api", __name__, url_prefix="/api/v1")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


@api.before_request
def require_configured_token():  # type: ignore[no-untyped-def]
    expected = str(current_app.config.get("API_TOKEN") or "")
    if not expected:
        return None
    supplied = request.headers.get("Authorization", "")
    if not supplied.startswith("Bearer ") or not hmac.compare_digest(supplied[7:], expected):
        return jsonify({"error": "unauthorized", "message": "Token API inválido."}), 401
    return None


@api.get("/health")
def health():  # type: ignore[no-untyped-def]
    return jsonify({"status": "ok", "service": "foto_logger", "api_version": "v1"})


@api.get("/menu")
def menu():  # type: ignore[no-untyped-def]
    """Declarative menu that a future Telegram adapter can render directly."""
    return jsonify(
        {
            "items": [
                {
                    "id": "gallery",
                    "label": "Galería",
                    "action": {"method": "GET", "href": url_for("api.list_media")},
                },
                {
                    "id": "upload",
                    "label": "Subir fotos",
                    "action": {"method": "POST", "href": url_for("api.create_media")},
                },
            ]
        }
    )


@api.get("/media")
def list_media():  # type: ignore[no-untyped-def]
    media_type = request.args.get("type") or None
    if media_type not in {None, "image", "video"}:
        return jsonify({"error": "invalid_type", "message": "type debe ser image o video."}), 400
    month = request.args.get("month") or None
    if month and not _MONTH_RE.fullmatch(month):
        return jsonify({"error": "invalid_month", "message": "month debe usar YYYY-MM."}), 400
    try:
        limit = min(max(int(request.args.get("limit", "50")), 1), 100)
        offset = max(int(request.args.get("offset", "0")), 0)
    except ValueError:
        return jsonify({"error": "invalid_pagination"}), 400
    records = query_images(
        db_path=_service().paths.database,
        media_type=media_type,
        created_prefix=month,
        search=request.args.get("search") or None,
        favorites=request.args.get("favorite", "").lower() in {"1", "true", "yes"},
    )
    page = records[offset : offset + limit]
    return jsonify(
        {
            "items": [_serialize(record) for record in page],
            "pagination": {
                "total": len(records),
                "limit": limit,
                "offset": offset,
                "has_more": offset + limit < len(records),
            },
        }
    )


@api.get("/media/<photo_code>")
def get_media(photo_code: str):  # type: ignore[no-untyped-def]
    record = _record(photo_code)
    if record is None:
        return jsonify({"error": "not_found", "message": "Código no encontrado."}), 404
    return jsonify(_serialize(record, include_metadata=True))


@api.get("/media/<photo_code>/file")
def get_media_file(photo_code: str):  # type: ignore[no-untyped-def]
    record = _record(photo_code)
    if record is None:
        return jsonify({"error": "not_found", "message": "Código no encontrado."}), 404
    variant = request.args.get("variant", "processed")
    key = {
        "processed": "processed_path",
        "original": "original_path",
        "thumbnail": "thumbnail_path",
    }.get(variant)
    if key is None:
        return jsonify({"error": "invalid_variant"}), 400
    path_value = record.get(key)
    path = Path(str(path_value)) if path_value else None
    if path is None or not path.is_file():
        return jsonify({"error": "file_not_found"}), 404
    return send_file(path, as_attachment=request.args.get("download") == "1")


@api.post("/media")
def create_media():  # type: ignore[no-untyped-def]
    uploads = request.files.getlist("file") or request.files.getlist("files")
    uploads = [upload for upload in uploads if upload and upload.filename]
    if not uploads:
        return jsonify({"error": "missing_file", "message": "Envía file o files."}), 400
    if len(uploads) > 50:
        return jsonify({"error": "too_many_files", "message": "Máximo 50 por solicitud."}), 400

    override, validation_error = _overrides()
    if validation_error:
        return jsonify({"error": "invalid_metadata", "message": validation_error}), 400

    items: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="foto-logger-api-") as temporary:
        staging = Path(temporary)
        for index, upload in enumerate(uploads):
            filename = secure_filename(upload.filename or "") or f"media-{index}"
            # Keep the client-visible name intact. MediaService persists source.name
            # as original_name, so prefixing the file itself would leak an internal
            # staging detail into the gallery and API response.
            item_staging = staging / f"{index:03d}"
            item_staging.mkdir()
            path = item_staging / filename
            try:
                upload.save(path)
                candidate = make_candidate(path)
                if override["captured_at"]:
                    candidate.captured_at = override["captured_at"]
                    candidate.photo_code = generate_photo_code(candidate.captured_at)
                    candidate.metadata["datetime"] = candidate.captured_at
                if override["latitude"] is not None:
                    candidate.latitude = override["latitude"]
                    candidate.longitude = override["longitude"]
                    gps = candidate.metadata.setdefault("gps", {})
                    gps.update(
                        {
                            "lat": candidate.latitude,
                            "lon": candidate.longitude,
                            "dms": decimal_to_dms(candidate.latitude, candidate.longitude),
                        }
                    )
                result = _service().import_candidate(candidate)
                if result.success and result.record_id is not None:
                    record = get_image_by_code(candidate.photo_code, _service().paths.database)
                    if record is None:
                        items.append(
                            {
                                "ok": False,
                                "filename": filename,
                                "error": "El archivo se importó, pero no se pudo recuperar su registro.",
                            }
                        )
                    else:
                        items.append({"ok": True, "media": _serialize(record)})
                else:
                    items.append({"ok": False, "filename": filename, "error": result.error})
            except Exception as exc:
                items.append({"ok": False, "filename": filename, "error": str(exc)})
    success = sum(bool(item["ok"]) for item in items)
    status = 201 if success == len(items) else (207 if success else 400)
    return jsonify({"items": items, "imported": success, "failed": len(items) - success}), status


def _service() -> MediaService:
    service = current_app.extensions.get("foto_logger_media_service")
    if not isinstance(service, MediaService):
        raise RuntimeError("MediaService no está configurado")
    return service


def _record(photo_code: str) -> dict[str, Any] | None:
    normalized = photo_code.strip().upper()
    if not is_photo_code(normalized):
        return None
    return get_image_by_code(normalized, _service().paths.database)


def _serialize(record: dict[str, Any], *, include_metadata: bool = False) -> dict[str, Any]:
    code = str(record.get("photo_code") or "")
    latitude = record.get("latitude")
    longitude = record.get("longitude")
    dms = (
        decimal_to_dms(float(latitude), float(longitude))
        if latitude is not None and longitude is not None
        else None
    )
    payload: dict[str, Any] = {
        "id": record.get("id"),
        "code": code,
        "name": record.get("original_name") or record.get("filename"),
        "media_type": record.get("media_type"),
        "captured_at": record.get("created_at"),
        "coordinates": {
            "latitude": latitude,
            "longitude": longitude,
            "dms": dms,
        },
        "camera": record.get("camera"),
        "lens": record.get("lens"),
        "favorite": bool(record.get("favorite")),
        "links": {
            "self": url_for("api.get_media", photo_code=code),
            "processed": url_for("api.get_media_file", photo_code=code, variant="processed"),
            "original": url_for("api.get_media_file", photo_code=code, variant="original"),
            "thumbnail": url_for("api.get_media_file", photo_code=code, variant="thumbnail"),
        },
    }
    if include_metadata:
        try:
            payload["metadata"] = json.loads(record.get("metadata_json") or "{}")
        except json.JSONDecodeError:
            payload["metadata"] = {}
    return payload


def _overrides() -> tuple[dict[str, Any], str | None]:
    captured_at = (request.form.get("captured_at") or "").strip() or None
    if captured_at:
        try:
            datetime.strptime(captured_at, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return {}, "captured_at debe usar YYYY-MM-DD HH:MM:SS."
    latitude_text = (request.form.get("latitude") or "").strip()
    longitude_text = (request.form.get("longitude") or "").strip()
    if bool(latitude_text) != bool(longitude_text):
        return {}, "latitude y longitude deben enviarse juntas."
    latitude = longitude = None
    if latitude_text:
        try:
            latitude, longitude = float(latitude_text), float(longitude_text)
        except ValueError:
            return {}, "Coordenadas no numéricas."
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            return {}, "Coordenadas fuera de rango."
    return {
        "captured_at": captured_at,
        "latitude": latitude,
        "longitude": longitude,
    }, None
