"""Media metadata extraction independent from Flask and the desktop UI."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import exifread
from PIL import Image

from app.errors import CorruptMediaError, RawDecoderUnavailableError
from app.image_processor import decimal_to_dms, is_raw_image, raw_image_size
from app.video_processor import extract_video_metadata, is_video


def _read_raw_exif(path: str | Path) -> dict[str, Any]:
    """Read camera metadata without modifying or fully demosaicing the RAW container."""
    try:
        with Path(path).open("rb") as stream:
            return exifread.process_file(stream, details=False, strict=False)
    except (OSError, ValueError):
        return {}


def _tag_text(tags: dict[str, Any], *names: str) -> str | None:
    for name in names:
        tag = tags.get(name)
        if tag is not None:
            text = " ".join(str(tag).split()).strip("\x00 ")
            if text:
                return text
    return None


def _number(value: Any) -> float:
    values = getattr(value, "values", value)
    if isinstance(values, (list, tuple)):
        if not values:
            raise ValueError("empty EXIF value")
        values = values[0]
    numerator = getattr(values, "num", None)
    denominator = getattr(values, "den", None)
    if numerator is not None and denominator is not None:
        if not denominator:
            raise ZeroDivisionError
        return float(numerator) / float(denominator)
    return float(values)


def _dms_number(value: Any) -> float:
    values = getattr(value, "values", value)
    if not isinstance(values, (list, tuple)) or len(values) < 3:
        raise ValueError("invalid GPS coordinate")
    degrees, minutes, seconds = (_number(component) for component in values[:3])
    return degrees + minutes / 60 + seconds / 3600


def _raw_datetime(tags: dict[str, Any]) -> str | None:
    value = _tag_text(
        tags,
        "EXIF DateTimeOriginal",
        "EXIF DateTimeDigitized",
        "Image DateTime",
    )
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y:%m:%d %H:%M:%S").strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _raw_gps(tags: dict[str, Any]) -> tuple[float | None, float | None, float | None]:
    latitude = tags.get("GPS GPSLatitude")
    longitude = tags.get("GPS GPSLongitude")
    lat_ref = _tag_text(tags, "GPS GPSLatitudeRef")
    lon_ref = _tag_text(tags, "GPS GPSLongitudeRef")
    if latitude is None or longitude is None or not lat_ref or not lon_ref:
        return None, None, None
    try:
        lat = _dms_number(latitude)
        lon = _dms_number(longitude)
        if lat_ref.upper().startswith("S"):
            lat = -lat
        if lon_ref.upper().startswith("W"):
            lon = -lon
        altitude_tag = tags.get("GPS GPSAltitude")
        altitude = _number(altitude_tag) if altitude_tag is not None else None
        altitude_ref = tags.get("GPS GPSAltitudeRef")
        if altitude is not None and altitude_ref is not None and _number(altitude_ref) == 1:
            altitude = -altitude
        return round(lat, 6), round(lon, 6), altitude
    except (TypeError, ValueError, ZeroDivisionError):
        return None, None, None


def _raw_settings(tags: dict[str, Any]) -> str | None:
    settings: list[str] = []
    try:
        aperture = tags.get("EXIF FNumber")
        if aperture is not None:
            settings.append(f"f/{_number(aperture):g}")
        exposure_tag = tags.get("EXIF ExposureTime")
        if exposure_tag is not None:
            exposure = _number(exposure_tag)
            settings.append(f"1/{round(1 / exposure)}s" if 0 < exposure < 1 else f"{exposure:g}s")
        iso = _tag_text(tags, "EXIF ISOSpeedRatings", "EXIF PhotographicSensitivity")
        if iso:
            settings.append(f"ISO {iso}")
        focal_length = tags.get("EXIF FocalLength")
        if focal_length is not None:
            settings.append(f"{_number(focal_length):.1f}mm")
    except (TypeError, ValueError, ZeroDivisionError):
        # A malformed optional setting must not discard valid camera/GPS metadata.
        pass
    return " · ".join(settings) or None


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
    if is_raw_image(path):
        return _raw_datetime(_read_raw_exif(path))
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
    if is_raw_image(path):
        return _raw_gps(_read_raw_exif(path))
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
    if is_raw_image(path):
        return extract_raw_metadata(path)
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


def extract_raw_metadata(path: str | Path) -> dict[str, Any]:
    try:
        size = list(raw_image_size(path))
    except RawDecoderUnavailableError:
        raise
    except CorruptMediaError as exc:
        return {"error": str(exc)}

    tags = _read_raw_exif(path)
    make = _tag_text(tags, "Image Make")
    model = _tag_text(tags, "Image Model")
    camera = " ".join(part for part in (make, model) if part) or None
    lens = _tag_text(tags, "EXIF LensModel", "EXIF LensInfo")
    lat, lon, altitude = _raw_gps(tags)
    return {
        "size": size,
        "format": Path(path).suffix.lstrip(".").upper(),
        "camera": camera,
        "lens": lens,
        "datetime": _raw_datetime(tags),
        "settings": _raw_settings(tags),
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
