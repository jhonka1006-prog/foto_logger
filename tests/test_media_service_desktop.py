from pathlib import Path

from PIL import Image

from app.database import get_image_by_id
from app.media_service import MediaService, make_candidate
from app.migration import sha256_file
from app.paths import AppPaths
from app.settings import Settings


def test_image_import_preserves_original_sha256_and_creates_derivatives(tmp_path):
    source = tmp_path / "cámara de viaje.png"
    Image.new("RGB", (96, 64), (18, 92, 163)).save(source)
    source_bytes = source.read_bytes()
    source_hash = sha256_file(source)
    paths = AppPaths.under(tmp_path / "app data")
    service = MediaService(paths, Settings(backups_enabled=False))

    candidate = make_candidate(source)
    result = service.import_candidate(candidate)

    assert result.success, result.error
    assert source.read_bytes() == source_bytes
    record = get_image_by_id(result.record_id, paths.database)
    assert record is not None
    assert record["original_name"] == source.name
    assert record["media_type"] == "image"
    assert record["sha256_original"] == source_hash
    assert record["photo_code"] == candidate.photo_code
    assert record["photo_code"].startswith("FL-")
    assert Path(record["original_path"]).read_bytes() == source_bytes
    assert Path(record["processed_path"]).is_file()
    assert Path(record["thumbnail_path"]).is_file()
    assert service.verify_original(result.record_id)

    Path(record["original_path"]).write_bytes(b"tampered")
    assert not service.verify_original(result.record_id)


def test_import_rejects_corrupt_image_without_leaving_library_artifacts(tmp_path):
    source = tmp_path / "broken.jpg"
    source.write_bytes(b"not a jpeg")
    paths = AppPaths.under(tmp_path / "data")
    MediaService(paths, Settings(backups_enabled=False))

    try:
        make_candidate(source)
    except Exception as exc:
        assert "corrupt" in str(exc).lower() or "imagen" in str(exc).lower()
    else:
        raise AssertionError("A corrupt JPG must not become an import candidate")

    assert not [item for item in paths.originals.rglob("*") if item.is_file()]
    assert not list(paths.processed.iterdir())
    assert not list(paths.thumbnails.iterdir())
