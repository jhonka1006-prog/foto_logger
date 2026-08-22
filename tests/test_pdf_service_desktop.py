from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader

from app.pdf_service import PDF_LAYOUTS, default_pdf_name, generate_pdf, generate_pdf_copies


def test_all_documented_pdf_densities_have_consistent_grids():
    assert set(PDF_LAYOUTS) == {1, 2, 4, 6, 9, 12, 16, 20, 25, 30}
    assert all(columns * rows == density for density, (columns, rows) in PDF_LAYOUTS.items())


@pytest.mark.parametrize("per_page,image_count,expected_pages", [(1, 3, 3), (6, 7, 2), (30, 2, 1)])
def test_pdf_page_count_matches_layout(tmp_path, per_page, image_count, expected_pages):
    image = tmp_path / "source.jpg"
    Image.new("RGB", (24, 16), "navy").save(image)
    records = [{"processed_path": str(image), "media_type": "image"}] * image_count
    destination = tmp_path / f"layout-{per_page}.pdf"

    path, pages = generate_pdf(records, destination, per_page=per_page)

    assert path == destination
    assert pages == expected_pages
    assert len(PdfReader(str(destination)).pages) == expected_pages


def test_pdf_skips_videos_and_missing_images(tmp_path):
    valid = tmp_path / "valid.jpg"
    Image.new("RGB", (20, 20), "white").save(valid)
    records = [
        {"processed_path": str(valid), "media_type": "video"},
        {"processed_path": str(tmp_path / "missing.jpg"), "media_type": "image"},
    ]

    with pytest.raises(ValueError, match="No hay imágenes válidas"):
        generate_pdf(records, tmp_path / "empty.pdf", per_page=4)


def test_pdf_names_and_invalid_density_are_validated(tmp_path):
    assert default_pdf_name("2026-08", 6) == "foto_logger_2026-08_6pp.pdf"
    with pytest.raises(ValueError, match="YYYY-MM"):
        default_pdf_name("August 2026", 6)
    with pytest.raises(ValueError, match="Densidad inválida"):
        generate_pdf([], tmp_path / "invalid.pdf", per_page=3)


def test_pdf_is_archived_and_copied_to_desktop(tmp_path):
    image = tmp_path / "photo.jpg"
    Image.new("RGB", (100, 80), "white").save(image)
    primary, exported, pages = generate_pdf_copies(
        [{"processed_path": str(image), "media_type": "image"}],
        tmp_path / "backups" / "pdfs",
        tmp_path / "Desktop",
        filename="report.pdf",
        per_page=1,
    )

    assert pages == 1
    assert primary.read_bytes().startswith(b"%PDF")
    assert exported.read_bytes() == primary.read_bytes()
