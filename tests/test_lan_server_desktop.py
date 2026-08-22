from __future__ import annotations

import urllib.error
import urllib.request

from app.lan_server import LanServer
from app.paths import AppPaths


def test_lan_server_is_opt_in_serves_mobile_page_and_stops(tmp_path):
    paths = AppPaths.under(tmp_path / "lan data")
    server = LanServer(paths, port=0)

    assert not server.running
    url = server.start()
    try:
        assert server.running
        assert server.address.port > 0
        local_url = f"http://127.0.0.1:{server.address.port}/mobile"
        with urllib.request.urlopen(local_url, timeout=5) as response:
            body = response.read()
        assert response.status == 200
        assert b"foto_logger" in body
        assert url.endswith(f":{server.address.port}/mobile")
        assert server.address.mobile_url == url
        assert server.address.api_url.endswith(f":{server.address.port}/api/v1")
        with urllib.request.urlopen(f"{server.address.api_url}/health", timeout=5) as api_response:
            assert api_response.status == 200
            assert b'"api_version":"v1"' in api_response.read()
    finally:
        server.stop()

    assert not server.running


def test_lan_server_passes_bearer_token_to_api(tmp_path):
    paths = AppPaths.under(tmp_path / "protected data")
    server = LanServer(paths, port=0, api_token="telegram-secret")
    server.start()
    try:
        health = f"http://127.0.0.1:{server.address.port}/api/v1/health"
        try:
            urllib.request.urlopen(health, timeout=5)
        except urllib.error.HTTPError as error:
            assert error.code == 401
        else:
            raise AssertionError("La API protegida aceptó una solicitud sin token")
        request = urllib.request.Request(
            health, headers={"Authorization": "Bearer telegram-secret"}
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            assert response.status == 200
    finally:
        server.stop()
