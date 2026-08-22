"""Privacy-conscious geocoding for editable capture addresses."""

from __future__ import annotations

import json
import logging
import math
import re
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import dataclass
from functools import lru_cache

from app.version import __version__

logger = logging.getLogger(__name__)

DEFAULT_COUNTRY = "Colombia"
COUNTRY_CODES: dict[str, str] = {
    "Argentina": "ar",
    "Bolivia": "bo",
    "Brasil": "br",
    "Chile": "cl",
    "Colombia": "co",
    "Costa Rica": "cr",
    "Ecuador": "ec",
    "El Salvador": "sv",
    "España": "es",
    "Estados Unidos": "us",
    "Guatemala": "gt",
    "Honduras": "hn",
    "México": "mx",
    "Nicaragua": "ni",
    "Panamá": "pa",
    "Paraguay": "py",
    "Perú": "pe",
    "Portugal": "pt",
    "República Dominicana": "do",
    "Uruguay": "uy",
    "Venezuela": "ve",
}
COUNTRY_OPTIONS = tuple(COUNTRY_CODES)
COLOMBIAN_CITIES = (
    "Medellín",
    "Bogotá",
    "Cali",
    "Barranquilla",
    "Cartagena",
    "Bucaramanga",
    "Pereira",
    "Manizales",
    "Santa Marta",
    "Cúcuta",
    "Envigado",
    "Itagüí",
    "Bello",
    "Rionegro",
)
_HOUSE_NUMBER_RE = re.compile(
    r"(?:#|\b(?:no|nro|numero|número)\.?\s+)\s*"
    r"([0-9]+[a-z]?(?:\s*(?:sur)?\s*-\s*[0-9]+[a-z]?)?)",
    re.IGNORECASE,
)


class GeocodingError(RuntimeError):
    """Raised when an address cannot be resolved reliably."""


@dataclass(frozen=True)
class GeocodedAddress:
    latitude: float
    longitude: float
    address: str
    city: str = ""
    country: str = ""
    country_code: str = ""


def _normalized(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    return " ".join(
        "".join(char for char in text if not unicodedata.combining(char)).casefold().split()
    )


def _country_code(country: str) -> str | None:
    wanted = _normalized(country)
    for label, code in COUNTRY_CODES.items():
        if _normalized(label) == wanted:
            return code
    return None


def _result_city(details: dict[str, object]) -> str:
    for key in ("city", "town", "village", "municipality", "county"):
        value = str(details.get(key) or "").strip()
        if value:
            return value
    return ""


def _house_number(value: str) -> str:
    match = _HOUSE_NUMBER_RE.search(value)
    if not match:
        return ""
    return "".join(char for char in _normalized(match.group(1)) if char.isalnum())


def _matches_house_number(details: dict[str, object], requested: str) -> bool:
    if not requested:
        return True
    returned = "".join(char for char in _normalized(details.get("house_number")) if char.isalnum())
    return bool(returned) and returned == requested


def _matches_city(result: dict[str, object], requested_city: str) -> bool:
    wanted = _normalized(requested_city)
    if not wanted:
        return True
    details = result.get("address")
    address = details if isinstance(details, dict) else {}
    locality_candidates = [
        address.get("city"),
        address.get("town"),
        address.get("village"),
        address.get("municipality"),
        address.get("county"),
        address.get("state_district"),
    ]
    populated = [candidate for candidate in locality_candidates if candidate]
    if populated:
        return any(wanted in _normalized(candidate) for candidate in populated)
    return wanted in _normalized(result.get("display_name"))


@lru_cache(maxsize=128)
def geocode_address(
    address: str,
    *,
    city: str | None = None,
    country: str = DEFAULT_COUNTRY,
    timeout: float = 8.0,
) -> GeocodedAddress:
    """Resolve an address inside an explicitly selected city and country.

    Country codes are sent as a hard Nominatim filter and every returned
    result is checked again before its coordinates are accepted. Colombia is
    deliberately the default so an ambiguous local address cannot jump to a
    similarly named road in another country.
    """

    query = " ".join(address.split())
    selected_city = " ".join(str(city or "").split())
    selected_country = " ".join(str(country or DEFAULT_COUNTRY).split())
    if not query:
        raise GeocodingError("Escribe una dirección antes de actualizar las coordenadas.")
    country_code = _country_code(selected_country)
    if country_code is None:
        raise GeocodingError("Selecciona un país disponible en la lista.")

    components: list[str] = []
    normalized_components: set[str] = set()
    for component in (query, selected_city, selected_country):
        normalized_component = _normalized(component)
        if component and normalized_component not in normalized_components:
            components.append(component)
            normalized_components.add(normalized_component)
    params = urllib.parse.urlencode(
        {
            "q": ", ".join(components),
            "format": "jsonv2",
            "limit": 5,
            "addressdetails": 1,
            "accept-language": "es",
            "countrycodes": country_code,
        }
    )
    request = urllib.request.Request(
        f"https://nominatim.openstreetmap.org/search?{params}",
        headers={
            "User-Agent": (
                f"FotoLogger/{__version__} (local desktop app; "
                "contact: github.com/jhonka1006-prog/foto_logger)"
            )
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as error:
        # Never write a user's home address into diagnostic logs.
        logger.warning("Geocoding request failed (%s)", type(error).__name__)
        raise GeocodingError(
            "No se pudo consultar la dirección. Revisa tu conexión e inténtalo de nuevo."
        ) from error
    if not isinstance(payload, list) or not payload:
        raise GeocodingError(
            f"No se encontró esa dirección en {selected_city or selected_country}."
        )

    requested_house_number = _house_number(query)
    approximate_street_result = False
    for raw_result in payload:
        if not isinstance(raw_result, dict):
            continue
        details_value = raw_result.get("address")
        details = details_value if isinstance(details_value, dict) else {}
        if _normalized(details.get("country_code")) != country_code:
            continue
        if not _matches_city(raw_result, selected_city):
            continue
        if not _matches_house_number(details, requested_house_number):
            approximate_street_result = approximate_street_result or bool(
                requested_house_number and details.get("road")
            )
            continue
        try:
            latitude = float(raw_result["lat"])
            longitude = float(raw_result["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (
            math.isfinite(latitude)
            and math.isfinite(longitude)
            and -90 <= latitude <= 90
            and -180 <= longitude <= 180
        ):
            continue
        display_name = str(raw_result.get("display_name") or query).strip()
        resolved_country = str(details.get("country") or selected_country).strip()
        return GeocodedAddress(
            latitude,
            longitude,
            display_name,
            selected_city or _result_city(details),
            resolved_country,
            country_code,
        )

    location = ", ".join(part for part in (selected_city, selected_country) if part)
    if approximate_street_result:
        raise GeocodingError(
            f"Se encontró la calle en {location}, pero no el número exacto. "
            "Las coordenadas anteriores no se cambiaron; usa un lugar cercano conocido "
            "o escribe la latitud y longitud manualmente."
        )
    raise GeocodingError(
        f"El servicio no devolvió una coincidencia válida dentro de {location}. "
        "Revisa la ciudad y el país; las coordenadas anteriores no se cambiaron."
    )
