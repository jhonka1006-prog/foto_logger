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
import math
import os
import re
import subprocess
import uuid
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
FFPROBE_TIMEOUT_SECONDS = 30
FFMPEG_TIMEOUT_SECONDS = 600
MAX_OVERLAY_SECONDS = 60.0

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
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=10,
        ).stdout
    except (OSError, subprocess.SubprocessError):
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
        "rotation_degrees": 0,
        "has_audio": False,
    }
    try:
        raw = _ffprobe_json(path)
    except VideoProcessingError as exc:
        logger.warning("ffprobe falló en %s: %s", path, exc)
        return result
    if not isinstance(raw, dict):
        logger.warning("ffprobe devolvió una estructura inesperada para %s", path)
        return result

    fmt_value = raw.get("format", {}) or {}
    fmt = fmt_value if isinstance(fmt_value, dict) else {}
    tags = _normalized_tags(fmt.get("tags"))

    streams_value = raw.get("streams", []) or []
    streams = (
        [stream for stream in streams_value if isinstance(stream, dict)]
        if isinstance(streams_value, list)
        else []
    )
    video_stream = next(
        (
            stream
            for stream in streams
            if stream.get("codec_type") == "video" and not _is_attached_picture(stream)
        ),
        None,
    )
    if video_stream is None:
        video_stream = next(
            (stream for stream in streams if stream.get("codec_type") == "video"), None
        )
    result["has_audio"] = any(stream.get("codec_type") == "audio" for stream in streams)

    # Duración
    try:
        duration_value = fmt.get("duration")
        if duration_value is None and video_stream:
            duration_value = video_stream.get("duration")
        if duration_value is not None:
            duration = float(duration_value)
            if math.isfinite(duration) and duration > 0:
                result["duration_s"] = duration
    except (TypeError, ValueError):
        pass

    # Fecha de creación
    stream_tags = _normalized_tags(video_stream.get("tags") if video_stream else None)
    iso_date = (
        tags.get("creation_time")
        or tags.get("date")
        or tags.get("com.apple.quicktime.creationdate")
        or stream_tags.get("creation_time")
        or stream_tags.get("date")
        or stream_tags.get("com.apple.quicktime.creationdate")
    )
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
        or stream_tags.get("location")
        or stream_tags.get("com.apple.quicktime.location.iso6709")
        or stream_tags.get("location-eng")
    )
    if loc_str:
        match = _ISO6709_RE.match(loc_str.strip())
        if match:
            try:
                latitude = float(match.group(1))
                longitude = float(match.group(2))
                if math.isfinite(latitude) and math.isfinite(longitude):
                    if -90 <= latitude <= 90 and -180 <= longitude <= 180:
                        result["gps"]["lat"] = latitude
                        result["gps"]["lon"] = longitude
                        alt = match.group(3)
                        if alt:
                            altitude = float(alt)
                            if math.isfinite(altitude):
                                result["gps"]["altitude_m"] = altitude
            except ValueError:
                pass

    # Primer stream de video → resolución y codec
    if video_stream:
        try:
            width = int(video_stream["width"])
            height = int(video_stream["height"])
            rotation = _stream_rotation(video_stream)
            result["rotation_degrees"] = rotation
            # FFmpeg auto-rotates before applying our filters. Report the same
            # display dimensions so font sizing and callers agree with output.
            if rotation in {90, 270}:
                width, height = height, width
            result["size"] = [width, height]
        except (KeyError, ValueError, TypeError):
            pass
        result["codec"] = video_stream.get("codec_name")

    return result


def generate_thumbnail(
    video_path: str | Path,
    output_path: str | Path,
    at_second: float = 0.0,
    max_side: int = 800,
    *,
    timeout: int = FFPROBE_TIMEOUT_SECONDS,
) -> None:
    """Extrae un frame del video a `at_second` y lo guarda como JPEG.

    Usado por la galería para mostrar un preview del video.
    """
    video_path = Path(video_path)
    output_path = Path(output_path)

    if not video_path.is_file():
        raise VideoProcessingError(f"No existe el video: {video_path}")
    if _same_path(video_path, output_path):
        raise VideoProcessingError("El thumbnail no puede sobrescribir el video original")
    try:
        at_second = float(at_second)
    except (TypeError, ValueError) as exc:
        raise VideoProcessingError("El instante del thumbnail no es válido") from exc
    if not math.isfinite(at_second) or at_second < 0:
        raise VideoProcessingError("El instante del thumbnail debe ser un número positivo")
    if isinstance(max_side, bool) or not isinstance(max_side, int) or not 64 <= max_side <= 4096:
        raise VideoProcessingError("El tamaño del thumbnail debe estar entre 64 y 4096 px")
    timeout = _validated_timeout(timeout)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        binary("ffmpeg"),
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-y",
        "-ss",
        f"{at_second:.3f}",
        "-autorotate",
        "-i",
        str(video_path),
        "-map",
        "0:v:0",
        "-frames:v",
        "1",
        "-an",
        "-sn",
        "-dn",
        "-vf",
        f"scale='if(gt(iw,ih),min({max_side},iw),-2)':'if(gt(ih,iw),min({max_side},ih),-2)'",
        "-q:v",
        "3",
        str(output_path),
    ]
    _run_ffmpeg(cmd, timeout=timeout)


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
    address: str | None = None,
    timeout: int = FFMPEG_TIMEOUT_SECONDS,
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

    if not input_path.is_file():
        raise VideoProcessingError(f"No existe el video: {input_path}")
    if _same_path(input_path, output_path):
        raise VideoProcessingError("La salida no puede sobrescribir el video original")
    if not is_video(input_path.name):
        raise VideoProcessingError("Formato de video no soportado. Usa MOV, MP4, M4V o WEBM.")
    try:
        overlay_seconds = float(overlay_seconds)
    except (TypeError, ValueError) as exc:
        raise VideoProcessingError("La duración del rótulo no es válida") from exc
    if not math.isfinite(overlay_seconds) or not 0 < overlay_seconds <= MAX_OVERLAY_SECONDS:
        raise VideoProcessingError(
            f"La duración del rótulo debe estar entre 0 y {MAX_OVERLAY_SECONDS:g} segundos"
        )
    timeout = _validated_timeout(timeout)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    video_metadata = extract_video_metadata(input_path)
    duration = _positive_finite_float(video_metadata.get("duration_s"))
    if duration is None:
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
    font_arg = f"fontfile='{_escape_for_drawtext(font_path)}':" if font_path else ""

    filters = []
    safe_scale = _bounded_scale(scale)
    divisor = max(11.0, min(44.0, 22.0 / safe_scale))
    dimensions = video_metadata.get("size") or [None, None]
    width = _positive_dimension(dimensions, 0, 1280)
    height = _positive_dimension(dimensions, 1, 720)
    # FFmpeg 9's drawtext accepts expressions for most positions but some
    # builds reject a fractional fontsize expression at runtime. Resolve it
    # once from the probed frame height and pass an integer instead.
    font_size = max(12, round(float(height) / divisor))
    y_position = "20" if position == "top" else "h-th-20"
    has_coordinates = _valid_coordinate_pair(latitude, longitude)
    normalized_address = " ".join(str(address).split()) if address else ""
    address_text = (
        _fit_overlay_text(normalized_address, width, font_size) if normalized_address else ""
    )
    has_location = has_coordinates or bool(address_text)
    timestamp_safe = _escape_for_drawtext(str(timestamp)[:100])
    timestamp_x = "w-tw-20" if position == "top" or not has_location else "20"
    filters.append(
        f"drawtext={font_arg}text='{timestamp_safe}':"
        f"fontsize={font_size}:fontcolor=white@0.95:"
        f"shadowx=2:shadowy=2:shadowcolor=black@0.7:"
        f"x={timestamp_x}:y={y_position}:"
        f"enable='{enable_expr}'"
    )
    if photo_code:
        code_safe = _escape_for_drawtext(str(photo_code)[:64])
        filters.append(
            f"drawtext={font_arg}text='{code_safe}':"
            f"fontsize={font_size}:fontcolor=white@0.95:"
            f"shadowx=2:shadowy=2:shadowcolor=black@0.7:"
            "x=20:y=20:"
            f"enable='{enable_expr}'"
        )
    if has_coordinates:
        assert latitude is not None and longitude is not None
        dms_safe = _escape_for_drawtext(decimal_to_dms(float(latitude), float(longitude)))
        filters.append(
            f"drawtext={font_arg}text='{dms_safe}':"
            f"fontsize={font_size}:fontcolor=white@0.95:"
            f"shadowx=2:shadowy=2:shadowcolor=black@0.7:"
            f"x=w-tw-20:y=h-th-20:"
            f"enable='{enable_expr}'"
        )
    if address_text:
        address_safe = _escape_for_drawtext(address_text)
        address_y = "h-(2*th)-32" if has_coordinates else "h-th-20"
        filters.append(
            f"drawtext={font_arg}text='{address_safe}':"
            f"fontsize={font_size}:fontcolor=white@0.95:"
            f"shadowx=2:shadowy=2:shadowcolor=black@0.7:"
            f"x=w-tw-20:y={address_y}:"
            f"enable='{enable_expr}'"
        )

    # H.264/yuv420p needs even dimensions. Padding at most one pixel keeps
    # portrait/rotated and unusual phone clips processable without cropping.
    vf = ",".join(["pad=ceil(iw/2)*2:ceil(ih/2)*2", *filters])
    encoder, enc_args = _pick_h264_encoder()

    video_codec_args = ["-c:v", encoder, *enc_args, "-pix_fmt", "yuv420p"]
    if encoder != "mpeg4":
        video_codec_args.extend(["-tag:v", "avc1"])

    cmd = [
        binary("ffmpeg"),
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-y",
        "-autorotate",
        "-i",
        str(input_path),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-sn",
        "-dn",
        "-vf",
        vf,
        *video_codec_args,
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        "-map_metadata",
        "-1",
        "-map_chapters",
        "-1",
        "-metadata:s:v:0",
        "rotate=0",
        "-avoid_negative_ts",
        "make_zero",
        "-max_muxing_queue_size",
        "2048",
        "-f",
        "mp4",
        str(output_path),
    ]
    _run_ffmpeg(cmd, timeout=timeout)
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
        out = subprocess.run(
            cmd,
            capture_output=True,
            check=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=FFPROBE_TIMEOUT_SECONDS,
        )
    except subprocess.CalledProcessError as exc:
        raise VideoProcessingError(
            f"ffprobe no pudo leer el video: {_stderr_summary(exc.stderr)}"
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise VideoProcessingError(
            f"ffprobe excedió el límite de {FFPROBE_TIMEOUT_SECONDS}s"
        ) from exc
    except FileNotFoundError as exc:
        raise VideoProcessingError("ffprobe no está instalado") from exc
    except OSError as exc:
        raise VideoProcessingError(f"No se pudo ejecutar ffprobe: {exc}") from exc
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


def _run_ffmpeg(cmd: list[str], timeout: int = FFMPEG_TIMEOUT_SECONDS) -> None:
    """Run ffmpeg into a sibling temporary and publish it atomically.

    A failed or timed-out conversion never truncates a previous derivative and
    never leaves a file that the gallery could mistake for valid media.
    """
    if len(cmd) < 2:
        raise VideoProcessingError("Comando ffmpeg incompleto")
    executable = Path(cmd[0])
    if executable.is_absolute() and not executable.is_file():
        raise VideoProcessingError(f"{cmd[0]} no está instalado")
    timeout = _validated_timeout(timeout)
    out_path = Path(cmd[-1])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    suffix = out_path.suffix or ".media"
    temporary = out_path.with_name(f".{out_path.stem}.{uuid.uuid4().hex}.tmp{suffix}")
    run_cmd = [*cmd[:-1], str(temporary)]
    try:
        subprocess.run(
            run_cmd,
            capture_output=True,
            check=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise VideoProcessingError("ffmpeg terminó sin producir un archivo válido")
        os.replace(temporary, out_path)
    except subprocess.CalledProcessError as exc:
        raise VideoProcessingError(
            "ffmpeg no pudo procesar el video: " + _stderr_summary(exc.stderr)
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise VideoProcessingError(f"ffmpeg excedió el límite de {timeout}s") from exc
    except FileNotFoundError as exc:
        raise VideoProcessingError(f"{cmd[0]} no está instalado") from exc
    except OSError as exc:
        raise VideoProcessingError(f"No se pudo guardar el video procesado: {exc}") from exc
    finally:
        temporary.unlink(missing_ok=True)


def _normalized_tags(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {str(key).lower(): str(item) for key, item in value.items() if item is not None}


def _is_attached_picture(stream: dict) -> bool:
    disposition = stream.get("disposition") or {}
    return bool(isinstance(disposition, dict) and disposition.get("attached_pic"))


def _stream_rotation(stream: dict) -> int:
    candidates: list[object] = []
    tags = stream.get("tags") or {}
    if isinstance(tags, dict):
        candidates.append(tags.get("rotate"))
    for side_data in stream.get("side_data_list") or []:
        if isinstance(side_data, dict):
            candidates.append(side_data.get("rotation"))
    for value in candidates:
        try:
            rotation = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if math.isfinite(rotation):
            return int(round(rotation)) % 360
    return 0


def _valid_coordinate_pair(latitude: object, longitude: object) -> bool:
    try:
        lat = float(latitude)  # type: ignore[arg-type]
        lon = float(longitude)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180


def _bounded_scale(value: object) -> float:
    try:
        numeric = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 1.0
    if not math.isfinite(numeric):
        return 1.0
    return max(0.5, min(numeric, 2.0))


def _positive_dimension(dimensions: object, index: int, fallback: int) -> int:
    try:
        value = int(dimensions[index])  # type: ignore[index]
    except (IndexError, KeyError, TypeError, ValueError):
        return fallback
    return value if value > 0 else fallback


def _positive_finite_float(value: object) -> float | None:
    try:
        numeric = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return numeric if math.isfinite(numeric) and numeric > 0 else None


def _fit_overlay_text(text: str, width: int, font_size: int) -> str:
    """Fit one address line to the display width and cap hostile metadata."""
    max_chars = max(12, min(180, int((max(width, 100) - 40) / max(font_size * 0.58, 1))))
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max_chars]
    return text[: max_chars - 1].rstrip() + "…"


def _same_path(first: Path, second: Path) -> bool:
    try:
        return first.resolve() == second.resolve()
    except OSError:
        return os.path.abspath(first) == os.path.abspath(second)


def _validated_timeout(value: object) -> int:
    if isinstance(value, bool):
        raise VideoProcessingError("El límite de tiempo de video no es válido")
    try:
        timeout = int(value)  # type: ignore[arg-type, call-overload]
    except (TypeError, ValueError) as exc:
        raise VideoProcessingError("El límite de tiempo de video no es válido") from exc
    if not 1 <= timeout <= 3600:
        raise VideoProcessingError("El límite de tiempo de video debe estar entre 1 y 3600s")
    return timeout


def _stderr_summary(stderr: object) -> str:
    text = str(stderr or "").replace("\x00", "").strip()
    lines = [line.strip()[:500] for line in text.splitlines() if line.strip()][-10:]
    return "\n".join(lines)[:3000] or "detalle no disponible"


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
