"""
Procesador de videos cortos (mp4 / mov / m4v / webm).

Espejo de `image_processor.py` pero para video:
  - Lee metadata (fecha de creación + GPS si el archivo la trae).
  - Genera un thumbnail JPEG del primer frame.
  - Re-encode el video aplicando timestamp + GPS quemados como overlay
    durante el primer y último segundo (no en todo el video, para no
    estorbar la visualización).

Implementación
--------------
ffmpeg via subprocess. PyAV existe pero `drawtext` con condicional `enable=`
es mucho más simple en CLI. Sin dependencias nuevas — ffmpeg ya está en el
sistema y es un binario estándar.

Decisiones de codificación
--------------------------
- video: libx264, CRF 22 (balance calidad/tamaño), preset 'fast'.
- audio: AAC 128 kbps (se preserva si el original lo tiene).
- `-movflags +faststart` para que el navegador pueda empezar a reproducir
  antes de descargar el archivo completo.
- `-pix_fmt yuv420p` para compatibilidad con Safari/iOS.

Errores
-------
Las funciones lanzan `VideoProcessingError` (subclase de RuntimeError) con
el stderr del ffmpeg para facilitar debugging.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
from pathlib import Path

from app.ffmpeg_tools import binary
from app.image_processor import _FONT_CANDIDATES, decimal_to_dms


def _font_path_for_ffmpeg() -> str | None:
    """Devuelve la primera ruta TrueType existente del catálogo compartido.

    ffmpeg.drawtext acepta `fontfile=<ruta>`. Si nada está disponible, retorna
    None y dejamos que ffmpeg use su default (Sans).
    """
    for path in _FONT_CANDIDATES:
        if os.path.exists(path):
            return path
    return None


logger = logging.getLogger(__name__)

VIDEO_EXTS = {"mp4", "mov", "m4v", "webm"}

# Cache del encoder elegido (se calcula una vez por proceso).
_VIDEO_ENCODER: tuple[str, list[str]] | None = None


def _pick_h264_encoder() -> tuple[str, list[str]]:
    """Devuelve (encoder_name, args_extra) para H.264 según lo que tenga ffmpeg.

    Prioridad: libx264 (rpmfusion en Fedora) → libopenh264 (Fedora base) →
    mpeg4 (último recurso, soporte universal pero menos eficiente).
    """
    global _VIDEO_ENCODER
    if _VIDEO_ENCODER is not None:
        return _VIDEO_ENCODER

    try:
        out = subprocess.run(
            [binary("ffmpeg"), "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        ).stdout
    except (subprocess.SubprocessError, FileNotFoundError):
        out = ""

    if " libx264 " in out:
        _VIDEO_ENCODER = ("libx264", ["-preset", "fast", "-crf", "22"])
    elif " libopenh264 " in out:
        # libopenh264 no soporta CRF; usamos bitrate medio (2 Mbps).
        _VIDEO_ENCODER = ("libopenh264", ["-b:v", "2M"])
    else:
        _VIDEO_ENCODER = ("mpeg4", ["-q:v", "5"])
    return _VIDEO_ENCODER


# Apple/Android codifican GPS en metadata como ISO 6709:
#   "+06.2594-075.5930+1483.300/"  (lat, lon, opcional altitud)
_ISO6709_RE = re.compile(r"^([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)(?:([+-]\d+(?:\.\d+)?))?/?$")


class VideoProcessingError(RuntimeError):
    """Indica que ffmpeg/ffprobe falló o el archivo no es procesable."""


def is_video(filename: str) -> bool:
    """True si la extensión está en `VIDEO_EXTS`."""
    if not filename or "." not in filename:
        return False
    return filename.rsplit(".", 1)[1].lower() in VIDEO_EXTS


def extract_video_metadata(path: str | Path) -> dict:
    """Devuelve {datetime, gps:{lat,lon,altitude_m}, duration_s, size:[w,h], codec}.

    Valores faltantes quedan en None. Nunca lanza — si ffprobe falla,
    retorna un dict con todos los campos en None y loggea warning.
    """
    result: dict = {
        "datetime": None,
        "gps": {"lat": None, "lon": None, "altitude_m": None},
        "duration_s": None,
        "size": [None, None],
        "codec": None,
    }
    try:
        raw = _ffprobe_json(path)
    except VideoProcessingError as exc:
        logger.warning("ffprobe falló en %s: %s", path, exc)
        return result

    fmt = raw.get("format", {}) or {}
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}

    # Duración
    try:
        duration_value = fmt.get("duration")
        if duration_value is not None:
            result["duration_s"] = float(duration_value)
    except (TypeError, ValueError):
        pass

    # Fecha de creación
    iso_date = tags.get("creation_time") or tags.get("date")
    if iso_date:
        # ej: "2026-05-15T12:34:56.000000Z" → "2026-05-15 12:34:56"
        m = re.match(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})", iso_date)
        if m:
            result["datetime"] = f"{m.group(1)} {m.group(2)}"

    # GPS — Apple/Android lo guardan en tag `location` o `com.apple.quicktime.location.ISO6709`
    loc_str = (
        tags.get("location")
        or tags.get("com.apple.quicktime.location.iso6709")
        or tags.get("location-eng")
    )
    if loc_str:
        match = _ISO6709_RE.match(loc_str.strip())
        if match:
            try:
                result["gps"]["lat"] = float(match.group(1))
                result["gps"]["lon"] = float(match.group(2))
                alt = match.group(3)
                if alt:
                    result["gps"]["altitude_m"] = float(alt)
            except ValueError:
                pass

    # Primer stream de video → resolución y codec
    for stream in raw.get("streams", []) or []:
        if stream.get("codec_type") == "video":
            try:
                result["size"] = [int(stream["width"]), int(stream["height"])]
            except (KeyError, ValueError, TypeError):
                pass
            result["codec"] = stream.get("codec_name")
            break

    return result


def generate_thumbnail(
    video_path: str | Path,
    output_path: str | Path,
    at_second: float = 0.0,
    max_side: int = 800,
) -> None:
    """Extrae un frame del video a `at_second` y lo guarda como JPEG.

    Usado por la galería para mostrar un preview del video.
    """
    video_path = Path(video_path)
    output_path = Path(output_path)

    if not video_path.exists():
        raise VideoProcessingError(f"No existe el video: {video_path}")

    cmd = [
        binary("ffmpeg"),
        "-y",
        "-ss",
        str(at_second),
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-vf",
        f"scale='if(gt(iw,ih),min({max_side},iw),-2)':'if(gt(ih,iw),min({max_side},ih),-2)'",
        "-q:v",
        "3",
        str(output_path),
    ]
    _run_ffmpeg(cmd)


def process_video(
    input_path: str | Path,
    output_path: str | Path,
    timestamp: str,
    latitude: float | None = None,
    longitude: float | None = None,
    overlay_seconds: float = 1.5,
    *,
    position: str = "bottom",
    scale: float = 1.0,
    photo_code: str | None = None,
) -> Path:
    """Re-encode el video con timestamp + GPS quemados al inicio y al final.

    El overlay aparece durante `overlay_seconds` al principio y otros tantos
    al final del clip. Si el video es muy corto (<2 × overlay_seconds) el
    overlay se muestra durante todo el clip.

    Args:
        input_path: ruta del video original (mp4/mov/m4v/webm).
        output_path: ruta de salida (recomendado: .mp4).
        timestamp: "YYYY-MM-DD HH:MM:SS" — lo que va quemado.
        latitude/longitude: opcionales. Si vienen, se queman como DMS.
        overlay_seconds: ventana de tiempo del overlay.

    Returns:
        Path del archivo creado.

    Raises:
        VideoProcessingError si ffmpeg falla.
    """
    input_path = Path(input_path)
    output_path = Path(output_path)

    if not input_path.exists():
        raise VideoProcessingError(f"No existe el video: {input_path}")

    video_metadata = extract_video_metadata(input_path)
    duration = video_metadata.get("duration_s")
    if duration is None or duration <= 0:
        # No conocemos la duración — mostramos overlay todo el video.
        enable_expr = "1"
    else:
        # Si el video es muy corto, mostramos todo el tiempo.
        if duration < overlay_seconds * 2 + 0.5:
            enable_expr = "1"
        else:
            end_start = duration - overlay_seconds
            enable_expr = f"lte(t,{overlay_seconds:.2f})+gte(t,{end_start:.2f})"

    font_path = _font_path_for_ffmpeg()
    font_arg = f"fontfile='{font_path}':" if font_path else ""

    filters = []
    divisor = max(11.0, min(44.0, 22.0 / max(0.5, min(float(scale), 2.0))))
    height = video_metadata.get("size", [None, None])[1] or 720
    # FFmpeg 9's drawtext accepts expressions for most positions but some
    # builds reject a fractional fontsize expression at runtime. Resolve it
    # once from the probed frame height and pass an integer instead.
    font_size = max(12, round(float(height) / divisor))
    y_position = "20" if position == "top" else "h-th-20"
    has_coordinates = latitude is not None and longitude is not None
    timestamp_safe = _escape_for_drawtext(timestamp)
    timestamp_x = "w-tw-20" if position == "top" or not has_coordinates else "20"
    filters.append(
        f"drawtext={font_arg}text='{timestamp_safe}':"
        f"fontsize={font_size}:fontcolor=white@0.95:"
        f"shadowx=2:shadowy=2:shadowcolor=black@0.7:"
        f"x={timestamp_x}:y={y_position}:"
        f"enable='{enable_expr}'"
    )
    if photo_code:
        code_safe = _escape_for_drawtext(photo_code)
        filters.append(
            f"drawtext={font_arg}text='{code_safe}':"
            f"fontsize={font_size}:fontcolor=white@0.95:"
            f"shadowx=2:shadowy=2:shadowcolor=black@0.7:"
            "x=20:y=20:"
            f"enable='{enable_expr}'"
        )
    if has_coordinates:
        assert latitude is not None and longitude is not None
        dms_safe = _escape_for_drawtext(decimal_to_dms(latitude, longitude))
        filters.append(
            f"drawtext={font_arg}text='{dms_safe}':"
            f"fontsize={font_size}:fontcolor=white@0.95:"
            f"shadowx=2:shadowy=2:shadowcolor=black@0.7:"
            f"x=w-tw-20:y=h-th-20:"
            f"enable='{enable_expr}'"
        )

    vf = ",".join(filters)
    encoder, enc_args = _pick_h264_encoder()

    cmd = [
        binary("ffmpeg"),
        "-y",
        "-i",
        str(input_path),
        "-vf",
        vf,
        "-c:v",
        encoder,
        *enc_args,
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    _run_ffmpeg(cmd)
    return output_path


# -------- helpers ------------------------------------------------------


def _ffprobe_json(path: str | Path) -> dict:
    cmd = [
        binary("ffprobe"),
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, check=True, text=True, timeout=30)
    except subprocess.CalledProcessError as exc:
        raise VideoProcessingError(f"ffprobe error: {exc.stderr}") from exc
    except FileNotFoundError as exc:
        raise VideoProcessingError("ffprobe no está instalado") from exc
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError as exc:
        raise VideoProcessingError(f"ffprobe devolvió JSON inválido: {exc}") from exc


def _probe_duration(path: str | Path) -> float | None:
    try:
        data = _ffprobe_json(path)
    except VideoProcessingError:
        return None
    try:
        return float(data.get("format", {}).get("duration"))
    except (TypeError, ValueError):
        return None


def _run_ffmpeg(cmd: list[str], timeout: int = 600) -> None:
    """Ejecuta ffmpeg sincrónico. Lanza VideoProcessingError con stderr en caso de fallo."""
    executable = Path(cmd[0])
    if executable.is_absolute() and not executable.is_file():
        raise VideoProcessingError(f"{cmd[0]} no está instalado")
    try:
        subprocess.run(cmd, capture_output=True, check=True, text=True, timeout=timeout)
    except subprocess.CalledProcessError as exc:
        # ffmpeg deja archivo parcial al fallar — lo limpiamos.
        out_path = Path(cmd[-1])
        if out_path.exists() and out_path != Path(cmd[0]):
            try:
                out_path.unlink()
            except OSError:
                pass
        stderr_tail = (exc.stderr or "").strip().splitlines()[-10:]
        raise VideoProcessingError("ffmpeg falló: " + "\n".join(stderr_tail)) from exc
    except subprocess.TimeoutExpired as exc:
        raise VideoProcessingError(f"ffmpeg timeout ({timeout}s)") from exc
    except FileNotFoundError as exc:
        raise VideoProcessingError(f"{cmd[0]} no está instalado") from exc


def _escape_for_drawtext(text: str) -> str:
    """Escapa caracteres especiales del filter drawtext de ffmpeg.

    El parser de filtergraph procesa el texto antes que drawtext. Las comas
    deben escaparse para no iniciar otro filtro y un apóstrofe debe cerrar la
    cadena, insertarse escapado y abrirla de nuevo. Este último detalle es
    necesario para DMS (minutos) en FFmpeg 9.
    """
    escaped = text.replace("\\", "\\\\")
    escaped = escaped.replace(":", r"\:").replace(",", r"\,")
    escaped = escaped.replace("'", "'\\\\''")
    return escaped.replace("%", r"\%")
