import io
from pathlib import Path

from app.location_service import GeocodedAddress

FIXTURES = Path(__file__).parent / "fixtures"


def test_health_and_future_bot_menu(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.get_json() == {
        "api_version": "v1",
        "service": "foto_logger",
        "status": "ok",
    }

    menu = client.get("/api/v1/menu")
    assert menu.status_code == 200
    assert [item["label"] for item in menu.get_json()["items"]] == [
        "Galería",
        "Subir fotos",
        "Reporte mensual PDF",
    ]
    capabilities = client.get("/api/v1/capabilities")
    assert capabilities.status_code == 200
    assert capabilities.get_json()["features"]["edit_capture_metadata"] is True
    assert capabilities.get_json()["features"]["monthly_pdf_report"] is True


def test_monthly_report_generates_pdf_and_validates_parameters(client):
    original = (FIXTURES / "without-exif.jpg").read_bytes()
    uploaded = client.post(
        "/api/v1/media",
        data={
            "file": (io.BytesIO(original), "reporte.jpg"),
            "captured_at": "2026-08-22 14:05:06",
        },
        content_type="multipart/form-data",
    )
    assert uploaded.status_code == 201

    report = client.get("/api/v1/reports/monthly?month=2026-08&per_page=6")
    assert report.status_code == 200
    assert report.mimetype == "application/pdf"
    assert report.data.startswith(b"%PDF")
    assert "foto_logger_2026-08_6pp.pdf" in report.headers["Content-Disposition"]

    assert client.get("/api/v1/reports/monthly?month=2026-8").status_code == 400
    assert client.get("/api/v1/reports/monthly?month=2026-08&per_page=many").status_code == 400
    assert client.get("/api/v1/reports/monthly?month=2026-08&per_page=3").status_code == 400
    assert client.get("/api/v1/reports/monthly?month=2099-01").status_code == 404


def test_media_list_validates_filters_and_pagination(client):
    response = client.get("/api/v1/media")
    assert response.status_code == 200
    assert response.get_json()["items"] == []

    assert client.get("/api/v1/media?type=audio").status_code == 400
    assert client.get("/api/v1/media?month=2026-8").status_code == 400
    assert client.get("/api/v1/media?limit=nope").status_code == 400


def test_upload_lookup_and_download_preserve_original_name(client):
    original = (FIXTURES / "without-exif.jpg").read_bytes()
    response = client.post(
        "/api/v1/media",
        data={
            "file": (io.BytesIO(original), "foto-via-api.jpg"),
            "captured_at": "2026-08-22 14:05:06",
            "latitude": "41.4033889",
            "longitude": "2.1740278",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 201
    payload = response.get_json()
    assert payload["imported"] == 1
    media = payload["items"][0]["media"]
    assert media["name"] == "foto-via-api.jpg"
    assert media["captured_at"] == "2026-08-22 14:05:06"
    assert media["code"].startswith("FL-20260822-")
    assert media["coordinates"] == {
        "latitude": 41.4033889,
        "longitude": 2.1740278,
        "dms": "41° 24' 12.2\" N, 2° 10' 26.5\" E",
    }

    detail = client.get(media["links"]["self"])
    assert detail.status_code == 200
    assert detail.get_json()["code"] == media["code"]
    assert detail.get_json()["metadata"]["datetime"] == "2026-08-22 14:05:06"
    assert detail.get_json()["metadata"]["gps"]["dms"] == media["coordinates"]["dms"]

    downloaded = client.get(media["links"]["original"])
    assert downloaded.status_code == 200
    assert downloaded.data == original

    edited = client.patch(
        f"/api/v1/media/{media['code']}",
        json={
            "captured_at": "2026-08-23 08:09:10",
            "latitude": 6.25184,
            "longitude": -75.56359,
        },
    )
    assert edited.status_code == 200
    assert edited.get_json()["captured_at"] == "2026-08-23 08:09:10"
    assert edited.get_json()["coordinates"]["latitude"] == 6.25184

    removed_location = client.patch(
        f"/api/v1/media/{media['code']}",
        json={"latitude": None, "longitude": None},
    )
    assert removed_location.status_code == 200
    assert removed_location.get_json()["coordinates"]["latitude"] is None


def test_changing_address_updates_coordinates_and_response(client, monkeypatch):
    original = (FIXTURES / "without-exif.jpg").read_bytes()
    uploaded = client.post(
        "/api/v1/media",
        data={"file": (io.BytesIO(original), "direccion.jpg")},
        content_type="multipart/form-data",
    ).get_json()["items"][0]["media"]
    monkeypatch.setattr(
        "app.api.geocode_address",
        lambda _address, **_context: GeocodedAddress(
            6.2104,
            -75.5715,
            "Parque El Poblado, Medellín, Colombia",
            "Medellín",
            "Colombia",
            "co",
        ),
    )

    response = client.patch(
        f"/api/v1/media/{uploaded['code']}",
        json={"address": "Parque El Poblado", "city": "Medellín", "country": "Colombia"},
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["address"] == "Parque El Poblado, Medellín, Colombia"
    assert payload["location"] == {"city": "Medellín", "country": "Colombia"}
    assert payload["coordinates"]["latitude"] == 6.2104
    assert payload["coordinates"]["longitude"] == -75.5715


def test_upload_validates_metadata_before_import(client):
    original = (FIXTURES / "without-exif.jpg").read_bytes()

    invalid_date = client.post(
        "/api/v1/media",
        data={
            "file": (io.BytesIO(original), "foto.jpg"),
            "captured_at": "22/08/2026 14:05",
        },
        content_type="multipart/form-data",
    )
    assert invalid_date.status_code == 400
    assert "YYYY-MM-DD HH:MM:SS" in invalid_date.get_json()["message"]

    missing_longitude = client.post(
        "/api/v1/media",
        data={"file": (io.BytesIO(original), "foto.jpg"), "latitude": "4.5"},
        content_type="multipart/form-data",
    )
    assert missing_longitude.status_code == 400

    out_of_range = client.post(
        "/api/v1/media",
        data={
            "file": (io.BytesIO(original), "foto.jpg"),
            "latitude": "91",
            "longitude": "0",
        },
        content_type="multipart/form-data",
    )
    assert out_of_range.status_code == 400

    assert client.get("/api/v1/media").get_json()["pagination"]["total"] == 0


def test_configured_bearer_token_protects_all_api_routes(app):
    app.config["API_TOKEN"] = "telegram-secret"
    client = app.test_client()

    assert client.get("/api/v1/health").status_code == 401
    assert (
        client.get("/api/v1/health", headers={"Authorization": "Bearer wrong"}).status_code == 401
    )
    response = client.get(
        "/api/v1/health",
        headers={"Authorization": "Bearer telegram-secret"},
    )
    assert response.status_code == 200
