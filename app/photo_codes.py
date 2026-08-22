from __future__ import annotations

import re
import secrets
from datetime import datetime

PHOTO_CODE_PATTERN = re.compile(r"^FL-(?:\d{8}-[A-F0-9]{6}|LEGACY-\d{6,})$")


def generate_photo_code(captured_at: str | None = None) -> str:
    """Return a short, human-readable code suitable for overlays and API lookup."""
    try:
        captured_date = datetime.strptime((captured_at or "")[:10], "%Y-%m-%d")
    except ValueError:
        captured_date = datetime.now()
    date = captured_date.strftime("%Y%m%d")
    return f"FL-{date}-{secrets.token_hex(3).upper()}"


def legacy_photo_code(record_id: int) -> str:
    return f"FL-LEGACY-{record_id:06d}"


def is_photo_code(value: str) -> bool:
    return bool(PHOTO_CODE_PATTERN.fullmatch(value.strip().upper()))
