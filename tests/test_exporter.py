from pathlib import Path

import pytest

from app.exporter import export_month


def make_fake_image(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(b"fake image data")


def test_export_copia_archivos(tmp_path):
    proc = tmp_path / "processed"
    exports = tmp_path / "exports"
    proc.mkdir()

    img_path = proc / "foto.jpg"
    make_fake_image(str(img_path))

    images = [{"filename": "foto.jpg", "processed_path": str(img_path)}]
    count, dest = export_month("2026-05", images, str(exports))

    assert count == 1
    assert (Path(dest) / "foto.jpg").exists()


def test_export_crea_directorio_mes(tmp_path):
    exports = tmp_path / "exports"
    proc = tmp_path / "processed"
    proc.mkdir()

    img_path = proc / "x.jpg"
    make_fake_image(str(img_path))

    images = [{"filename": "x.jpg", "processed_path": str(img_path)}]
    count, dest = export_month("2026-06", images, str(exports))

    assert Path(dest).name == "2026-06"
    assert Path(dest).exists()


def test_export_ignora_archivos_faltantes(tmp_path):
    exports = tmp_path / "exports"
    images = [{"filename": "ghost.jpg", "processed_path": "/no/existe/ghost.jpg"}]
    count, dest = export_month("2026-05", images, str(exports))
    assert count == 0


def test_export_formato_invalido_lanza_error(tmp_path):
    with pytest.raises(ValueError):
        export_month("mayo-2026", [], str(tmp_path))
