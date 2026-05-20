from pathlib import Path
from PIL import Image
from app.image_processor import add_timestamp


def make_test_image(path, size=(200, 150), color=(120, 180, 60)):
    img = Image.new("RGB", size, color=color)
    img.save(str(path))


def test_add_timestamp_crea_archivo(tmp_path):
    src = tmp_path / "input.jpg"
    dst = tmp_path / "output.jpg"
    make_test_image(src)
    add_timestamp(str(src), str(dst))
    assert dst.exists()


def test_add_timestamp_devuelve_timestamp_usado(tmp_path):
    src = tmp_path / "input.jpg"
    dst = tmp_path / "output.jpg"
    make_test_image(src)
    result = add_timestamp(str(src), str(dst), timestamp="2026-05-05 10:30:00")
    assert result == "2026-05-05 10:30:00"


def test_add_timestamp_imagen_valida(tmp_path):
    src = tmp_path / "input.jpg"
    dst = tmp_path / "output.jpg"
    make_test_image(src, size=(400, 300))
    add_timestamp(str(src), str(dst))
    out = Image.open(str(dst))
    assert out.size == (400, 300)


def test_add_timestamp_acepta_png(tmp_path):
    src = tmp_path / "input.png"
    dst = tmp_path / "output.png"
    img = Image.new("RGBA", (200, 150), color=(100, 100, 200, 255))
    img.save(str(src))
    add_timestamp(str(src), str(dst))
    assert dst.exists()


def test_add_timestamp_con_coordenadas(tmp_path):
    from PIL import Image as PILImage
    img = PILImage.new("RGB", (300, 200), color=(100, 150, 200))
    inp = str(tmp_path / "in.jpg")
    out = str(tmp_path / "out.jpg")
    img.save(inp)
    result = add_timestamp(inp, out, latitude=40.4168, longitude=-3.7038)
    assert (tmp_path / "out.jpg").exists()
    processed = PILImage.open(out)
    assert processed.size == (300, 200)


def test_add_timestamp_sin_coordenadas_no_falla(tmp_path):
    from PIL import Image as PILImage
    img = PILImage.new("RGB", (200, 150), color=(80, 80, 80))
    inp = str(tmp_path / "in.jpg")
    out = str(tmp_path / "out.jpg")
    img.save(inp)
    add_timestamp(inp, out)
    assert (tmp_path / "out.jpg").exists()
