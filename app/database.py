import sqlite3
from pathlib import Path

_DEFAULT_DB = Path(__file__).parent.parent / "data" / "database.db"


def get_connection(db_path=None):
    path = db_path or str(_DEFAULT_DB)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path=None):
    conn = get_connection(db_path)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS images (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                filename       TEXT NOT NULL,
                original_path  TEXT NOT NULL,
                processed_path TEXT NOT NULL,
                created_at     TEXT NOT NULL,
                processed_at   TEXT NOT NULL
            )
        """)
        conn.commit()
        # Migraciones soft: cada ALTER TABLE falla silenciosamente si la
        # columna ya existe. Mantiene compatibilidad con DBs antiguas.
        for col_def in (
            "latitude REAL",
            "longitude REAL",
            "media_type TEXT NOT NULL DEFAULT 'image'",
            "thumbnail_path TEXT",
        ):
            try:
                conn.execute(f"ALTER TABLE images ADD COLUMN {col_def}")
                conn.commit()
            except Exception:
                pass  # column already exists
    finally:
        conn.close()


def insert_image(filename, original_path, processed_path,
                 created_at, processed_at,
                 latitude=None, longitude=None,
                 media_type="image", thumbnail_path=None,
                 db_path=None):
    """Inserta un registro. `media_type` ∈ {'image','video'}.

    `thumbnail_path` se usa para videos (poster JPG). Para imágenes queda NULL.
    """
    conn = get_connection(db_path)
    try:
        conn.execute(
            """INSERT INTO images
               (filename, original_path, processed_path, created_at, processed_at,
                latitude, longitude, media_type, thumbnail_path)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (filename, original_path, processed_path, created_at, processed_at,
             latitude, longitude, media_type, thumbnail_path)
        )
        conn.commit()
    finally:
        conn.close()


def get_all_images(db_path=None):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM images ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_images_by_month(year_month, db_path=None):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM images WHERE created_at LIKE ? ORDER BY created_at DESC",
            (f"{year_month}%",)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def delete_image(filename, db_path=None):
    conn = get_connection(db_path)
    try:
        conn.execute("DELETE FROM images WHERE filename = ?", (filename,))
        conn.commit()
    finally:
        conn.close()


def get_image_by_filename(filename, db_path=None):
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM images WHERE filename = ?", (filename,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()
