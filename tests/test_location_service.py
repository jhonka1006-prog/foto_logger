import json
import urllib.parse

import pytest

import app.location_service as location_service
from app.location_service import GeocodingError, geocode_address


class _Response:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


def _result(
    *, city="Perímetro Urbano Medellín", country="Colombia", code="co", house_number="1-50"
):
    return {
        "lat": "6.2093857",
        "lon": "-75.5708593",
        "display_name": "Carrera 43A, El Poblado, Medellín, Antioquia, Colombia",
        "address": {
            "road": "Carrera 43A",
            "house_number": house_number,
            "city": city,
            "state": "Antioquia",
            "country": country,
            "country_code": code,
        },
    }


def test_medellin_query_is_hard_limited_to_colombia(monkeypatch):
    captured = {}

    def urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["user_agent"] = request.headers["User-agent"]
        captured["timeout"] = timeout
        return _Response([_result()])

    geocode_address.cache_clear()
    monkeypatch.setattr(location_service.urllib.request, "urlopen", urlopen)

    result = geocode_address("Carrera 43A #1-50", city="Medellín", country="Colombia", timeout=4)

    params = urllib.parse.parse_qs(urllib.parse.urlparse(captured["url"]).query)
    assert params["countrycodes"] == ["co"]
    assert params["addressdetails"] == ["1"]
    assert params["limit"] == ["5"]
    assert params["q"] == ["Carrera 43A #1-50, Medellín, Colombia"]
    assert "FotoLogger/" in captured["user_agent"]
    assert captured["timeout"] == 4
    assert result.latitude == pytest.approx(6.2093857)
    assert result.longitude == pytest.approx(-75.5708593)
    assert result.city == "Medellín"
    assert result.country_code == "co"


def test_default_region_is_colombia_and_rejects_mexico_result(monkeypatch):
    geocode_address.cache_clear()
    monkeypatch.setattr(
        location_service.urllib.request,
        "urlopen",
        lambda *_args, **_kwargs: _Response(
            [_result(city="Ciudad de México", country="México", code="mx")]
        ),
    )

    with pytest.raises(GeocodingError, match="no devolvió una coincidencia válida"):
        geocode_address("Calle 10", city="Medellín")


def test_city_must_match_even_inside_selected_country(monkeypatch):
    geocode_address.cache_clear()
    monkeypatch.setattr(
        location_service.urllib.request,
        "urlopen",
        lambda *_args, **_kwargs: _Response([_result(city="Bogotá")]),
    )

    with pytest.raises(GeocodingError, match="coincidencia válida dentro de Medellín, Colombia"):
        geocode_address("Calle 10", city="Medellín", country="Colombia")


def test_unknown_country_is_rejected_before_network(monkeypatch):
    called = []
    monkeypatch.setattr(
        location_service.urllib.request,
        "urlopen",
        lambda *_args, **_kwargs: called.append(True),
    )

    with pytest.raises(GeocodingError, match="país disponible"):
        geocode_address("Calle 10", city="Medellín", country="País inexistente")
    assert called == []


def test_numbered_address_rejects_road_only_approximation(monkeypatch):
    geocode_address.cache_clear()
    monkeypatch.setattr(
        location_service.urllib.request,
        "urlopen",
        lambda *_args, **_kwargs: _Response([_result(house_number="")]),
    )

    with pytest.raises(GeocodingError, match="no el número exacto"):
        geocode_address("Carrera 43A #1-50", city="Medellín", country="Colombia")


def test_private_address_is_not_written_to_logs(monkeypatch, caplog):
    geocode_address.cache_clear()

    def fail(*_args, **_kwargs):
        raise TimeoutError

    monkeypatch.setattr(location_service.urllib.request, "urlopen", fail)
    with pytest.raises(GeocodingError):
        geocode_address("Mi dirección privada 123", city="Medellín")

    assert "Mi dirección privada" not in caplog.text
