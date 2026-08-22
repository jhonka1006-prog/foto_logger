import logging
import re
import shutil
from pathlib import Path

logger = logging.getLogger(__name__)

_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def export_month(year_month, images, export_base):
    if not _MONTH_RE.match(year_month):
        raise ValueError(f"Formato inválido: '{year_month}'. Use YYYY-MM.")

    dest_dir = Path(export_base) / year_month
    dest_dir.mkdir(parents=True, exist_ok=True)

    count = 0
    for img in images:
        src = Path(img["processed_path"])
        if src.exists():
            shutil.copy2(str(src), str(dest_dir / src.name))
            count += 1
        else:
            logger.warning("Archivo no encontrado: %s", src)

    return count, str(dest_dir)
