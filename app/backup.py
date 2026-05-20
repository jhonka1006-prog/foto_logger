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
import shutil
import threading
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

_BACKUP_LOCK = threading.Lock()
_TS_FORMAT = "%Y-%m-%d_%H-%M-%S"


def backup_data(
    db_path: str | Path,
    processed_dir: str | Path,
    backup_dir: str | Path,
    keep: int = 7,
) -> Path | None:
    """Ejecuta un backup sincrónico. Devuelve la ruta del snapshot o None si saltó.

    Si ya hay un backup corriendo en otro hilo, retorna inmediatamente con None.
    """
    if not _BACKUP_LOCK.acquire(blocking=False):
        logger.debug("Backup en curso, omitiendo este disparo.")
        return None
    try:
        return _do_backup(Path(db_path), Path(processed_dir), Path(backup_dir), keep)
    except Exception as exc:  # noqa: BLE001
        logger.error("Backup falló: %s", exc, exc_info=True)
        return None
    finally:
        _BACKUP_LOCK.release()


def backup_data_async(
    db_path: str | Path,
    processed_dir: str | Path,
    backup_dir: str | Path,
    keep: int = 7,
) -> threading.Thread:
    """Versión async: lanza un hilo daemon. Devuelve el Thread por si se quiere join() en tests."""
    t = threading.Thread(
        target=backup_data,
        args=(db_path, processed_dir, backup_dir, keep),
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
) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime(_TS_FORMAT)
    snapshot = backup_dir / timestamp
    snapshot.mkdir(parents=True, exist_ok=False)

    if db_path.exists():
        shutil.copy2(db_path, snapshot / "database.db")
    else:
        logger.warning("Backup: no existe la DB en %s", db_path)

    if processed_dir.exists():
        shutil.copytree(
            processed_dir,
            snapshot / "images_processed",
            dirs_exist_ok=False,
        )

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
    """Acepta nombres con el patrón `YYYY-MM-DD_HH-MM-SS`."""
    try:
        datetime.strptime(name, _TS_FORMAT)
    except ValueError:
        return False
    return True
