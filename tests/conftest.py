import os
import sys
from pathlib import Path

# Qt must choose the headless backend before any PySide6 module is imported.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

from app.main import create_app


@pytest.fixture
def app(tmp_path):
    (tmp_path / "orig").mkdir()
    (tmp_path / "proc").mkdir()
    (tmp_path / "exports").mkdir()
    (tmp_path / "backups").mkdir()
    test_app = create_app(
        {
            "TESTING": True,
            "DB_PATH": str(tmp_path / "test.db"),
            "ORIGINAL_DIR": str(tmp_path / "orig"),
            "PROCESSED_DIR": str(tmp_path / "proc"),
            "EXPORT_DIR": str(tmp_path / "exports"),
            "BACKUP_DIR": str(tmp_path / "backups"),
            "BACKUP_KEEP": 3,
        }
    )
    yield test_app


@pytest.fixture
def client(app):
    return app.test_client()
