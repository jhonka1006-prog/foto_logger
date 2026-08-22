"""Focused integration coverage for the native desktop data pipeline."""

from __future__ import annotations

import sqlite3
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from app.backup import backup_data, restore_backup
from app.database import get_image_by_id, init_db, insert_image
from app.ffmpeg_tools import FFmpegInstallation, resolve_ffmpeg
from app.media_service import MediaService, make_candidate
from app.migration import migrate_legacy_data, sha256_file
from app.paths import AppPaths
from app.settings import Settings


@pytest.fixture
def working_ffmpeg() -> FFmpegInstallation:
    """Skip only when the application's own FFmpeg resolution is unavailable."""
    installation = resolve_ffmpeg()
    if not installation.available:
        pytest.skip("ffmpeg/ffprobe no disponibles mediante bundle, entorno o PATH")
    assert installation.ffmpeg is not None
    assert installation.ffprobe is not None
    try:
        for executable in (installation.ffmpeg, installation.ffprobe):
            subprocess.run(
                [str(executable), "-version"],
                check=True,
                capture_output=True,
                timeout=10,
            )
    except (OSError, subprocess.SubprocessError) as exc:
        pytest.skip(f"ffmpeg/ffprobe resueltos pero no ejecutables: {exc}")
    return installation


def test_real_video_import_preserves_original_and_registers_derivatives(
    tmp_path: Path, working_ffmpeg: FFmpegInstallation
) -> None:
    source = tmp_path / "vídeo fuente.mp4"
    assert working_ffmpeg.ffmpeg is not None
    subprocess.run(
        [
            str(working_ffmpeg.ffmpeg),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=royalblue:s=160x120:d=0.8:r=12",
            "-c:v",
            "mpeg4",
            "-q:v",
            "5",
            "-pix_fmt",
            "yuv420p",
            str(source),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    source_hash = sha256_file(source)
    source_bytes = source.read_bytes()
    paths = AppPaths.under(tmp_path / "desktop data")
    service = MediaService(paths, Settings(backups_enabled=False))

    result = service.import_candidate(make_candidate(source))

    assert result.success, result.error
    assert result.record_id is not None
    record = get_image_by_id(result.record_id, paths.database)
    assert record is not None
    assert record["media_type"] == "video"
    assert record["original_name"] == source.name
    assert record["sha256_original"] == source_hash
    original = Path(record["original_path"])
    processed = Path(record["processed_path"])
    thumbnail = Path(record["thumbnail_path"])
    assert source.read_bytes() == source_bytes
    assert original.read_bytes() == source_bytes
    assert sha256_file(original) == source_hash
    assert processed.suffix == ".mp4"
    assert processed.is_file() and processed.stat().st_size > 0
    assert thumbnail.is_file() and thumbnail.stat().st_size > 0
    with Image.open(thumbnail) as image:
        image.verify()
        assert image.format == "JPEG"
    assert service.verify_original(result.record_id)


def test_restore_backup_restores_database_and_every_media_tree(tmp_path: Path) -> None:
    paths = AppPaths.under(tmp_path / "library").ensure()
    init_db(paths.database)
    original = paths.originals / "photo.jpg"
    processed = paths.processed / "photo.jpg"
    thumbnail = paths.thumbnails / "photo.jpg"
    original.write_bytes(b"original-at-snapshot")
    processed.write_bytes(b"processed-at-snapshot")
    thumbnail.write_bytes(b"thumbnail-at-snapshot")
    record_id = insert_image(
        filename=processed.name,
        original_path=str(original),
        processed_path=str(processed),
        created_at="2026-08-21 10:00:00",
        processed_at="2026-08-21 10:00:01",
        thumbnail_path=str(thumbnail),
        db_path=paths.database,
        original_name="snapshot-photo.jpg",
        sha256_original=sha256_file(original),
    )
    snapshot = backup_data(
        paths.database,
        paths.processed,
        paths.backups,
        originals_dir=paths.originals,
        thumbnails_dir=paths.thumbnails,
    )
    assert snapshot is not None

    original.write_bytes(b"original-after-snapshot")
    processed.write_bytes(b"processed-after-snapshot")
    thumbnail.write_bytes(b"thumbnail-after-snapshot")
    extra_after_snapshot = paths.processed / "extra-after-snapshot.jpg"
    extra_after_snapshot.write_bytes(b"must-not-survive-restore")
    with sqlite3.connect(paths.database) as connection:
        connection.execute("UPDATE images SET original_name='mutated.jpg' WHERE id=?", (record_id,))

    safety = restore_backup(
        snapshot,
        paths.database,
        paths.processed,
        paths.backups,
        originals_dir=paths.originals,
        thumbnails_dir=paths.thumbnails,
    )

    assert safety.is_dir() and safety != snapshot
    restored = get_image_by_id(record_id, paths.database)
    assert restored is not None
    assert restored["original_name"] == "snapshot-photo.jpg"
    restored_original = Path(restored["original_path"])
    assert restored_original.parent == paths.original_images
    assert restored_original.read_bytes() == b"original-at-snapshot"
    assert processed.read_bytes() == b"processed-at-snapshot"
    assert thumbnail.read_bytes() == b"thumbnail-at-snapshot"
    assert not extra_after_snapshot.exists()
    with sqlite3.connect(safety / "database.db") as connection:
        assert connection.execute(
            "SELECT original_name FROM images WHERE id=?", (record_id,)
        ).fetchone() == ("mutated.jpg",)


def test_migration_rewrites_valid_images_table_away_from_legacy_paths(
    tmp_path: Path,
) -> None:
    legacy = tmp_path / "legacy" / "data"
    legacy_originals = legacy / "images_original" / "nested"
    legacy_processed = legacy / "images_processed"
    legacy_originals.mkdir(parents=True)
    legacy_processed.mkdir(parents=True)
    original = legacy_originals / "photo.jpg"
    processed = legacy_processed / "photo.jpg"
    legacy_thumbnail = legacy_processed / "thumb.jpg"
    original.write_bytes(b"legacy-original")
    processed.write_bytes(b"legacy-processed")
    legacy_thumbnail.write_bytes(b"legacy-thumbnail")
    legacy_db = legacy / "database.db"
    init_db(legacy_db)
    record_id = insert_image(
        filename=processed.name,
        original_path=str(original),
        processed_path=str(processed),
        created_at="2025-01-02 03:04:05",
        processed_at="2025-01-02 03:04:06",
        thumbnail_path=str(legacy_thumbnail),
        db_path=legacy_db,
        original_name="photo.jpg",
        sha256_original=sha256_file(original),
    )
    destination = AppPaths.under(tmp_path / "Application Support" / "Foto Logger")

    result = migrate_legacy_data(legacy, destination)

    assert result.database_copied
    migrated = get_image_by_id(record_id, destination.database)
    assert migrated is not None
    new_original = Path(migrated["original_path"])
    new_processed = Path(migrated["processed_path"])
    new_thumbnail = Path(migrated["thumbnail_path"])
    assert new_original == destination.original_images / "nested" / "photo.jpg"
    assert new_processed == destination.processed / "photo.jpg"
    assert new_thumbnail == destination.thumbnails / "thumb.jpg"
    for migrated_path in (new_original, new_processed, new_thumbnail):
        assert migrated_path.is_file()
        assert legacy not in migrated_path.parents
    assert new_original.read_bytes() == b"legacy-original"
    assert new_processed.read_bytes() == b"legacy-processed"
    assert new_thumbnail.read_bytes() == b"legacy-thumbnail"
