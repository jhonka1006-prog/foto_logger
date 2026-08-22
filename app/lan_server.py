"""Opt-in Flask server for uploads from phones on the local network."""

from __future__ import annotations

import socket
import threading
from dataclasses import dataclass

from werkzeug.serving import BaseWSGIServer, make_server

from app.main import create_app
from app.paths import AppPaths


def local_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return str(sock.getsockname()[0])
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


@dataclass(frozen=True)
class LanAddress:
    host: str
    port: int

    @property
    def base_url(self) -> str:
        return f"http://{local_ip()}:{self.port}"

    @property
    def mobile_url(self) -> str:
        return f"{self.base_url}/mobile"

    @property
    def api_url(self) -> str:
        return f"{self.base_url}/api/v1"

    @property
    def url(self) -> str:
        """Backward-compatible URL used by the existing desktop share dialog."""
        return self.mobile_url


class LanServer:
    def __init__(self, paths: AppPaths, port: int = 5000, api_token: str = ""):
        self.paths = paths
        self.api_token = api_token
        self.address = LanAddress("0.0.0.0", port)
        self._server: BaseWSGIServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self) -> str:
        if self.running:
            return self.address.url
        app = create_app(
            {
                **self.paths.as_flask_config(),
                "APP_PATHS": self.paths,
                "BACKUP_KEEP": 7,
                "STARTUP_BACKUP": False,
                "API_TOKEN": self.api_token,
            }
        )
        self._server = make_server(self.address.host, self.address.port, app, threaded=True)
        self.address = LanAddress(self.address.host, int(self._server.server_port))
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="foto-logger-lan",
            daemon=True,
        )
        self._thread.start()
        return self.address.url

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
        if self._thread:
            self._thread.join(timeout=5)
        self._server = None
        self._thread = None
