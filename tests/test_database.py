import json
import sqlite3

import pytest

from app.database import (
    SCHEMA_VERSION,
    delete_image,
    get_all_images,
    get_image_by_code,
    get_image_by_filename,
    get_images_by_month,
    init_db,
    insert_image,
    library_summary,
    update_image_capture,
)


@pytest.fixture
def db(tmp_path):
    db_path = str(tmp_path / "test.db")
    init_db(db_path=db_path)
    return db_path


def test_init_crea_tabla(db):
    import sqlite3

    conn = sqlite3.connect(db)
    tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    conn.close()
    assert ("images",) in tables


def test_insert_y_get_all(db):
    insert_image(
        "foto.jpg",
        "/orig/foto.jpg",
        "/proc/foto.jpg",
        "2026-05-05 10:00:00",
        "2026-05-05 10:00:00",
        db_path=db,
    )
    rows = get_all_images(db_path=db)
    assert len(rows) == 1
    assert rows[0]["filename"] == "foto.jpg"
    assert rows[0]["original_path"] == "/orig/foto.jpg"
    assert rows[0]["photo_code"].startswith("FL-20260505-")


def test_get_all_ordenado_desc(db):
    insert_image(
        "a.jpg",
        "/orig/a.jpg",
        "/proc/a.jpg",
        "2026-05-05 09:00:00",
        "2026-05-05 09:00:00",
        db_path=db,
    )
    insert_image(
        "b.jpg",
        "/orig/b.jpg",
        "/proc/b.jpg",
        "2026-05-05 11:00:00",
        "2026-05-05 11:00:00",
        db_path=db,
    )
    rows = get_all_images(db_path=db)
    assert rows[0]["filename"] == "b.jpg"


def test_get_by_month_filtra_correctamente(db):
    insert_image(
        "may.jpg",
        "/orig/may.jpg",
        "/proc/may.jpg",
        "2026-05-10 08:00:00",
        "2026-05-10 08:00:00",
        db_path=db,
    )
    insert_image(
        "jun.jpg",
        "/orig/jun.jpg",
        "/proc/jun.jpg",
        "2026-06-01 08:00:00",
        "2026-06-01 08:00:00",
        db_path=db,
    )
    rows = get_images_by_month("2026-05", db_path=db)
    assert len(rows) == 1
    assert rows[0]["filename"] == "may.jpg"


def test_get_by_month_vacio(db):
    rows = get_images_by_month("2099-01", db_path=db)
    assert rows == []


def test_insert_con_coordenadas(db):
    insert_image(
        "foto.jpg",
        "/orig/foto.jpg",
        "/proc/foto.jpg",
        "2026-05-06 10:00:00",
        "2026-05-06 10:00:00",
        latitude=40.4168,
        longitude=-3.7038,
        db_path=db,
    )
    rows = get_all_images(db_path=db)
    assert rows[0]["latitude"] == pytest.approx(40.4168)
    assert rows[0]["longitude"] == pytest.approx(-3.7038)


def test_insert_sin_coordenadas_guarda_null(db):
    insert_image(
        "foto.jpg",
        "/orig/foto.jpg",
        "/proc/foto.jpg",
        "2026-05-06 10:00:00",
        "2026-05-06 10:00:00",
        db_path=db,
    )
    rows = get_all_images(db_path=db)
    assert rows[0]["latitude"] is None
    assert rows[0]["longitude"] is None


def test_address_is_persisted_with_editable_metadata(db):
    record_id = insert_image(
        "address.jpg",
        "/orig/address.jpg",
        "/proc/address.jpg",
        "2026-08-22 10:00:00",
        "2026-08-22 10:01:00",
        address="Parque de El Poblado, Medellín",
        db_path=db,
    )
    updated = update_image_capture(
        record_id,
        "2026-08-22 10:00:00",
        6.2104,
        -75.5715,
        db,
        address="Parque de El Poblado, Medellín",
        city="Medellín",
        country="Colombia",
    )

    assert updated["address"] == "Parque de El Poblado, Medellín"
    metadata = json.loads(updated["metadata_json"])
    assert metadata["address"] == updated["address"]
    assert metadata["location"] == {"city": "Medellín", "country": "Colombia"}


def test_library_summary_counts_complete_gps_pairs_and_latest(db):
    insert_image(
        "gps.jpg",
        "/orig/gps.jpg",
        "/proc/gps.jpg",
        "2026-05-06 10:00:00",
        "2026-05-06 10:00:00",
        latitude=40.4168,
        longitude=-3.7038,
        db_path=db,
    )
    insert_image(
        "plain.jpg",
        "/orig/plain.jpg",
        "/proc/plain.jpg",
        "2026-05-07 10:00:00",
        "2026-05-07 10:00:00",
        db_path=db,
    )

    assert library_summary(db) == {
        "total": 2,
        "gps": 1,
        "without_gps": 1,
        "latest": "2026-05-07 10:00:00",
    }


def test_update_image_capture_changes_only_editable_metadata(db):
    record_id = insert_image(
        "editable.jpg",
        "/orig/editable.jpg",
        "/proc/editable.jpg",
        "2026-08-22 10:00:00",
        "2026-08-22 10:01:00",
        photo_code="FL-20260822-ED1A2B",
        metadata_json='{"datetime":"2026-08-22 10:00:00","gps":{}}',
        db_path=db,
    )
    before = get_all_images(db)[0]
    updated = update_image_capture(record_id, "2026-07-03 18:42:09", 6.25184, -75.56359, db)

    assert updated["created_at"] == "2026-07-03 18:42:09"
    assert updated["latitude"] == pytest.approx(6.25184)
    assert updated["longitude"] == pytest.approx(-75.56359)
    assert updated["photo_code"] == before["photo_code"]
    assert updated["original_path"] == before["original_path"]
    assert updated["processed_path"] == before["processed_path"]
    metadata = json.loads(updated["metadata_json"])
    assert metadata["datetime"] == "2026-07-03 18:42:09"
    assert metadata["gps"]["lat"] == pytest.approx(6.25184)


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [(91.0, 0.0), (0.0, 181.0), (5.0, None)],
)
def test_update_image_capture_rejects_invalid_coordinates(db, latitude, longitude):
    record_id = insert_image(
        "invalid.jpg",
        "/orig/invalid.jpg",
        "/proc/invalid.jpg",
        "2026-08-22 10:00:00",
        "2026-08-22 10:01:00",
        db_path=db,
    )
    with pytest.raises(ValueError):
        update_image_capture(record_id, "2026-08-22 10:00:00", latitude, longitude, db)


def test_delete_image(db):
    insert_image(
        "foto.jpg",
        "/orig/foto.jpg",
        "/proc/foto.jpg",
        "2026-05-06 10:00:00",
        "2026-05-06 10:00:00",
        db_path=db,
    )
    delete_image("foto.jpg", db_path=db)
    rows = get_all_images(db_path=db)
    assert rows == []


def test_get_image_by_filename_existe(db):
    insert_image(
        "foto.jpg",
        "/orig/foto.jpg",
        "/proc/foto.jpg",
        "2026-05-06 10:00:00",
        "2026-05-06 10:00:00",
        db_path=db,
    )
    img = get_image_by_filename("foto.jpg", db_path=db)
    assert img is not None
    assert img["filename"] == "foto.jpg"


def test_get_image_by_filename_no_existe(db):
    img = get_image_by_filename("inexistente.jpg", db_path=db)
    assert img is None


def test_photo_code_is_normalized_unique_and_queryable(db):
    code = "FL-20260506-A1B2C3"
    insert_image(
        "foto.jpg",
        "/orig/foto.jpg",
        "/proc/foto.jpg",
        "2026-05-06 10:00:00",
        "2026-05-06 10:00:00",
        photo_code=code.lower(),
        db_path=db,
    )

    record = get_image_by_code(code.lower(), db_path=db)
    assert record is not None
    assert record["photo_code"] == code

    with pytest.raises(sqlite3.IntegrityError):
        insert_image(
            "otra.jpg",
            "/orig/otra.jpg",
            "/proc/otra.jpg",
            "2026-05-06 11:00:00",
            "2026-05-06 11:00:00",
            photo_code=code,
            db_path=db,
        )


def test_insert_rejects_malformed_photo_code(db):
    with pytest.raises(ValueError, match="Código de foto inválido"):
        insert_image(
            "foto.jpg",
            "/orig/foto.jpg",
            "/proc/foto.jpg",
            "2026-05-06 10:00:00",
            "2026-05-06 10:00:00",
            photo_code="codigo-invalido",
            db_path=db,
        )


def test_migration_v3_backfills_stable_unique_code_and_creates_backup(tmp_path):
    database = tmp_path / "legacy.db"
    connection = sqlite3.connect(database)
    connection.execute(
        """CREATE TABLE images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            original_path TEXT NOT NULL,
            processed_path TEXT NOT NULL,
            created_at TEXT NOT NULL,
            processed_at TEXT NOT NULL
        )"""
    )
    connection.executemany(
        """INSERT INTO images
           (filename, original_path, processed_path, created_at, processed_at)
           VALUES (?, ?, ?, ?, ?)""",
        [
            ("uno.jpg", "/o/uno.jpg", "/p/uno.jpg", "2026-01-01 10:00:00", "now"),
            ("dos.jpg", "/o/dos.jpg", "/p/dos.jpg", "2026-01-02 10:00:00", "now"),
        ],
    )
    connection.execute("PRAGMA user_version=3")
    connection.commit()
    connection.close()

    init_db(database)

    migrated = sqlite3.connect(database)
    try:
        assert migrated.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        rows = migrated.execute("SELECT id, photo_code FROM images ORDER BY id").fetchall()
        assert rows == [(1, "FL-LEGACY-000001"), (2, "FL-LEGACY-000002")]
        indexes = migrated.execute("PRAGMA index_list(images)").fetchall()
        photo_index = next(row for row in indexes if row[1] == "idx_images_photo_code")
        assert photo_index[2] == 1
    finally:
        migrated.close()

    backups = list(tmp_path.glob("legacy.db.v3-*.bak"))
    assert len(backups) == 1
    backup = sqlite3.connect(backups[0])
    try:
        columns = {row[1] for row in backup.execute("PRAGMA table_info(images)")}
        assert "photo_code" not in columns
    finally:
        backup.close()
