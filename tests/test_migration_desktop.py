import sqlite3
from pathlib import Path

from app.migration import detect_legacy_data, migrate_legacy_data, sha256_file
from app.paths import AppPaths


def _legacy_database(path: Path) -> None:
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE legacy (id INTEGER PRIMARY KEY, value TEXT)")
        connection.execute("INSERT INTO legacy(value) VALUES ('preservar')")


def test_migration_is_copy_only_hash_verified_and_idempotent(tmp_path):
    legacy = tmp_path / "old checkout" / "data"
    (legacy / "images_original" / "nested").mkdir(parents=True)
    (legacy / "images_processed").mkdir()
    original = legacy / "images_original" / "nested" / "photo.jpg"
    processed = legacy / "images_processed" / "photo.jpg"
    original.write_bytes(b"original bytes must never change\x00\xff")
    processed.write_bytes(b"processed bytes")
    _legacy_database(legacy / "database.db")
    source_snapshot = {
        item.relative_to(legacy): (sha256_file(item), item.stat().st_size)
        for item in legacy.rglob("*")
        if item.is_file()
    }
    paths = AppPaths.under(tmp_path / "Application Support" / "Foto Logger")

    first = migrate_legacy_data(legacy, paths)
    second = migrate_legacy_data(legacy, paths)

    assert first.copied_files == 2
    assert first.database_copied is True
    assert second.copied_files == 0
    assert second.database_copied is False
    assert sha256_file(paths.original_images / "nested" / "photo.jpg") == sha256_file(original)
    assert sha256_file(paths.processed / "photo.jpg") == sha256_file(processed)
    assert {
        item.relative_to(legacy): (sha256_file(item), item.stat().st_size)
        for item in legacy.rglob("*")
        if item.is_file()
    } == source_snapshot
    assert not list(paths.root.glob("foto-logger-migration-*"))
    with sqlite3.connect(paths.database) as connection:
        assert connection.execute("SELECT value FROM legacy").fetchone() == ("preservar",)


def test_detect_legacy_data_skips_unrelated_and_uses_first_candidate(tmp_path):
    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    first = tmp_path / "first"
    second = tmp_path / "second"
    (first / "images_original").mkdir(parents=True)
    (second / "images_processed").mkdir(parents=True)

    assert detect_legacy_data([unrelated, first, second]) == first.resolve()
