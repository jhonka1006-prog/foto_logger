"""
Backup automático de la base de datos y de las imágenes procesadas.

Política
--------
- Se dispara desde:
    1. `create_app()` al arrancar (cold start, una vez).
    2. `routes.upload_confirm` tras un upload exitoso.
    3. `routes.delete` tras borrar.
- Corre en un hilo daemon para no bloquear la respuesta HTTP.
- Un lock garantiza que solo se ejecute un backup a la vez (los siguientes
  se descartan silenciosamente — el siguiente upload los disparará igual).
- Política de rotación: mantenemos los últimos `keep` backups; los más viejos
  se borran al crear uno nuevo.

Estructura en disco
-------------------
    <BACKUP_DIR>/
        2026-05-15_18-30-22/
            database.db
            images_processed/   ← copia completa
        2026-05-15_19-04-08/
            ...

Decisiones
----------
- `shutil.copytree` con `dirs_exist_ok=False`: el backup va a una carpeta nueva.
- Backup completo (no incremental): a 100 fotos JPG quality 92 esto pesa pocos
  MB y la operación es de segundos. Es portable y robusto. Si el volumen crece,
  se puede pasar a hardlinks (`copy_function=os.link`) sin cambiar el API.
- Errores no se propagan: el backup es best-effort. Cualquier excepción se
  loggea pero no rompe el flujo de la app.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import uuid
from datetime import datetime
from filecmp import cmp
from pathlib import Path

logger = logging.getLogger(__name__)

_BACKUP_LOCK = threading.Lock()
_TS_FORMAT = "%Y-%m-%d_%H-%M-%S"


def backup_data(
    db_path: str | Path,
    processed_dir: str | Path,
    backup_dir: str | Path,
    keep: int = 7,
    *,
    originals_dir: str | Path | None = None,
    thumbnails_dir: str | Path | None = None,
) -> Path | None:
    """Ejecuta un backup sincrónico. Devuelve la ruta del snapshot o None si saltó.

    Si ya hay un backup corriendo en otro hilo, retorna inmediatamente con None.
    """
    if not _BACKUP_LOCK.acquire(blocking=False):
        logger.debug("Backup en curso, omitiendo este disparo.")
        return None
    try:
        return _do_backup(
            Path(db_path),
            Path(processed_dir),
            Path(backup_dir),
            keep,
            Path(originals_dir) if originals_dir else None,
            Path(thumbnails_dir) if thumbnails_dir else None,
        )
    except Exception as exc:
        logger.error("Backup falló: %s", exc, exc_info=True)
        return None
    finally:
        _BACKUP_LOCK.release()


def backup_data_async(
    db_path: str | Path,
    processed_dir: str | Path,
    backup_dir: str | Path,
    keep: int = 7,
    *,
    originals_dir: str | Path | None = None,
    thumbnails_dir: str | Path | None = None,
) -> threading.Thread:
    """Versión async: lanza un hilo daemon. Devuelve el Thread por si se quiere join() en tests."""
    t = threading.Thread(
        target=backup_data,
        args=(db_path, processed_dir, backup_dir, keep),
        kwargs={"originals_dir": originals_dir, "thumbnails_dir": thumbnails_dir},
        name="foto_logger-backup",
        daemon=True,
    )
    t.start()
    return t


def _do_backup(
    db_path: Path,
    processed_dir: Path,
    backup_dir: Path,
    keep: int,
    originals_dir: Path | None = None,
    thumbnails_dir: Path | None = None,
) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime(_TS_FORMAT)
    snapshot = backup_dir / timestamp
    suffix = 1
    while snapshot.exists():
        snapshot = backup_dir / f"{timestamp}-{suffix}"
        suffix += 1
    snapshot.mkdir(parents=True, exist_ok=False)

    if db_path.exists():
        # sqlite backup API produces a transactionally consistent snapshot,
        # including databases that currently use WAL mode.
        try:
            with (
                sqlite3.connect(db_path) as source_connection,
                sqlite3.connect(snapshot / "database.db") as destination_connection,
            ):
                source_connection.backup(destination_connection)
        except sqlite3.DatabaseError:
            # Keep compatibility with old/corrupt snapshots; restore validates
            # integrity before such a file can ever replace the live database.
            (snapshot / "database.db").unlink(missing_ok=True)
            shutil.copy2(db_path, snapshot / "database.db")
    else:
        logger.warning("Backup: no existe la DB en %s", db_path)

    if processed_dir.exists():
        shutil.copytree(
            processed_dir,
            snapshot / "images_processed",
            dirs_exist_ok=False,
        )

    for source_directory, name in (
        (originals_dir, "originals"),
        (thumbnails_dir, "thumbnails"),
    ):
        if source_directory and source_directory.exists():
            shutil.copytree(source_directory, snapshot / name, dirs_exist_ok=False)

    _rotate(backup_dir, keep)
    logger.info("Backup creado: %s", snapshot)
    return snapshot


def _rotate(backup_dir: Path, keep: int) -> None:
    """Mantiene los `keep` snapshots más recientes; borra el resto."""
    if keep < 1:
        return
    snapshots = sorted(
        (p for p in backup_dir.iterdir() if p.is_dir() and _is_snapshot_name(p.name)),
        key=lambda p: p.name,
        reverse=True,
    )
    for stale in snapshots[keep:]:
        try:
            shutil.rmtree(stale)
            logger.info("Backup rotado, borrado: %s", stale)
        except OSError as exc:
            logger.warning("No se pudo borrar backup viejo %s: %s", stale, exc)


def _is_snapshot_name(name: str) -> bool:
    """Acepta timestamp y el sufijo de colisión opcional ``-N``."""
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})(?:-\d+)?", name)
    if match is None:
        return False
    try:
        datetime.strptime(match.group(1), _TS_FORMAT)
    except ValueError:
        return False
    return True


def list_backups(backup_dir: str | Path) -> list[Path]:
    base = Path(backup_dir)
    if not base.exists():
        return []
    return sorted(
        (item for item in base.iterdir() if item.is_dir() and (item / "database.db").exists()),
        key=lambda item: item.name,
        reverse=True,
    )


def restore_backup(
    snapshot: str | Path,
    db_path: str | Path,
    processed_dir: str | Path,
    backup_dir: str | Path,
    *,
    originals_dir: str | Path | None = None,
    thumbnails_dir: str | Path | None = None,
    keep: int = 7,
) -> Path:
    """Restore after first snapshotting current state; callers confirm in the UI."""
    snap = Path(snapshot).resolve()
    base = Path(backup_dir).resolve()
    try:
        snap.relative_to(base)
    except ValueError as exc:
        raise ValueError("El backup seleccionado está fuera del directorio autorizado") from exc
    source_db = snap / "database.db"
    if not source_db.is_file():
        raise ValueError("El backup no contiene database.db")
    with sqlite3.connect(source_db) as connection:
        result = connection.execute("PRAGMA integrity_check").fetchone()
    if not result or result[0] != "ok":
        raise ValueError("El backup no supera SQLite integrity_check")

    target_db = Path(db_path)
    target_db.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".foto-logger-restore-", dir=target_db.parent))
    temporary_db: Path | None = None
    try:
        # Stage the selected snapshot before rotating backups. This also keeps
        # restore safe when the selected snapshot is the one rotation removes.
        shutil.copy2(source_db, staging / "database.db")
        for name in ("images_processed", "originals", "thumbnails"):
            source = snap / name
            if source.is_dir():
                shutil.copytree(source, staging / name)

        safety = backup_data(
            target_db,
            processed_dir,
            backup_dir,
            keep,
            originals_dir=originals_dir,
            thumbnails_dir=thumbnails_dir,
        )
        if safety is None:
            raise RuntimeError("No se pudo crear el backup de seguridad previo")

        restored_db = staging / "database.db"
        temporary_db = target_db.with_name(f".{target_db.name}.restoring-{uuid.uuid4().hex}")
        shutil.copy2(restored_db, temporary_db)
        with temporary_db.open("rb+") as handle:
            handle.flush()
            os.fsync(handle.fileno())
        target_db.with_name(f"{target_db.name}-wal").unlink(missing_ok=True)
        target_db.with_name(f"{target_db.name}-shm").unlink(missing_ok=True)
        os.replace(temporary_db, target_db)

        for name, destination in (
            ("images_processed", Path(processed_dir)),
            ("originals", Path(originals_dir) if originals_dir else None),
            ("thumbnails", Path(thumbnails_dir) if thumbnails_dir else None),
        ):
            source = staging / name
            if source.is_dir() and destination is not None:
                _replace_directory(source, destination)
        # Old snapshots stored originals flat and their database rows pointed
        # at the pre-1.5 root/originals directory. Normalize both immediately
        # so a restore is usable without restarting the application.
        if originals_dir is not None:
            _normalize_original_layout(target_db, Path(originals_dir))
        from app.database import init_db

        init_db(target_db)
        return safety
    finally:
        if temporary_db is not None:
            temporary_db.unlink(missing_ok=True)
        shutil.rmtree(staging, ignore_errors=True)


def _replace_directory(source: Path, destination: Path) -> None:
    """Install a staged directory, rolling back if the final rename fails."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    prepared = destination.with_name(f".{destination.name}.restoring-{token}")
    previous = destination.with_name(f".{destination.name}.previous-{token}")
    shutil.copytree(source, prepared)
    moved_previous = False
    try:
        if destination.exists():
            os.replace(destination, previous)
            moved_previous = True
        os.replace(prepared, destination)
    except Exception:
        if moved_previous and not destination.exists():
            os.replace(previous, destination)
        raise
    finally:
        if prepared.exists():
            shutil.rmtree(prepared, ignore_errors=True)
        if previous.exists() and destination.exists():
            shutil.rmtree(previous, ignore_errors=True)


def _normalize_original_layout(database: Path, originals: Path) -> None:
    image_dir = originals / "imagenes"
    video_dir = originals / "videos"
    image_dir.mkdir(parents=True, exist_ok=True)
    video_dir.mkdir(parents=True, exist_ok=True)
    video_suffixes = {".mp4", ".mov", ".m4v", ".webm"}
    moved: dict[str, str] = {}
    for source in list(originals.iterdir()):
        if not source.is_file() or source.is_symlink():
            continue
        destination = (
            video_dir if source.suffix.lower() in video_suffixes else image_dir
        ) / source.name
        if destination.exists():
            if not cmp(destination, source, shallow=False):
                raise ValueError(f"El backup contiene originales duplicados: {source.name}")
            source.unlink()
        else:
            os.replace(source, destination)
        moved[source.name] = str(destination)
    if not moved:
        return
    with sqlite3.connect(database) as connection:
        rows = connection.execute("SELECT id, original_path FROM images").fetchall()
        for record_id, old_path in rows:
            replacement = moved.get(Path(str(old_path)).name)
            if replacement:
                connection.execute(
                    "UPDATE images SET original_path = ? WHERE id = ?",
                    (replacement, record_id),
                )
        connection.commit()
