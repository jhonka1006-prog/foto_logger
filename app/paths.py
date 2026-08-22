"""Centralised, bundle-safe filesystem locations for Foto Logger."""

from __future__ import annotations

import os
import platform
from dataclasses import dataclass
from pathlib import Path

from app.version import APP_NAME

DATA_ENV = "FOTO_LOGGER_DATA_DIR"
LOG_ENV = "FOTO_LOGGER_LOG_DIR"


@dataclass(frozen=True)
class AppPaths:
    root: Path
    logs: Path

    @classmethod
    def default(cls) -> AppPaths:
        override = os.environ.get(DATA_ENV)
        log_override = os.environ.get(LOG_ENV)
        if override:
            root = Path(override).expanduser().resolve()
        elif platform.system() == "Darwin":
            root = Path.home() / "Library" / "Application Support" / APP_NAME
        else:
            root = Path.home() / ".local" / "share" / "foto-logger"

        if log_override:
            logs = Path(log_override).expanduser().resolve()
        elif platform.system() == "Darwin":
            logs = Path.home() / "Library" / "Logs" / APP_NAME
        else:
            logs = root / "logs"
        return cls(root=root, logs=logs)

    @classmethod
    def under(cls, root: str | Path) -> AppPaths:
        path = Path(root).expanduser().resolve()
        return cls(root=path, logs=path / "logs")

    @property
    def database_dir(self) -> Path:
        return self.root / "database"

    @property
    def database(self) -> Path:
        return self.database_dir / "foto_logger.db"

    @property
    def originals(self) -> Path:
        return self.backup_root / "originales"

    @property
    def original_images(self) -> Path:
        return self.originals / "imagenes"

    @property
    def original_videos(self) -> Path:
        return self.originals / "videos"

    @property
    def processed(self) -> Path:
        return self.root / "processed"

    @property
    def thumbnails(self) -> Path:
        return self.root / "thumbnails"

    @property
    def exports(self) -> Path:
        return self.root / "exports"

    @property
    def backup_root(self) -> Path:
        return self.root / "backups"

    @property
    def backups(self) -> Path:
        """Rotating database/media snapshots, separate from primary originals."""
        return self.backup_root / "snapshots"

    @property
    def pdfs(self) -> Path:
        return self.backup_root / "pdfs"

    @property
    def desktop(self) -> Path:
        default_macos_root = Path.home() / "Library" / "Application Support" / APP_NAME
        if self.root == default_macos_root:
            return Path.home() / "Desktop"
        # Sandboxed/test data roots never spill artifacts onto the user's real Desktop.
        return self.root / "desktop-exports"

    @property
    def config(self) -> Path:
        return self.root / "config"

    @property
    def settings(self) -> Path:
        return self.config / "settings.json"

    def ensure(self) -> AppPaths:
        for directory in (
            self.root,
            self.database_dir,
            self.originals,
            self.original_images,
            self.original_videos,
            self.processed,
            self.thumbnails,
            self.exports,
            self.backup_root,
            self.backups,
            self.pdfs,
            self.logs,
            self.config,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        return self

    def as_flask_config(self) -> dict[str, str]:
        return {
            "DB_PATH": str(self.database),
            "ORIGINAL_DIR": str(self.originals),
            "ORIGINAL_IMAGE_DIR": str(self.original_images),
            "ORIGINAL_VIDEO_DIR": str(self.original_videos),
            "PROCESSED_DIR": str(self.processed),
            "THUMBNAIL_DIR": str(self.thumbnails),
            "EXPORT_DIR": str(self.exports),
            "BACKUP_DIR": str(self.backups),
            "PDF_DIR": str(self.pdfs),
            "DESKTOP_EXPORT_DIR": str(self.desktop),
        }

    def is_outside_bundle(self, executable: str | Path) -> bool:
        """Return False if root is accidentally located inside a .app bundle."""
        executable_path = Path(executable).resolve()
        bundle_parts = list(executable_path.parts)
        for index, part in enumerate(bundle_parts):
            if part.endswith(".app"):
                bundle = Path(*bundle_parts[: index + 1])
                try:
                    self.root.resolve().relative_to(bundle)
                except ValueError:
                    return True
                return False
        return True

    def size_bytes(self) -> int:
        return sum(
            item.stat().st_size
            for item in self.root.rglob("*")
            if item.is_file() and not item.is_symlink()
        )


def legacy_data_candidates(project_root: str | Path | None = None) -> list[Path]:
    candidates: list[Path] = []
    if project_root is not None:
        candidates.append(Path(project_root).resolve() / "data")
    candidates.extend([Path.cwd() / "data", Path.home() / "foto_logger" / "data"])
    unique: list[Path] = []
    for candidate in candidates:
        resolved = candidate.expanduser().resolve()
        if resolved not in unique:
            unique.append(resolved)
    return unique
