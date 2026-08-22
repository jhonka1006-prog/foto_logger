"""One-time, idempotent migration to the primary backup storage layout."""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
from pathlib import Path

from app.migration import sha256_file
from app.paths import AppPaths

_SNAPSHOT = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(?:-\d+)?$")
_VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".webm"}


def migrate_primary_storage(paths: AppPaths) -> int:
    """Move legacy originals/snapshots and rewrite DB paths; safe to call at every start."""
    paths.ensure()
    moved = 0
    legacy_originals = paths.root / "originals"
    mapping: dict[str, str] = {}
    if legacy_originals.is_dir() and legacy_originals.resolve() != paths.originals.resolve():
        for source in sorted(legacy_originals.rglob("*")):
            if not source.is_file() or source.is_symlink():
                continue
            destination_dir = (
                paths.original_videos
                if source.suffix.lower() in _VIDEO_SUFFIXES
                else paths.original_images
            )
            destination = _available_target(destination_dir / source.name, source)
            _verified_move(source, destination)
            mapping[str(source.resolve())] = str(destination)
            moved += 1
        _remove_empty_tree(legacy_originals)

    # Normalize originals copied by the legacy-data wizard or older web UI.
    # Files already inside the two canonical media folders are left untouched.
    for source in sorted(paths.originals.rglob("*")):
        if not source.is_file() or source.is_symlink():
            continue
        if paths.original_images in source.parents or paths.original_videos in source.parents:
            continue
        source_key = str(source.resolve())
        destination_dir = (
            paths.original_videos
            if source.suffix.lower() in _VIDEO_SUFFIXES
            else paths.original_images
        )
        destination = _available_target(destination_dir / source.name, source)
        _verified_move(source, destination)
        mapping[source_key] = str(destination)
        moved += 1
    for directory in sorted(
        (
            item
            for item in paths.originals.rglob("*")
            if item.is_dir() and item not in {paths.original_images, paths.original_videos}
        ),
        reverse=True,
    ):
        try:
            directory.rmdir()
        except OSError:
            pass

    for source in list(paths.backup_root.iterdir()):
        if source.is_dir() and _SNAPSHOT.fullmatch(source.name):
            destination = paths.backups / source.name
            if not destination.exists():
                os.replace(source, destination)
                moved += 1

    if mapping and paths.database.is_file():
        with sqlite3.connect(paths.database) as connection:
            for old_path, new_path in mapping.items():
                connection.execute(
                    "UPDATE images SET original_path = ? WHERE original_path = ?",
                    (new_path, old_path),
                )
            connection.commit()
    return moved


def _available_target(target: Path, source: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() or sha256_file(target) == sha256_file(source):
        return target
    counter = 2
    while True:
        candidate = target.with_name(f"{target.stem}-{counter}{target.suffix}")
        if not candidate.exists() or sha256_file(candidate) == sha256_file(source):
            return candidate
        counter += 1


def _verified_move(source: Path, destination: Path) -> None:
    source_hash = sha256_file(source)
    if not destination.exists():
        temporary = destination.with_name(f".{destination.name}.migrating")
        shutil.copy2(source, temporary)
        if sha256_file(temporary) != source_hash:
            temporary.unlink(missing_ok=True)
            raise OSError(f"No se pudo verificar la migración de {source.name}")
        os.replace(temporary, destination)
    if sha256_file(destination) != source_hash:
        raise OSError(f"El destino migrado no coincide con {source.name}")
    source.unlink()


def _remove_empty_tree(root: Path) -> None:
    for directory in sorted((p for p in root.rglob("*") if p.is_dir()), reverse=True):
        try:
            directory.rmdir()
        except OSError:
            pass
    try:
        root.rmdir()
    except OSError:
        pass
