"""Tests del módulo app.video_processor.

Generamos un MP4 corto on-the-fly con ffmpeg (lavfi color) — no se necesitan
fixtures binarios en el repo.
"""

import subprocess
from pathlib import Path

import pytest

import app.video_processor as video_processor
from app.ffmpeg_tools import FFmpegInstallation, resolve_ffmpeg
from app.video_processor import (
    VIDEO_EXTS,
    VideoProcessingError,
    _escape_for_drawtext,
    _ffprobe_json,
    _run_ffmpeg,
    extract_video_metadata,
    generate_thumbnail,
    is_video,
    process_video,
)


@pytest.fixture(scope="module")
def ffmpeg_installation() -> FFmpegInstallation:
    installation = resolve_ffmpeg()
    if not installation.available:
        pytest.skip("ffmpeg/ffprobe no instalados")
    assert installation.ffmpeg is not None and installation.ffprobe is not None
    return installation


@pytest.fixture
def short_mp4(tmp_path: Path, ffmpeg_installation: FFmpegInstallation) -> Path:
    """Crea un MP4 de 2 segundos, rojo, 320×240, sin audio.

    Usa el mismo selector de encoder que la app para que el test corra
    en cualquier ffmpeg (Fedora base, Ubuntu con libx264, etc.).
    """
    from app.video_processor import _pick_h264_encoder

    out = tmp_path / "input.mp4"
    encoder, enc_args = _pick_h264_encoder()
    subprocess.run(
        [
            str(ffmpeg_installation.ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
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
    assert meta["rotation_degrees"] == 0
    assert meta["has_audio"] is False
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
    monkeypatch.setattr(
        video_processor, "_run_ffmpeg", lambda command, **_kwargs: commands.append(command)
    )

    process_video(
        source,
        destination,
        timestamp="2026-05-15 12:34:56",
        latitude=41.403389,
        longitude=2.174028,
        photo_code="FL-20260515-A1B2C3",
        address="Carrer de Mallorca 401, Barcelona",
    )

    vf = commands[0][commands[0].index("-vf") + 1]
    assert "text='FL-20260515-A1B2C3'" in vf
    assert "x=20:y=20" in vf
    assert _escape_for_drawtext("41° 24' 12.2\" N, 2° 10' 26.5\" E") in vf
    assert "x=w-tw-20:y=h-th-20" in vf
    assert "Carrer de Mallorca 401\\, Barcelona" in vf
    assert "x=w-tw-20:y=h-(2*th)-32" in vf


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
    monkeypatch.setattr(
        video_processor, "_run_ffmpeg", lambda command, **_kwargs: commands.append(command)
    )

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


@pytest.mark.parametrize(
    ("suffix", "source_encoder", "extra_args"),
    [
        (".mov", "libx264", ["-preset", "ultrafast", "-crf", "28"]),
        (".m4v", "libx264", ["-preset", "ultrafast", "-crf", "28"]),
        (".webm", "libvpx", ["-deadline", "realtime", "-crf", "35", "-b:v", "0"]),
    ],
)
def test_process_video_accepts_supported_containers_and_codecs(
    tmp_path,
    ffmpeg_installation,
    suffix,
    source_encoder,
    extra_args,
):
    assert ffmpeg_installation.ffmpeg is not None
    encoders = subprocess.run(
        [str(ffmpeg_installation.ffmpeg), "-hide_banner", "-encoders"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    if source_encoder not in encoders:
        pytest.skip(f"encoder de fixture no disponible: {source_encoder}")
    source = tmp_path / f"source{suffix}"
    subprocess.run(
        [
            str(ffmpeg_installation.ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=160x120:d=0.5:r=12",
            "-an",
            "-c:v",
            source_encoder,
            *extra_args,
            "-pix_fmt",
            "yuv420p",
            str(source),
        ],
        check=True,
        capture_output=True,
    )

    output = tmp_path / f"processed-{suffix[1:]}.mp4"
    process_video(source, output, timestamp="2026-08-22 12:00:00", address="Medellín")

    metadata = extract_video_metadata(output)
    assert output.stat().st_size > 0
    assert metadata["codec"] == "h264"
    assert metadata["has_audio"] is False
    assert metadata["size"] == [160, 120]


def test_extract_metadata_uses_display_rotation_and_ignores_attached_picture(monkeypatch):
    monkeypatch.setattr(
        video_processor,
        "_ffprobe_json",
        lambda _path: {
            "format": {"duration": "2.5"},
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "mjpeg",
                    "width": 40,
                    "height": 40,
                    "disposition": {"attached_pic": 1},
                },
                {
                    "codec_type": "video",
                    "codec_name": "hevc",
                    "width": 1920,
                    "height": 1080,
                    "side_data_list": [{"rotation": -90}],
                },
                {"codec_type": "audio", "codec_name": "aac"},
            ],
        },
    )

    metadata = extract_video_metadata("rotated.mov")

    assert metadata["size"] == [1080, 1920]
    assert metadata["rotation_degrees"] == 270
    assert metadata["codec"] == "hevc"
    assert metadata["has_audio"] is True


def test_extract_metadata_rejects_invalid_gps_and_strange_values(monkeypatch):
    monkeypatch.setattr(
        video_processor,
        "_ffprobe_json",
        lambda _path: {
            "format": {
                "duration": "nan",
                "tags": {
                    "creation_time": {"unexpected": "mapping"},
                    "location": "+999.0-999.0+nan/",
                },
            },
            "streams": [{"codec_type": "video", "width": "?", "height": None}],
        },
    )

    metadata = extract_video_metadata("odd.mp4")

    assert metadata["duration_s"] is None
    assert metadata["gps"] == {"lat": None, "lon": None, "altitude_m": None}
    assert metadata["size"] == [None, None]


def test_extract_metadata_tolerates_malformed_ffprobe_shape(monkeypatch):
    monkeypatch.setattr(
        video_processor,
        "_ffprobe_json",
        lambda _path: {"format": ["unexpected"], "streams": [None, "bad-stream"]},
    )

    metadata = extract_video_metadata("odd.mov")

    assert metadata["codec"] is None
    assert metadata["size"] == [None, None]
    assert metadata["has_audio"] is False


def test_address_is_drawn_even_without_coordinates(tmp_path, monkeypatch):
    source = tmp_path / "input.mov"
    source.write_bytes(b"placeholder")
    commands = []
    monkeypatch.setattr(
        video_processor,
        "extract_video_metadata",
        lambda _path: {"duration_s": 8.0, "size": [1280, 720]},
    )
    monkeypatch.setattr(video_processor, "_pick_h264_encoder", lambda: ("libx264", []))
    monkeypatch.setattr(
        video_processor, "_run_ffmpeg", lambda command, **_kwargs: commands.append(command)
    )

    process_video(
        source,
        tmp_path / "output.mp4",
        timestamp="2026-08-22 12:00:00",
        address="  Calle 10\n Medellín  ",
    )

    command = commands[0]
    vf = command[command.index("-vf") + 1]
    assert "Calle 10 Medellín" in vf
    assert "x=w-tw-20:y=h-th-20" in vf
    assert ["-map", "0:a:0?"] == command[command.index("0:a:0?") - 1 : command.index("0:a:0?") + 1]
    assert "-map_metadata" in command
    assert "-map_chapters" in command


def test_video_coordinates_are_above_address_with_identical_text_style(tmp_path, monkeypatch):
    source = tmp_path / "input.mov"
    source.write_bytes(b"placeholder")
    commands = []
    monkeypatch.setattr(
        video_processor,
        "extract_video_metadata",
        lambda _path: {"duration_s": 8.0, "size": [1280, 720]},
    )
    monkeypatch.setattr(video_processor, "_pick_h264_encoder", lambda: ("libx264", []))
    monkeypatch.setattr(
        video_processor, "_run_ffmpeg", lambda command, **_kwargs: commands.append(command)
    )

    process_video(
        source,
        tmp_path / "output.mp4",
        timestamp="2026-08-22 12:00:00",
        latitude=6.2093857,
        longitude=-75.5708593,
        address="Carrera 43A, Medellín, Colombia",
    )

    vf = commands[0][commands[0].index("-vf") + 1]
    coordinate_filter = next(part for part in vf.split(",drawtext=") if "6°" in part)
    address_filter = next(part for part in vf.split(",drawtext=") if "Carrera 43A" in part)
    assert "y=h-(2*th)-32" in coordinate_filter
    assert "y=h-th-20" in address_filter
    for style in ("fontsize=", "fontcolor=white@0.95", "shadowx=2", "shadowy=2"):
        assert style in coordinate_filter
        assert style in address_filter


def test_run_ffmpeg_timeout_preserves_previous_output_and_removes_temporary(tmp_path, monkeypatch):
    destination = tmp_path / "existing.mp4"
    destination.write_bytes(b"previous-good-video")

    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(cmd="ffmpeg", timeout=1)

    monkeypatch.setattr(video_processor.subprocess, "run", timeout)

    with pytest.raises(VideoProcessingError, match="excedió el límite"):
        _run_ffmpeg(["ffmpeg", "-y", str(destination)], timeout=1)

    assert destination.read_bytes() == b"previous-good-video"
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_run_ffmpeg_publishes_output_atomically(tmp_path, monkeypatch):
    destination = tmp_path / "output.mp4"

    def successful(command, **_kwargs):
        Path(command[-1]).write_bytes(b"valid-video")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(video_processor.subprocess, "run", successful)

    _run_ffmpeg(["ffmpeg", "-y", str(destination)])

    assert destination.read_bytes() == b"valid-video"
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_ffprobe_timeout_has_readable_error(monkeypatch):
    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(cmd="ffprobe", timeout=30)

    monkeypatch.setattr(video_processor.subprocess, "run", timeout)

    with pytest.raises(VideoProcessingError, match="ffprobe excedió el límite"):
        _ffprobe_json("input.mp4")


def test_process_video_rejects_dangerous_or_invalid_arguments(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"placeholder")

    with pytest.raises(VideoProcessingError, match="sobrescribir"):
        process_video(source, source, timestamp="2026-08-22 12:00:00")
    with pytest.raises(VideoProcessingError, match="duración del rótulo"):
        process_video(
            source, tmp_path / "output.mp4", timestamp="now", overlay_seconds=float("nan")
        )
    with pytest.raises(VideoProcessingError, match="límite de tiempo"):
        process_video(source, tmp_path / "output.mp4", timestamp="now", timeout=0)


def test_real_rotation_is_applied_and_removed_from_processed_output(tmp_path, ffmpeg_installation):
    assert ffmpeg_installation.ffmpeg is not None
    base = tmp_path / "base.mp4"
    rotated = tmp_path / "rotated.mov"
    output = tmp_path / "processed.mp4"
    subprocess.run(
        [
            str(ffmpeg_installation.ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=160x120:d=0.5:r=12",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(base),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            str(ffmpeg_installation.ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-display_rotation",
            "90",
            "-i",
            str(base),
            "-c",
            "copy",
            str(rotated),
        ],
        check=True,
        capture_output=True,
    )

    assert extract_video_metadata(rotated)["size"] == [120, 160]
    process_video(rotated, output, timestamp="2026-08-22 12:00:00")
    processed_metadata = extract_video_metadata(output)

    assert processed_metadata["size"] == [120, 160]
    assert processed_metadata["rotation_degrees"] == 0
