"""Small JSON-backed settings store shared by desktop services."""

from __future__ import annotations

import json
import os
import secrets
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Settings:
    theme: str = "light"
    last_view: str = "Todas"
    remember_last_view: bool = True
    import_behavior: str = "confirm"
    overlay_position: str = "bottom"
    overlay_scale: float = 1.0
    jpeg_quality: int = 92
    backups_enabled: bool = True
    backup_retention: int = 7
    lan_enabled: bool = False
    api_token: str = ""
    telegram_enabled: bool = True
    thumbnail_size: int = 190

    def ensure_api_token(self) -> str:
        """Return the persisted integration secret, creating a strong one once."""
        if not self.api_token:
            self.api_token = secrets.token_urlsafe(32)
        return self.api_token

    @classmethod
    def load(cls, path: str | Path) -> Settings:
        target = Path(path)
        if not target.exists():
            return cls()
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        known = {field for field in cls.__dataclass_fields__}
        return cls(**{key: value for key, value in raw.items() if key in known})

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix="settings-", suffix=".json", dir=target.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(asdict(self), handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
        finally:
            Path(temporary).unlink(missing_ok=True)
