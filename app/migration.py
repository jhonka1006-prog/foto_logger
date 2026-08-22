"""Safe, copy-only migration from the legacy repository-local data layout."""

from __future__ import annotations

import hashlib
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app.errors import MigrationError
from app.paths import AppPaths


@dataclass(frozen=True)
class MigrationResult:
    source: Path
    copied_files: int
    database_copied: bool


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def detect_legacy_data(candidates: list[Path]) -> Path | None:
    for candidate in candidates:
        if not candidate.is_dir():
            continue
        if any(
            (candidate / name).exists()
            for name in ("database.db", "images_original", "images_processed")
        ):
            return candidate.resolve()
    return None


def migrate_legacy_data(source: str | Path, paths: AppPaths) -> MigrationResult:
    source_path = Path(source).expanduser().resolve()
    if not source_path.is_dir():
        raise MigrationError(f"No existe la instalación antigua: {source_path}")
    paths.ensure()

    mappings = {
        "images_original": paths.originals,
        "images_processed": paths.processed,
        "exports": paths.exports,
        "backups": paths.backups,
    }
    copied = 0
    migrated_files: dict[Path, Path] = {}
    staging = Path(tempfile.mkdtemp(prefix="foto-logger-migration-", dir=paths.root))
    try:
        for legacy_name, destination in mappings.items():
            legacy_dir = source_path / legacy_name
            if not legacy_dir.is_dir():
                continue
            stage_dir = staging / legacy_name
            shutil.copytree(legacy_dir, stage_dir)
            for item in stage_dir.rglob("*"):
                if not item.is_file() or item.is_symlink():
                    continue
                relative = item.relative_to(stage_dir)
                original = legacy_dir / relative
                if sha256_file(item) != sha256_file(original):
                    raise MigrationError(f"Fallo de validación al copiar {original}")
                target_root = destination
                if legacy_name == "images_original":
                    target_root = (
                        paths.original_videos
                        if item.suffix.lower() in {".mp4", ".mov", ".m4v", ".webm"}
                        else paths.original_images
                    )
                target = target_root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    if sha256_file(target) == sha256_file(item):
                        migrated_files[original.resolve()] = target
                        continue
                    base = target.with_name(f"{target.stem}-migrated{target.suffix}")
                    target = base
                    counter = 2
                    while target.exists() and sha256_file(target) != sha256_file(item):
                        target = base.with_name(f"{base.stem}-{counter}{base.suffix}")
                        counter += 1
                    if target.exists():
                        migrated_files[original.resolve()] = target
                        continue
                shutil.copy2(item, target)
                migrated_files[original.resolve()] = target
                copied += 1

        database_copied = False
        legacy_db = source_path / "database.db"
        if legacy_db.is_file() and not paths.database.exists():
            stage_db = staging / "database.db"
            shutil.copy2(legacy_db, stage_db)
            try:
                with sqlite3.connect(stage_db) as connection:
                    result = connection.execute("PRAGMA integrity_check").fetchone()
                if not result or result[0] != "ok":
                    raise MigrationError("La base antigua no supera integrity_check")
            except sqlite3.Error as exc:
                raise MigrationError(f"Base antigua inválida: {exc}") from exc
            shutil.copy2(stage_db, paths.database)
            _rewrite_database_paths(paths.database, source_path, paths, migrated_files)
            database_copied = True
        return MigrationResult(source_path, copied, database_copied)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _rewrite_database_paths(
    database: Path,
    source: Path,
    paths: AppPaths,
    migrated_files: dict[Path, Path],
) -> None:
    """Point copied rows at their new files, never back at the legacy tree."""
    with sqlite3.connect(database) as connection:
        has_images = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='images'"
        ).fetchone()
        if not has_images:
            return
        columns = {row[1] for row in connection.execute("PRAGMA table_info(images)").fetchall()}
        if not {"id", "original_path", "processed_path"}.issubset(columns):
            raise MigrationError("La tabla images de la base antigua no es compatible")
        selected = ["id", "original_path", "processed_path"]
        if "thumbnail_path" in columns:
            selected.append("thumbnail_path")
        rows = connection.execute(f"SELECT {', '.join(selected)} FROM images").fetchall()
        for row in rows:
            record_id, old_original, old_processed, *rest = row
            new_original = _remap_path(
                old_original,
                source / "images_original",
                paths.originals,
                migrated_files,
            )
            new_processed = _remap_path(
                old_processed,
                source / "images_processed",
                paths.processed,
                migrated_files,
            )
            if rest:
                new_thumbnail = None
                old_thumbnail = rest[0]
                if old_thumbnail:
                    copied_thumbnail = Path(
                        _remap_path(
                            old_thumbnail,
                            source / "images_processed",
                            paths.processed,
                            migrated_files,
                        )
                    )
                    if copied_thumbnail.is_file():
                        target = paths.thumbnails / copied_thumbnail.name
                        if not target.exists():
                            shutil.copy2(copied_thumbnail, target)
                        new_thumbnail = str(target)
                connection.execute(
                    "UPDATE images SET original_path=?, processed_path=?, thumbnail_path=? WHERE id=?",
                    (new_original, new_processed, new_thumbnail, record_id),
                )
            else:
                connection.execute(
                    "UPDATE images SET original_path=?, processed_path=? WHERE id=?",
                    (new_original, new_processed, record_id),
                )
        connection.commit()


def _remap_path(
    value: str,
    legacy_root: Path,
    destination: Path,
    migrated_files: dict[Path, Path],
) -> str:
    path = Path(value).expanduser()
    if path.resolve() in migrated_files:
        return str(migrated_files[path.resolve()])
    try:
        relative = path.resolve().relative_to(legacy_root.resolve())
    except ValueError:
        relative = Path(path.name)
    return str(destination / relative)
