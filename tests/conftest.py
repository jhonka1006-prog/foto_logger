import os
import sys
from pathlib import Path

# Qt must choose the headless backend before any PySide6 module is imported.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

from app.main import create_app
from app.paths import AppPaths


@pytest.fixture
def app(tmp_path):
    paths = AppPaths.under(tmp_path / "foto-logger-test").ensure()
    test_app = create_app(
        {
            "TESTING": True,
            "APP_PATHS": paths,
            **paths.as_flask_config(),
            "BACKUP_KEEP": 3,
            "STARTUP_BACKUP": False,
        }
    )
    yield test_app


@pytest.fixture
def client(app):
    return app.test_client()
