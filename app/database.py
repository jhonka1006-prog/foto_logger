"""SQLite repository with explicit, non-destructive schema migrations."""

from __future__ import annotations

import json
import math
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from app.photo_codes import generate_photo_code, is_photo_code, legacy_photo_code

_DEFAULT_DB = Path(__file__).parent.parent / "data" / "database.db"
SCHEMA_VERSION = 5


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path or _DEFAULT_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA busy_timeout=5000")
    return connection


@contextmanager
def transaction(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    connection = get_connection(db_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _columns(connection: sqlite3.Connection) -> set[str]:
    return {row[1] for row in connection.execute("PRAGMA table_info(images)")}


def _backup_before_migration(path: Path, version: int) -> Path | None:
    if not path.exists() or path.stat().st_size == 0:
        return None
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = path.with_name(f"{path.name}.v{version}-{timestamp}.bak")
    shutil.copy2(path, backup)
    return backup


def init_db(db_path: str | Path | None = None) -> None:
    path = Path(db_path or _DEFAULT_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    existed = path.exists() and path.stat().st_size > 0
    connection = get_connection(path)
    try:
        current = int(connection.execute("PRAGMA user_version").fetchone()[0])
        table_exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='images'"
        ).fetchone()
        if existed and table_exists and current < SCHEMA_VERSION:
            connection.close()
            _backup_before_migration(path, current)
            connection = get_connection(path)

        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                original_path TEXT NOT NULL,
                processed_path TEXT NOT NULL,
                created_at TEXT NOT NULL,
                processed_at TEXT NOT NULL,
                latitude REAL,
                longitude REAL,
                address TEXT,
                media_type TEXT NOT NULL DEFAULT 'image',
                thumbnail_path TEXT,
                original_name TEXT,
                sha256_original TEXT,
                altitude REAL,
                camera TEXT,
                lens TEXT,
                metadata_json TEXT,
                imported_at TEXT,
                favorite INTEGER NOT NULL DEFAULT 0,
                photo_code TEXT
            )
            """
        )
        additions = {
            "latitude": "REAL",
            "longitude": "REAL",
            "address": "TEXT",
            "media_type": "TEXT NOT NULL DEFAULT 'image'",
            "thumbnail_path": "TEXT",
            "original_name": "TEXT",
            "sha256_original": "TEXT",
            "altitude": "REAL",
            "camera": "TEXT",
            "lens": "TEXT",
            "metadata_json": "TEXT",
            "imported_at": "TEXT",
            "favorite": "INTEGER NOT NULL DEFAULT 0",
            "photo_code": "TEXT",
        }
        present = _columns(connection)
        for name, definition in additions.items():
            if name not in present:
                connection.execute(f"ALTER TABLE images ADD COLUMN {name} {definition}")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_images_filename ON images(filename)")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_images_created_at ON images(created_at DESC)"
        )
        connection.execute("CREATE INDEX IF NOT EXISTS idx_images_media_type ON images(media_type)")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_images_sha256 ON images(sha256_original)"
        )
        rows_without_code = connection.execute(
            "SELECT id FROM images WHERE photo_code IS NULL OR photo_code = ''"
        ).fetchall()
        for row in rows_without_code:
            connection.execute(
                "UPDATE images SET photo_code = ? WHERE id = ?",
                (legacy_photo_code(int(row[0])), int(row[0])),
            )
        connection.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_images_photo_code "
            "ON images(photo_code COLLATE NOCASE)"
        )
        connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        connection.commit()
        connection.execute("PRAGMA journal_mode=WAL").fetchone()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def insert_image(
    filename: str,
    original_path: str,
    processed_path: str,
    created_at: str,
    processed_at: str,
    latitude: float | None = None,
    longitude: float | None = None,
    address: str | None = None,
    media_type: str = "image",
    thumbnail_path: str | None = None,
    db_path: str | Path | None = None,
    *,
    original_name: str | None = None,
    sha256_original: str | None = None,
    altitude: float | None = None,
    camera: str | None = None,
    lens: str | None = None,
    metadata_json: str | None = None,
    imported_at: str | None = None,
    photo_code: str | None = None,
) -> int:
    resolved_photo_code = (photo_code or generate_photo_code(created_at)).strip().upper()
    if not is_photo_code(resolved_photo_code):
        raise ValueError("Código de foto inválido")
    with transaction(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO images
               (filename, original_path, processed_path, created_at, processed_at,
                latitude, longitude, address, media_type, thumbnail_path, original_name,
                sha256_original, altitude, camera, lens, metadata_json, imported_at,
                photo_code)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                filename,
                original_path,
                processed_path,
                created_at,
                processed_at,
                latitude,
                longitude,
                address.strip() if address else None,
                media_type,
                thumbnail_path,
                original_name,
                sha256_original,
                altitude,
                camera,
                lens,
                metadata_json,
                imported_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                resolved_photo_code,
            ),
        )
        if cursor.lastrowid is None:
            raise sqlite3.DatabaseError("SQLite no devolvió el ID del registro")
        return int(cursor.lastrowid)


def _rows(query: str, params: tuple[Any, ...], db_path: str | Path | None) -> list[dict[str, Any]]:
    connection = get_connection(db_path)
    try:
        return [dict(row) for row in connection.execute(query, params).fetchall()]
    finally:
        connection.close()


def get_all_images(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    return _rows("SELECT * FROM images ORDER BY created_at DESC, id DESC", (), db_path)


def library_summary(db_path: str | Path | None = None) -> dict[str, int | str | None]:
    """Return whole-library counters in one read-only aggregate query."""
    connection = get_connection(db_path)
    try:
        row = connection.execute(
            """SELECT COUNT(*) AS total,
                      SUM(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL
                               THEN 1 ELSE 0 END) AS gps,
                      MAX(created_at) AS latest
               FROM images"""
        ).fetchone()
        assert row is not None
        total = int(row["total"] or 0)
        gps = int(row["gps"] or 0)
        return {"total": total, "gps": gps, "without_gps": total - gps, "latest": row["latest"]}
    finally:
        connection.close()


def query_images(
    *,
    db_path: str | Path | None = None,
    media_type: str | None = None,
    created_prefix: str | None = None,
    search: str | None = None,
    favorites: bool = False,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if media_type:
        clauses.append("media_type = ?")
        params.append(media_type)
    if created_prefix:
        clauses.append("created_at LIKE ?")
        params.append(f"{created_prefix}%")
    if search:
        clauses.append(
            "(filename LIKE ? OR original_name LIKE ? OR camera LIKE ? OR lens LIKE ? "
            "OR photo_code LIKE ? OR address LIKE ?)"
        )
        params.extend([f"%{search}%"] * 6)
    if favorites:
        clauses.append("favorite = 1")
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    return _rows(
        f"SELECT * FROM images{where} ORDER BY created_at DESC, id DESC",
        tuple(params),
        db_path,
    )


def get_images_by_month(year_month: str, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    return query_images(db_path=db_path, created_prefix=year_month)


def delete_image(filename: str, db_path: str | Path | None = None) -> None:
    with transaction(db_path) as connection:
        connection.execute("DELETE FROM images WHERE filename = ?", (filename,))


def delete_image_by_id(record_id: int, db_path: str | Path | None = None) -> None:
    with transaction(db_path) as connection:
        connection.execute("DELETE FROM images WHERE id = ?", (record_id,))


def get_image_by_filename(
    filename: str, db_path: str | Path | None = None
) -> dict[str, Any] | None:
    rows = _rows("SELECT * FROM images WHERE filename = ?", (filename,), db_path)
    return rows[0] if rows else None


def get_image_by_id(record_id: int, db_path: str | Path | None = None) -> dict[str, Any] | None:
    rows = _rows("SELECT * FROM images WHERE id = ?", (record_id,), db_path)
    return rows[0] if rows else None


def update_image_capture(
    record_id: int,
    created_at: str,
    latitude: float | None,
    longitude: float | None,
    db_path: str | Path | None = None,
    *,
    address: str | None = None,
    city: str | None = None,
    country: str | None = None,
) -> dict[str, Any]:
    """Update editable capture metadata without modifying either media file."""
    try:
        datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
    except ValueError as error:
        raise ValueError("Fecha y hora inválidas") from error
    if (latitude is None) != (longitude is None):
        raise ValueError("La latitud y la longitud deben indicarse juntas")
    if latitude is not None and longitude is not None:
        if not math.isfinite(latitude) or not -90 <= latitude <= 90:
            raise ValueError("La latitud debe estar entre -90 y 90")
        if not math.isfinite(longitude) or not -180 <= longitude <= 180:
            raise ValueError("La longitud debe estar entre -180 y 180")

    with transaction(db_path) as connection:
        row = connection.execute(
            "SELECT metadata_json FROM images WHERE id = ?", (record_id,)
        ).fetchone()
        if row is None:
            raise LookupError("El registro ya no existe")
        try:
            parsed = json.loads(row["metadata_json"]) if row["metadata_json"] else {}
            metadata = parsed if isinstance(parsed, dict) else {}
        except (json.JSONDecodeError, TypeError):
            metadata = {}
        metadata["datetime"] = created_at
        gps = metadata.setdefault("gps", {})
        if not isinstance(gps, dict):
            gps = {}
            metadata["gps"] = gps
        gps.update({"lat": latitude, "lon": longitude})
        gps.pop("dms", None)
        normalized_address = address.strip() if address else None
        metadata["address"] = normalized_address
        if normalized_address:
            metadata["location"] = {
                "city": city.strip() if city else None,
                "country": country.strip() if country else None,
            }
        else:
            metadata.pop("location", None)
        connection.execute(
            """UPDATE images
               SET created_at = ?, latitude = ?, longitude = ?, address = ?, metadata_json = ?
               WHERE id = ?""",
            (
                created_at,
                latitude,
                longitude,
                normalized_address,
                json.dumps(metadata, ensure_ascii=False),
                record_id,
            ),
        )

    updated = get_image_by_id(record_id, db_path)
    if updated is None:  # Defensive: the transaction above owns the row.
        raise LookupError("No se pudo volver a leer el registro")
    return updated


def get_image_by_code(photo_code: str, db_path: str | Path | None = None) -> dict[str, Any] | None:
    rows = _rows(
        "SELECT * FROM images WHERE photo_code = ? COLLATE NOCASE",
        (photo_code.strip().upper(),),
        db_path,
    )
    return rows[0] if rows else None


def set_favorite(record_id: int, favorite: bool, db_path: str | Path | None = None) -> None:
    with transaction(db_path) as connection:
        connection.execute(
            "UPDATE images SET favorite = ? WHERE id = ?", (int(favorite), record_id)
        )


def integrity_check(db_path: str | Path | None = None) -> bool:
    connection = get_connection(db_path)
    try:
        row = connection.execute("PRAGMA integrity_check").fetchone()
        return bool(row and row[0] == "ok")
    finally:
        connection.close()
