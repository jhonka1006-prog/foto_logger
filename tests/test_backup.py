"""Tests del módulo app.backup."""

from pathlib import Path
from time import sleep

from app.backup import _is_snapshot_name, backup_data


def _seed(tmp_path: Path):
    """Crea un escenario mínimo: una DB y un par de fotos procesadas."""
    db = tmp_path / "database.db"
    db.write_bytes(b"fake-sqlite-bytes")
    proc = tmp_path / "processed"
    proc.mkdir()
    (proc / "a.jpg").write_bytes(b"AAA")
    (proc / "b.jpg").write_bytes(b"BBB")
    backups = tmp_path / "backups"
    return db, proc, backups


def test_backup_crea_snapshot_completo(tmp_path):
    db, proc, backups = _seed(tmp_path)
    snap = backup_data(db, proc, backups, keep=3)

    assert snap is not None and snap.exists()
    assert (snap / "database.db").read_bytes() == b"fake-sqlite-bytes"
    assert (snap / "images_processed" / "a.jpg").read_bytes() == b"AAA"
    assert (snap / "images_processed" / "b.jpg").read_bytes() == b"BBB"
    assert _is_snapshot_name(snap.name)


def test_rotacion_mantiene_solo_los_ultimos_keep(tmp_path):
    db, proc, backups = _seed(tmp_path)

    # Generamos 5 snapshots espaciados 1 s (suficiente para que el timestamp difiera).
    snapshots = []
    for _ in range(5):
        s = backup_data(db, proc, backups, keep=3)
        snapshots.append(s)
        sleep(1.05)

    existentes = sorted(p for p in backups.iterdir() if p.is_dir())
    assert len(existentes) == 3, f"esperaba 3, hay {len(existentes)}: {existentes}"
    # Los 3 que quedan son los 3 últimos creados.
    assert {p.name for p in existentes} == {s.name for s in snapshots[-3:]}


def test_es_idempotente_con_lock_concurrente(tmp_path):
    """Si se invoca mientras hay un backup en curso, el segundo retorna None."""
    db, proc, backups = _seed(tmp_path)
    # Ocupamos el lock manualmente para simular concurrencia.
    from app.backup import _BACKUP_LOCK

    assert _BACKUP_LOCK.acquire(blocking=False)
    try:
        result = backup_data(db, proc, backups, keep=3)
        assert result is None, "esperaba None cuando el lock está ocupado"
    finally:
        _BACKUP_LOCK.release()

    # Una vez liberado, sí funciona.
    result = backup_data(db, proc, backups, keep=3)
    assert result is not None and result.exists()
