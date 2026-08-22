import urllib.error
from datetime import datetime
from io import BytesIO

import pytest

from app.telegram_service import (
    CURRENT_REPORT_BUTTON,
    MAX_INCOMING_FILE_BYTES,
    IncomingFileTooLarge,
    TelegramError,
    TelegramProtocolError,
    _allowed_chat_ids,
    _handle,
    _handle_callback,
    _import_media,
    _main_menu,
    _month_choices,
    _multipart_document,
    _multipart_media,
    _multipart_photo,
    _read_limited,
    _retry_delay,
    _stop_on_signal,
    _StopRequested,
    _telegram,
)


class FakeResponse:
    def __init__(self, content: bytes, headers: dict[str, str] | None = None):
        self.content = BytesIO(content)
        self.headers = headers or {}

    def read(self, size: int = -1) -> bytes:
        return self.content.read(size)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def test_multipart_photo_is_safe_and_complete():
    body, content_type = _multipart_photo('../bad"name.jpg', b"jpeg-bytes")

    assert content_type.startswith("multipart/form-data; boundary=")
    assert b"jpeg-bytes" in body
    assert b"../" not in body
    assert b'filename="badname.jpg"' in body


def test_multipart_media_preserves_name_extension_and_mime_without_header_injection():
    body, _ = _multipart_media(
        "..\\folder/IMG_0007.CR3\r\nX-Bad: yes",
        b"raw-bytes",
        "image/x-canon-cr3\r\nX-Bad: yes",
    )

    assert b"raw-bytes" in body
    assert b'filename="IMG_0007.CR3X-Bad: yes"' in body
    assert b"Content-Type: application/octet-stream\r\n" in body
    assert b"../" not in body


def test_document_multipart_and_month_menu_are_well_formed():
    body, content_type = _multipart_document(42, '../bad"report.pdf', b"%PDF-test", "Agosto")

    assert content_type.startswith("multipart/form-data; boundary=")
    assert b"%PDF-test" in body
    assert b"../" not in body
    assert b'filename="badreport.pdf"' in body
    assert _month_choices(datetime(2026, 1, 5), 3) == [
        ("2026-01", "Enero 2026"),
        ("2025-12", "Diciembre 2025"),
        ("2025-11", "Noviembre 2025"),
    ]
    assert _main_menu()["is_persistent"] is True


def test_handle_replies_only_to_authorized_chat(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.telegram_service._send",
        lambda token, chat_id, text, **kwargs: sent.append((token, chat_id, text, kwargs)),
    )

    _handle("secret", {42}, {"chat": {"id": 7}, "text": "/start"}, "api", "api-token")
    assert sent == []

    _handle("secret", {42}, {"chat": {"id": 42}, "text": "/start"}, "api", "api-token")
    assert sent and sent[0][1] == 42
    assert "reporte PDF" in sent[0][2]
    assert sent[0][3]["reply_markup"]["keyboard"]


def test_report_button_and_callback_generate_requested_month(monkeypatch):
    reports = []
    telegram_calls = []
    monkeypatch.setattr(
        "app.telegram_service._send_report",
        lambda token, chat_id, api_url, api_token, month: reports.append((chat_id, month)),
    )
    monkeypatch.setattr(
        "app.telegram_service._telegram",
        lambda token, method, payload: telegram_calls.append((method, payload)),
    )

    _handle(
        "secret",
        {42},
        {"chat": {"id": 42}, "text": CURRENT_REPORT_BUTTON},
        "api",
        "api-token",
    )
    assert reports[0][0] == 42
    assert len(reports[0][1]) == 7

    _handle_callback(
        "secret",
        {42},
        {"id": "callback-1", "message": {"chat": {"id": 42}}, "data": "report:2026-07"},
        "api",
        "api-token",
    )
    assert reports[-1] == (42, "2026-07")
    assert telegram_calls[0][0] == "answerCallbackQuery"

    _handle_callback(
        "secret",
        {42},
        {"id": "callback-2", "message": {"chat": {"id": 7}}, "data": "report:2026-06"},
        "api",
        "api-token",
    )
    assert reports[-1] == (42, "2026-07")


def test_callback_report_continues_when_acknowledgement_temporarily_fails(monkeypatch):
    reports = []
    monkeypatch.setattr(
        "app.telegram_service._telegram",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(TelegramError("answerCallbackQuery")),
    )
    monkeypatch.setattr(
        "app.telegram_service._send_report",
        lambda _token, chat_id, _url, _api_token, month: reports.append((chat_id, month)),
    )

    _handle_callback(
        "secret",
        {42},
        {"id": "callback-1", "message": {"chat": {"id": 42}}, "data": "report:2026-07"},
        "api",
        "api-token",
    )

    assert reports == [(42, "2026-07")]


def test_rate_limit_retries_using_retry_after_even_for_send_message(monkeypatch):
    calls = []
    sleeps = []
    rate_limit = urllib.error.HTTPError(
        "https://api.telegram.org/botsecret/sendMessage",
        429,
        "rate limited",
        {},
        BytesIO(b'{"ok":false,"error_code":429,"parameters":{"retry_after":2}}'),
    )

    def urlopen(_request, timeout):
        calls.append(timeout)
        if len(calls) == 1:
            raise rate_limit
        return FakeResponse(b'{"ok":true,"result":{"message_id":1}}')

    monkeypatch.setattr("app.telegram_service.urllib.request.urlopen", urlopen)
    monkeypatch.setattr("app.telegram_service.time.sleep", sleeps.append)

    result = _telegram("secret", "sendMessage", {"chat_id": 42, "text": "hola"})

    assert result == {"message_id": 1}
    assert len(calls) == 2
    assert sleeps == [2.0]


def test_mutating_call_is_not_retried_after_ambiguous_network_error(monkeypatch):
    calls = []

    def urlopen(_request, timeout):
        calls.append(timeout)
        raise urllib.error.URLError("token-bearing-url-must-not-escape")

    monkeypatch.setattr("app.telegram_service.urllib.request.urlopen", urlopen)

    with pytest.raises(TelegramError) as captured:
        _telegram("super-secret-token", "sendMessage", {"chat_id": 42, "text": "hola"})

    assert len(calls) == 1
    assert "super-secret-token" not in str(captured.value)
    assert "token-bearing-url" not in str(captured.value)


def test_safe_get_updates_retries_unexpected_json_with_bounded_backoff(monkeypatch):
    calls = []
    sleeps = []

    def urlopen(_request, timeout):
        calls.append(timeout)
        return FakeResponse(b"[]")

    monkeypatch.setattr("app.telegram_service.urllib.request.urlopen", urlopen)
    monkeypatch.setattr("app.telegram_service.time.sleep", sleeps.append)

    with pytest.raises(TelegramProtocolError):
        _telegram("secret", "getUpdates", {"offset": 0})

    assert len(calls) == 3
    assert sleeps == [0.75, 1.5]
    assert _retry_delay(99, 9_999) == 30.0


def test_document_import_preserves_raw_filename_mime_and_passes_api_token_once(monkeypatch):
    sent = []
    api_calls = []
    monkeypatch.setattr(
        "app.telegram_service._telegram",
        lambda _token, method, _payload: (
            {"file_path": "documents/file_12.bin", "file_size": 9} if method == "getFile" else None
        ),
    )
    monkeypatch.setattr("app.telegram_service._download_file", lambda *_args: b"raw-bytes")

    def api_json(*args, **kwargs):
        api_calls.append((args, kwargs))
        return {"items": [{"ok": True, "media": {"code": "FL-RAW-1"}}]}

    monkeypatch.setattr("app.telegram_service._api_json", api_json)
    monkeypatch.setattr(
        "app.telegram_service._send",
        lambda token, chat_id, text, **_kwargs: sent.append((token, chat_id, text)),
    )

    _import_media(
        "bot-token",
        42,
        {
            "document": {
                "file_id": "raw-file-id",
                "file_name": "IMG_0007.CR3",
                "mime_type": "image/x-canon-cr3",
                "file_size": 9,
            }
        },
        "http://127.0.0.1/api/v1",
        "api-secret",
    )

    assert len(api_calls) == 1
    args, kwargs = api_calls[0]
    assert args == ("http://127.0.0.1/api/v1", "api-secret", "/media")
    assert kwargs["method"] == "POST"
    assert b'filename="IMG_0007.CR3"' in kwargs["body"]
    assert b"Content-Type: image/x-canon-cr3" in kwargs["body"]
    assert sent[-1][2] == "Archivo importado: FL-RAW-1"


def test_video_message_is_dispatched_to_media_import(monkeypatch):
    imports = []
    monkeypatch.setattr(
        "app.telegram_service._import_media",
        lambda token, chat_id, message, api_url, api_token: imports.append(
            (token, chat_id, message, api_url, api_token)
        ),
    )

    _handle(
        "secret",
        {42},
        {"chat": {"id": 42}, "video": {"file_id": "video-1", "file_name": "clip.mov"}},
        "api",
        "api-token",
    )

    assert len(imports) == 1
    assert imports[0][2]["video"]["file_name"] == "clip.mov"


def test_oversized_file_is_rejected_before_get_file_or_download(monkeypatch):
    sent = []
    telegram_calls = []
    monkeypatch.setattr(
        "app.telegram_service._telegram",
        lambda *args: telegram_calls.append(args),
    )
    monkeypatch.setattr(
        "app.telegram_service._send",
        lambda _token, _chat_id, text, **_kwargs: sent.append(text),
    )

    _import_media(
        "secret",
        42,
        {
            "document": {
                "file_id": "large",
                "file_name": "large.mov",
                "file_size": MAX_INCOMING_FILE_BYTES + 1,
            }
        },
        "api",
        "api-token",
    )

    assert telegram_calls == []
    assert sent == ["Ese archivo supera el límite de 20 MB para importar desde Telegram."]


def test_stream_limit_does_not_trust_missing_content_length():
    response = FakeResponse(b"x" * 11)

    with pytest.raises(IncomingFileTooLarge):
        _read_limited(response, 10)


def test_chat_configuration_and_shutdown_signal_are_fail_closed():
    assert _allowed_chat_ids("42, -7") == {42, -7}
    with pytest.raises(RuntimeError):
        _allowed_chat_ids("")
    with pytest.raises(RuntimeError):
        _allowed_chat_ids("42,not-a-number")
    with pytest.raises(_StopRequested):
        _stop_on_signal(15, None)
