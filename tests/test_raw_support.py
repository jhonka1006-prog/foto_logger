from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

import app.image_processor as image_processor
import app.metadata as metadata_module
from app.database import get_image_by_id
from app.errors import CorruptMediaError, RawDecoderUnavailableError
from app.image_processor import RAW_EXTENSIONS, add_timestamp, open_image, raw_image_size
from app.media_service import IMAGE_EXTENSIONS, MediaService, make_candidate
from app.metadata import extract_raw_metadata
from app.migration import sha256_file
from app.paths import AppPaths
from app.settings import Settings


class FakeLibRawError(Exception):
    pass


class FakeRaw:
    def __init__(self, pixels=None, *, size=(96, 64), flip=0):
        self.pixels = pixels
        self.sizes = SimpleNamespace(width=size[0], height=size[1], flip=flip)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def postprocess(self, **_kwargs):
        if self.pixels is None:
            return np.full((self.sizes.height, self.sizes.width, 3), (18, 92, 163), dtype=np.uint8)
        return self.pixels


def fake_rawpy(*, raw=None, error=None):
    def imread(_path):
        if error is not None:
            raise error
        return raw or FakeRaw()

    return SimpleNamespace(
        imread=imread,
        LibRawError=FakeLibRawError,
        ColorSpace=SimpleNamespace(sRGB=1),
    )


def test_all_requested_raw_extensions_are_supported():
    requested = {"dng", "cr2", "cr3", "nef", "arw", "raf", "orf", "rw2", "pef", "srw"}

    assert RAW_EXTENSIONS == requested
    assert requested <= IMAGE_EXTENSIONS


def test_raw_decode_returns_oriented_rgb_image(tmp_path, monkeypatch):
    source = tmp_path / "captura.CR3"
    source.write_bytes(b"unchanged raw container")
    pixels = np.full((40, 60, 3), (12, 34, 56), dtype=np.uint8)
    monkeypatch.setattr(image_processor, "_import_rawpy", lambda: fake_rawpy(raw=FakeRaw(pixels)))

    decoded = open_image(source)

    assert decoded.mode == "RGB"
    assert decoded.size == (60, 40)
    assert source.read_bytes() == b"unchanged raw container"


def test_raw_size_accounts_for_camera_orientation(tmp_path, monkeypatch):
    source = tmp_path / "portrait.nef"
    source.write_bytes(b"raw")
    monkeypatch.setattr(
        image_processor,
        "_import_rawpy",
        lambda: fake_rawpy(raw=FakeRaw(size=(6000, 4000), flip=6)),
    )

    assert raw_image_size(source) == (4000, 6000)


def test_raw_overlay_generates_valid_jpeg(tmp_path, monkeypatch):
    source = tmp_path / "capture.arw"
    destination = tmp_path / "processed.jpg"
    source.write_bytes(b"raw bytes stay intact")
    original = source.read_bytes()
    monkeypatch.setattr(image_processor, "_import_rawpy", lambda: fake_rawpy())

    add_timestamp(source, destination, timestamp="2026-08-22 11:30:00")

    assert source.read_bytes() == original
    with Image.open(destination) as processed:
        assert processed.format == "JPEG"
        assert processed.size == (96, 64)


def test_raw_import_preserves_original_byte_for_byte_and_creates_derivatives(tmp_path, monkeypatch):
    source = tmp_path / "viaje.dng"
    source_bytes = b"synthetic raw payload that must never change"
    source.write_bytes(source_bytes)
    source_hash = sha256_file(source)
    monkeypatch.setattr(image_processor, "_import_rawpy", lambda: fake_rawpy())
    monkeypatch.setattr(metadata_module, "_read_raw_exif", lambda _path: {})
    paths = AppPaths.under(tmp_path / "app-data")
    service = MediaService(paths, Settings(backups_enabled=False))

    candidate = make_candidate(source)
    result = service.import_candidate(candidate)

    assert result.success, result.error
    record = get_image_by_id(result.record_id, paths.database)
    assert record is not None
    assert record["original_name"] == "viaje.dng"
    assert record["sha256_original"] == source_hash
    assert Path(record["original_path"]).suffix == ".dng"
    assert Path(record["original_path"]).read_bytes() == source_bytes
    assert source.read_bytes() == source_bytes
    with Image.open(record["processed_path"]) as processed:
        assert processed.format == "JPEG"
    with Image.open(record["thumbnail_path"]) as thumbnail:
        assert thumbnail.format == "JPEG"
        assert max(thumbnail.size) <= 800
    assert service.verify_original(result.record_id)


def test_missing_raw_decoder_has_actionable_error(tmp_path, monkeypatch):
    source = tmp_path / "capture.raf"
    source.write_bytes(b"raw")

    def unavailable():
        raise RawDecoderUnavailableError(
            "No se puede abrir el archivo RAW porque LibRaw no está disponible."
        )

    monkeypatch.setattr(image_processor, "_import_rawpy", unavailable)

    with pytest.raises(RawDecoderUnavailableError, match="LibRaw.*disponible"):
        make_candidate(source)


def test_corrupt_raw_has_clear_error(tmp_path, monkeypatch):
    source = tmp_path / "broken.orf"
    source.write_bytes(b"not a real raw")
    monkeypatch.setattr(
        image_processor,
        "_import_rawpy",
        lambda: fake_rawpy(error=FakeLibRawError("bad data")),
    )

    with pytest.raises(CorruptMediaError, match="RAW corrupto"):
        make_candidate(source)


def test_raw_metadata_reads_camera_capture_and_gps(tmp_path, monkeypatch):
    class Tag:
        def __init__(self, text, values=None):
            self.text = text
            self.values = values if values is not None else [text]

        def __str__(self):
            return self.text

    source = tmp_path / "metadata.pef"
    source.write_bytes(b"raw")
    monkeypatch.setattr(image_processor, "_import_rawpy", lambda: fake_rawpy())
    monkeypatch.setattr(
        metadata_module,
        "_read_raw_exif",
        lambda _path: {
            "Image Make": Tag("Pentax"),
            "Image Model": Tag("K-1"),
            "EXIF LensModel": Tag("HD 35mm"),
            "EXIF DateTimeOriginal": Tag("2026:08:22 11:30:00"),
            "GPS GPSLatitude": Tag("6, 15, 34", [6, 15, 34]),
            "GPS GPSLatitudeRef": Tag("N"),
            "GPS GPSLongitude": Tag("75, 35, 35", [75, 35, 35]),
            "GPS GPSLongitudeRef": Tag("W"),
            "GPS GPSAltitude": Tag("1483", [1483]),
        },
    )

    result = extract_raw_metadata(source)

    assert result["format"] == "PEF"
    assert result["camera"] == "Pentax K-1"
    assert result["lens"] == "HD 35mm"
    assert result["datetime"] == "2026-08-22 11:30:00"
    assert result["gps"]["lat"] == pytest.approx(6.259444, abs=1e-6)
    assert result["gps"]["lon"] == pytest.approx(-75.593056, abs=1e-6)
    assert result["gps"]["altitude_m"] == 1483.0


def test_batch_creates_only_one_backup_after_successful_imports(tmp_path, monkeypatch):
    first = tmp_path / "one.jpg"
    second = tmp_path / "two.jpg"
    Image.new("RGB", (48, 32), (10, 20, 30)).save(first)
    Image.new("RGB", (48, 32), (30, 20, 10)).save(second)
    service = MediaService(AppPaths.under(tmp_path / "data"), Settings(backups_enabled=True))
    backups = []
    monkeypatch.setattr(service, "create_backup", lambda: backups.append("snapshot"))

    results = service.import_batch([make_candidate(first), make_candidate(second)])

    assert all(result.success for result in results)
    assert backups == ["snapshot"]


def test_backup_failure_does_not_destroy_committed_import(tmp_path, monkeypatch):
    source = tmp_path / "safe.jpg"
    Image.new("RGB", (48, 32), (10, 20, 30)).save(source)
    paths = AppPaths.under(tmp_path / "data")
    service = MediaService(paths, Settings(backups_enabled=True))

    def fail_backup():
        raise OSError("backup disk unavailable")

    monkeypatch.setattr(service, "create_backup", fail_backup)

    result = service.import_candidate(make_candidate(source))

    assert result.success
    record = get_image_by_id(result.record_id, paths.database)
    assert record is not None
    assert Path(record["original_path"]).is_file()
    assert Path(record["processed_path"]).is_file()
    assert Path(record["thumbnail_path"]).is_file()
