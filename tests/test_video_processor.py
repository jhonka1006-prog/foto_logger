"""Tests del módulo app.video_processor.

Generamos un MP4 corto on-the-fly con ffmpeg (lavfi color) — no se necesitan
fixtures binarios en el repo.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

import app.video_processor as video_processor
from app.video_processor import (
    VIDEO_EXTS,
    VideoProcessingError,
    _escape_for_drawtext,
    extract_video_metadata,
    generate_thumbnail,
    is_video,
    process_video,
)


@pytest.fixture
def short_mp4(tmp_path: Path) -> Path:
    """Crea un MP4 de 2 segundos, rojo, 320×240, sin audio.

    Usa el mismo selector de encoder que la app para que el test corra
    en cualquier ffmpeg (Fedora base, Ubuntu con libx264, etc.).
    """
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        pytest.skip("ffmpeg/ffprobe no instalado")
    from app.video_processor import _pick_h264_encoder

    out = tmp_path / "input.mp4"
    encoder, enc_args = _pick_h264_encoder()
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=320x240:d=2:r=30",
            "-c:v",
            encoder,
            *enc_args,
            "-pix_fmt",
            "yuv420p",
            str(out),
        ],
        check=True,
        capture_output=True,
    )
    return out


def test_is_video_detecta_extensiones():
    assert is_video("clip.mp4")
    assert is_video("IMG_0001.MOV")
    assert is_video("video.m4v")
    assert is_video("animacion.webm")
    assert not is_video("foto.jpg")
    assert not is_video("doc.pdf")
    assert not is_video("")
    assert VIDEO_EXTS == {"mp4", "mov", "m4v", "webm"}


def test_escape_for_drawtext_escapa_caracteres_problematicos():
    # ffmpeg drawtext usa : como separador de opciones y ' como delimitador.
    out = _escape_for_drawtext("2026-05-15 12:34:56")
    assert out == r"2026-05-15 12\:34\:56"

    out = _escape_for_drawtext("100% libre")
    assert out == r"100\% libre"

    out = _escape_for_drawtext("41° 24' 12.2\" N, 2° 10' 26.5\" E")
    assert out == "41° 24'\\\\'' 12.2\" N\\, 2° 10'\\\\'' 26.5\" E"


def test_extract_video_metadata_devuelve_size_y_duration(short_mp4):
    meta = extract_video_metadata(short_mp4)
    assert meta["size"] == [320, 240]
    assert meta["duration_s"] is not None
    assert 1.8 < meta["duration_s"] < 2.5
    assert meta["codec"] == "h264"
    # ffmpeg lavfi no añade GPS — los campos quedan en None pero existen.
    assert meta["gps"] == {"lat": None, "lon": None, "altitude_m": None}


def test_generate_thumbnail_produce_jpeg_valido(short_mp4, tmp_path):
    thumb = tmp_path / "thumb.jpg"
    generate_thumbnail(short_mp4, thumb)
    assert thumb.exists()
    # JPEG magic header: FF D8 FF
    assert thumb.read_bytes()[:3] == b"\xff\xd8\xff"


def test_process_video_quema_overlay_y_re_encode(short_mp4, tmp_path):
    out = tmp_path / "output.mp4"
    result = process_video(
        short_mp4,
        out,
        timestamp="2026-05-15 12:34:56",
        latitude=6.25944,
        longitude=-75.59236,
        photo_code="FL-20260515-A1B2C3",
    )
    assert result == out
    assert out.exists() and out.stat().st_size > 0

    # El output debe seguir siendo reproducible: ffprobe debe poder leer dimensiones.
    meta = extract_video_metadata(out)
    assert meta["size"] == [320, 240]
    assert meta["duration_s"] is not None and meta["duration_s"] > 1


def test_process_video_positions_code_and_coordinates_in_required_corners(tmp_path, monkeypatch):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"placeholder")
    destination = tmp_path / "output.mp4"
    commands = []

    monkeypatch.setattr(
        video_processor,
        "extract_video_metadata",
        lambda _path: {"duration_s": 10.0, "size": [1920, 1080]},
    )
    monkeypatch.setattr(video_processor, "_pick_h264_encoder", lambda: ("libx264", []))
    monkeypatch.setattr(video_processor, "_run_ffmpeg", lambda command: commands.append(command))

    process_video(
        source,
        destination,
        timestamp="2026-05-15 12:34:56",
        latitude=41.403389,
        longitude=2.174028,
        photo_code="FL-20260515-A1B2C3",
    )

    vf = commands[0][commands[0].index("-vf") + 1]
    assert "text='FL-20260515-A1B2C3'" in vf
    assert "x=20:y=20" in vf
    assert _escape_for_drawtext("41° 24' 12.2\" N, 2° 10' 26.5\" E") in vf
    assert "x=w-tw-20:y=h-th-20" in vf


def test_process_video_with_incomplete_coordinates_keeps_timestamp_on_right(tmp_path, monkeypatch):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"placeholder")
    commands = []
    monkeypatch.setattr(
        video_processor,
        "extract_video_metadata",
        lambda _path: {"duration_s": 10.0, "size": [1920, 1080]},
    )
    monkeypatch.setattr(video_processor, "_pick_h264_encoder", lambda: ("libx264", []))
    monkeypatch.setattr(video_processor, "_run_ffmpeg", lambda command: commands.append(command))

    process_video(
        source,
        tmp_path / "output.mp4",
        timestamp="2026-05-15 12:34:56",
        latitude=41.403389,
        longitude=None,
    )

    vf = commands[0][commands[0].index("-vf") + 1]
    assert "x=w-tw-20:y=h-th-20" in vf
    assert "41°" not in vf


def test_process_video_falla_con_archivo_inexistente(tmp_path):
    with pytest.raises(VideoProcessingError):
        process_video(
            tmp_path / "no-existe.mp4",
            tmp_path / "out.mp4",
            timestamp="2026-05-15 12:00:00",
        )
