"""PDF generation shared by Flask and the desktop export dialog."""

from __future__ import annotations

import math
import re
import shutil
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from PIL import Image

PDF_LAYOUTS = {
    1: (1, 1),
    2: (1, 2),
    4: (2, 2),
    6: (2, 3),
    9: (3, 3),
    12: (3, 4),
    16: (4, 4),
    20: (4, 5),
    25: (5, 5),
    30: (5, 6),
}
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def generate_pdf(
    records: Iterable[dict[str, Any]],
    destination: str | Path,
    *,
    per_page: int = 6,
) -> tuple[Path, int]:
    if per_page not in PDF_LAYOUTS:
        raise ValueError(f"Densidad inválida: {per_page}")
    destination_path = Path(destination)
    destination_path.parent.mkdir(parents=True, exist_ok=True)

    page_width, page_height = 1700, 2200
    margin_x, margin_y, gap_x, gap_y = 80, 80, 24, 24
    columns, rows = PDF_LAYOUTS[per_page]
    cell_width = (page_width - 2 * margin_x - (columns - 1) * gap_x) // columns
    cell_height = (page_height - 2 * margin_y - (rows - 1) * gap_y) // rows

    images: list[Image.Image] = []
    for record in records:
        if record.get("media_type", "image") != "image":
            continue
        try:
            with Image.open(record["processed_path"]) as source:
                image = source.convert("RGB")
                image.thumbnail((cell_width, cell_height), Image.Resampling.LANCZOS)
                images.append(image.copy())
        except (OSError, KeyError):
            continue
    if not images:
        raise ValueError("No hay imágenes válidas para generar el PDF")

    pages: list[Image.Image] = []
    for start in range(0, len(images), per_page):
        page = Image.new("RGB", (page_width, page_height), "white")
        for index, image in enumerate(images[start : start + per_page]):
            row, column = divmod(index, columns)
            cell_x = margin_x + column * (cell_width + gap_x)
            cell_y = margin_y + row * (cell_height + gap_y)
            page.paste(
                image,
                (
                    cell_x + (cell_width - image.width) // 2,
                    cell_y + (cell_height - image.height) // 2,
                ),
            )
        pages.append(page)
    pages[0].save(
        destination_path,
        "PDF",
        save_all=True,
        append_images=pages[1:],
        resolution=200,
    )
    return destination_path, math.ceil(len(images) / per_page)


def default_pdf_name(year_month: str, per_page: int) -> str:
    if not _MONTH_RE.fullmatch(year_month):
        raise ValueError("El mes debe tener formato YYYY-MM")
    return f"foto_logger_{year_month}_{per_page}pp.pdf"


def generate_pdf_copies(
    records: Iterable[dict[str, Any]],
    archive_dir: str | Path,
    desktop_dir: str | Path,
    *,
    filename: str,
    per_page: int = 6,
) -> tuple[Path, Path, int]:
    """Generate the primary PDF archive and export an automatic Desktop copy."""
    archive = Path(archive_dir)
    desktop = Path(desktop_dir)
    archive.mkdir(parents=True, exist_ok=True)
    desktop.mkdir(parents=True, exist_ok=True)
    primary, pages = generate_pdf(records, archive / filename, per_page=per_page)
    exported = desktop / filename
    if exported.exists():
        counter = 2
        while exported.exists():
            exported = desktop / f"{Path(filename).stem}-{counter}{Path(filename).suffix}"
            counter += 1
    shutil.copy2(primary, exported)
    return primary, exported, pages
