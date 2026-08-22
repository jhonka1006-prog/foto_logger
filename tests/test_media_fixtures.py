from pathlib import Path

import pytest
from PIL import Image

from app.errors import CorruptMediaError
from app.image_processor import add_timestamp, decimal_to_dms
from app.media_service import make_candidate
from app.metadata import extract_image_metadata
from app.video_processor import extract_video_metadata

FIXTURES = Path(__file__).parent / "fixtures"


def test_fixture_with_exif_extracts_capture_and_camera():
    metadata = extract_image_metadata(FIXTURES / "with-exif.jpg")

    assert metadata["datetime"] == "2026-05-15 12:34:56"
    assert metadata["camera"] == "FotoLogger SyntheticCam"
    assert metadata["lens"] == "Fixture 35mm"
    assert metadata["gps"]["lat"] == pytest.approx(6.259444, abs=1e-6)
    assert metadata["gps"]["lon"] == pytest.approx(-75.593056, abs=1e-6)
    assert metadata["gps"]["altitude_m"] == 1483.0
    assert metadata["gps"]["dms"] == "6° 15' 34.0\" N, 75° 35' 35.0\" O"


def test_fixture_without_exif_has_no_capture_metadata():
    metadata = extract_image_metadata(FIXTURES / "without-exif.jpg")

    assert metadata["datetime"] is None
    assert metadata["camera"] is None
    assert metadata["gps"]["lat"] is None


def test_orientation_fixture_is_transposed_before_overlay(tmp_path):
    destination = tmp_path / "oriented.jpg"
    add_timestamp(FIXTURES / "orientation-6.jpg", destination)

    with Image.open(destination) as image:
        assert image.size == (24, 40)


def test_corrupt_fixture_is_rejected():
    with pytest.raises(CorruptMediaError):
        make_candidate(FIXTURES / "corrupt.jpg")


def test_short_video_fixture_is_probeable():
    metadata = extract_video_metadata(FIXTURES / "short.mp4")

    if metadata["duration_s"] is None:
        pytest.skip("ffprobe no está disponible en este entorno")
    assert metadata["size"] == [96, 64]
    assert 0.3 <= metadata["duration_s"] <= 1.0


def test_dms_uses_cardinal_directions_without_negative_components():
    rendered = decimal_to_dms(-41.403389, -2.174028)

    assert rendered == "41° 24' 12.2\" S, 2° 10' 26.5\" O"
    assert "-" not in rendered
