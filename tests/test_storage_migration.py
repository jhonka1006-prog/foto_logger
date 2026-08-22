import sqlite3

from app.database import get_image_by_id, init_db, insert_image
from app.paths import AppPaths
from app.storage_migration import migrate_primary_storage


def test_primary_storage_migrates_originals_and_snapshots(tmp_path):
    paths = AppPaths.under(tmp_path / "data")
    paths.ensure()
    legacy = paths.root / "originals"
    legacy.mkdir()
    photo = legacy / "photo.jpg"
    video = legacy / "clip.mov"
    photo.write_bytes(b"photo")
    video.write_bytes(b"video")
    snapshot = paths.backup_root / "2026-08-22_10-20-30"
    snapshot.mkdir()
    (snapshot / "database.db").write_bytes(b"snapshot")
    init_db(paths.database)
    photo_id = insert_image(
        "photo.jpg",
        str(photo),
        str(paths.processed / "photo.jpg"),
        "2026-08-22 10:00:00",
        "2026-08-22 10:01:00",
        db_path=paths.database,
    )

    moved = migrate_primary_storage(paths)

    assert moved == 3
    record = get_image_by_id(photo_id, paths.database)
    assert record is not None
    assert record["original_path"] == str(paths.original_images / "photo.jpg")
    assert (paths.original_images / "photo.jpg").read_bytes() == b"photo"
    assert (paths.original_videos / "clip.mov").read_bytes() == b"video"
    assert (paths.backups / snapshot.name / "database.db").read_bytes() == b"snapshot"
    assert not legacy.exists()

    with sqlite3.connect(paths.database) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
