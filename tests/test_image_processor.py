from pathlib import Path

from PIL import Image

import app.image_processor as image_processor
from app.image_processor import add_timestamp, decimal_to_dms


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
    add_timestamp(inp, out, latitude=40.4168, longitude=-3.7038)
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


def test_decimal_to_dms_uses_exact_required_format():
    assert decimal_to_dms(41.403389, 2.174028) == ("41° 24' 12.2\" N, 2° 10' 26.5\" E")
    assert decimal_to_dms(-41.403389, -2.174028) == ("41° 24' 12.2\" S, 2° 10' 26.5\" O")


def test_decimal_to_dms_carries_rounded_seconds_without_negative_components():
    rendered = decimal_to_dms(-12.999999, -179.999999)

    assert rendered == "13° 00' 00.0\" S, 180° 00' 00.0\" O"
    assert "-" not in rendered


def test_overlay_places_code_upper_left_and_coordinates_lower_right(tmp_path, monkeypatch):
    source = tmp_path / "input.jpg"
    destination = tmp_path / "output.jpg"
    make_test_image(source, size=(1600, 900), color=(220, 220, 220))
    calls = []
    real_draw_label = image_processor._draw_label

    def capture_label(draw, text, anchor_xy, font, **kwargs):
        calls.append((text, anchor_xy, kwargs["anchor"]))
        return real_draw_label(draw, text, anchor_xy, font, **kwargs)

    monkeypatch.setattr(image_processor, "_draw_label", capture_label)

    add_timestamp(
        source,
        destination,
        timestamp="2026-05-15 12:34:56",
        latitude=41.403389,
        longitude=2.174028,
        photo_code="FL-20260515-A1B2C3",
    )

    code_call = next(call for call in calls if call[0] == "FL-20260515-A1B2C3")
    coords_call = next(call for call in calls if call[0].startswith("41°"))
    assert code_call[1][0] < 1600 / 2 and code_call[1][1] < 900 / 2
    assert code_call[2] == "ld"
    assert coords_call[0] == "41° 24' 12.2\" N, 2° 10' 26.5\" E"
    assert coords_call[1][0] > 1600 / 2 and coords_call[1][1] > 900 / 2
    assert coords_call[2] == "rd"
    assert destination.is_file()


def test_coordinates_are_drawn_immediately_above_address(tmp_path, monkeypatch):
    source = tmp_path / "input.jpg"
    destination = tmp_path / "output.jpg"
    make_test_image(source, size=(1600, 900))
    calls = []
    real_draw_label = image_processor._draw_label

    def capture_label(draw, text, anchor_xy, font, **kwargs):
        calls.append((text, anchor_xy))
        return real_draw_label(draw, text, anchor_xy, font, **kwargs)

    monkeypatch.setattr(image_processor, "_draw_label", capture_label)
    add_timestamp(
        source,
        destination,
        latitude=6.2104,
        longitude=-75.5715,
        address="Parque de El Poblado, Medellín",
    )

    address = next(call for call in calls if call[0].startswith("Parque"))
    coordinates = next(call for call in calls if call[0].startswith("6°"))
    assert address[1][0] == coordinates[1][0]
    assert coordinates[1][1] < address[1][1]


def test_address_uses_same_label_style_and_lower_right_without_coordinates(tmp_path, monkeypatch):
    source = tmp_path / "input.jpg"
    destination = tmp_path / "output.jpg"
    make_test_image(source, size=(1600, 900))
    calls = []
    real_draw_label = image_processor._draw_label

    def capture_label(draw, text, anchor_xy, font, **kwargs):
        calls.append((text, anchor_xy, font, kwargs))
        return real_draw_label(draw, text, anchor_xy, font, **kwargs)

    monkeypatch.setattr(image_processor, "_draw_label", capture_label)
    add_timestamp(
        source,
        destination,
        timestamp="2026-08-22 12:00:00",
        address="Medellín, Antioquia, Colombia",
    )

    timestamp = next(call for call in calls if call[0].startswith("2026"))
    address = next(call for call in calls if call[0].startswith("Medellín"))
    assert address[1][0] > 800 and address[1][1] > 450
    assert address[2] == timestamp[2]
    assert address[3]["pad_x"] == timestamp[3]["pad_x"]
    assert address[3]["pad_y"] == timestamp[3]["pad_y"]
