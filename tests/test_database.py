import pytest

from app.database import (
    delete_image,
    get_all_images,
    get_image_by_filename,
    get_images_by_month,
    init_db,
    insert_image,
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
