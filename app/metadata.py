"""Media metadata extraction independent from Flask and the desktop UI."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image

from app.image_processor import decimal_to_dms
from app.video_processor import extract_video_metadata, is_video


def open_exif(path: str | Path) -> tuple[Any, dict[Any, Any], dict[Any, Any]]:
    with Image.open(path) as image:
        exif = image.getexif()
        try:
            sub = exif.get_ifd(0x8769) or {}
        except Exception:
            sub = {}
        try:
            gps = exif.get_ifd(0x8825) or {}
        except Exception:
            gps = {}
        # Pillow keeps the Exif object usable after the image closes.
        return exif, sub, gps


def image_datetime(path: str | Path) -> str | None:
    try:
        exif, sub, _ = open_exif(path)
    except Exception:
        return None
    candidates = (
        sub.get(36867),
        sub.get(36868),
        exif.get(36867),
        exif.get(36868),
        exif.get(306),
    )
    for value in candidates:
        if value:
            try:
                parsed = datetime.strptime(str(value).strip(), "%Y:%m:%d %H:%M:%S")
                return parsed.strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue
    return None


def image_gps(path: str | Path) -> tuple[float | None, float | None, float | None]:
    try:
        _, _, gps = open_exif(path)
    except Exception:
        return None, None, None
    lat_dms, lat_ref = gps.get(2), gps.get(1)
    lon_dms, lon_ref = gps.get(4), gps.get(3)
    if not all((lat_dms, lat_ref, lon_dms, lon_ref)):
        return None, None, None

    def to_decimal(dms: Any, ref: Any) -> float:
        degrees, minutes, seconds = [float(value) for value in dms]
        decimal = degrees + minutes / 60 + seconds / 3600
        return -decimal if str(ref).upper() in {"S", "W"} else decimal

    try:
        altitude_value = gps.get(6)
        altitude = float(altitude_value) if altitude_value is not None else None
        if gps.get(5) == 1 and altitude is not None:
            altitude = -altitude
        return (
            round(to_decimal(lat_dms, lat_ref), 6),
            round(to_decimal(lon_dms, lon_ref), 6),
            altitude,
        )
    except (TypeError, ValueError, ZeroDivisionError):
        return None, None, None


def extract_image_metadata(path: str | Path) -> dict[str, Any]:
    try:
        with Image.open(path) as image:
            size = list(image.size)
            image_format = image.format
        exif, sub, _ = open_exif(path)
    except Exception as exc:
        return {"error": f"No se pudo leer el archivo: {exc}"}

    make, model = exif.get(271), exif.get(272)
    camera = " ".join(str(part) for part in (make, model) if part) or None
    lens = sub.get(42036) or exif.get(42036)
    lat, lon, altitude = image_gps(path)
    settings: list[str] = []
    if sub.get(33437):
        settings.append(f"f/{float(sub[33437]):g}")
    if sub.get(33434):
        exposure = float(sub[33434])
        settings.append(f"1/{round(1 / exposure)}s" if 0 < exposure < 1 else f"{exposure:g}s")
    if sub.get(34855):
        settings.append(f"ISO {sub[34855]}")
    if sub.get(37386):
        settings.append(f"{float(sub[37386]):.1f}mm")
    return {
        "size": size,
        "format": image_format,
        "camera": camera,
        "lens": str(lens) if lens else None,
        "datetime": image_datetime(path),
        "settings": " · ".join(settings) or None,
        "gps": {
            "lat": lat,
            "lon": lon,
            "altitude_m": round(altitude, 1) if altitude is not None else None,
            "dms": decimal_to_dms(lat, lon) if lat is not None and lon is not None else None,
        },
    }


def extract_metadata(path: str | Path) -> dict[str, Any]:
    if is_video(Path(path).name):
        return extract_video_metadata(path)
    return extract_image_metadata(path)
