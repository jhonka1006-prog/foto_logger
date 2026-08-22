"""Small shared geocoding client for editable capture addresses."""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class GeocodingError(RuntimeError):
    """Raised when an address cannot be resolved reliably."""


@dataclass(frozen=True)
class GeocodedAddress:
    latitude: float
    longitude: float
    address: str


def geocode_address(address: str, *, timeout: float = 8.0) -> GeocodedAddress:
    query = address.strip()
    if not query:
        raise GeocodingError("Escribe una dirección antes de actualizar las coordenadas.")
    params = urllib.parse.urlencode(
        {"q": query, "format": "jsonv2", "limit": 1, "accept-language": "es"}
    )
    request = urllib.request.Request(
        f"https://nominatim.openstreetmap.org/search?{params}",
        headers={"User-Agent": "FotoLogger/1.5 (desktop geocoding)"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as error:
        logger.warning("Geocoding failed for %r: %s", query, error)
        raise GeocodingError(
            "No se pudo consultar la dirección. Revisa tu conexión e inténtalo de nuevo."
        ) from error
    if not isinstance(payload, list) or not payload:
        raise GeocodingError("No se encontraron coordenadas para esa dirección.")
    result = payload[0]
    try:
        latitude = float(result["lat"])
        longitude = float(result["lon"])
    except (KeyError, TypeError, ValueError) as error:
        raise GeocodingError("El servicio devolvió una ubicación inválida.") from error
    display_name = str(result.get("display_name") or query).strip()
    return GeocodedAddress(latitude, longitude, display_name)
