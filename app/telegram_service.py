"""Persistent Telegram adapter backed by Foto Logger's authenticated local API."""

from __future__ import annotations

import json
import logging
import re
import secrets
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from werkzeug.serving import make_server

from app.main import create_app
from app.paths import AppPaths

logger = logging.getLogger(__name__)
BOT_ACCOUNT = "@maxuu87bot"
TOKEN_KEYCHAIN_SERVICE = "Foto Logger Telegram Bot Token"
CHATS_KEYCHAIN_SERVICE = "Foto Logger Telegram Allowed Chats"
TELEGRAM_REQUEST_TIMEOUT = 40
TELEGRAM_LONG_POLL_SECONDS = 25
LOCAL_API_TIMEOUT = 180
# Telegram's hosted Bot API rejects downloads above its own limit. Keeping the
# adapter at 20 MiB also prevents a chat from exhausting the desktop process.
MAX_INCOMING_FILE_BYTES = 20 * 1024 * 1024
MAX_REPORT_BYTES = 49 * 1024 * 1024
MAX_TELEGRAM_ATTEMPTS = 3
MAX_RETRY_DELAY_SECONDS = 30.0
_SAFE_RETRY_METHODS = frozenset(
    {"answerCallbackQuery", "getFile", "getMe", "getUpdates", "setMyCommands"}
)
_MIME_TYPE_RE = re.compile(r"^[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+$")


class TelegramError(RuntimeError):
    """Sanitised Telegram failure which never includes the token-bearing URL."""

    def __init__(
        self,
        method: str,
        *,
        retryable: bool = False,
        retry_after: float | None = None,
        rate_limited: bool = False,
    ) -> None:
        super().__init__(f"Telegram rechazó {method}")
        self.retryable = retryable
        self.retry_after = retry_after
        self.rate_limited = rate_limited


class TelegramProtocolError(TelegramError):
    """Telegram returned JSON that does not match the Bot API envelope."""


class IncomingFileTooLarge(RuntimeError):
    """Incoming Telegram media exceeds the adapter's bounded memory budget."""


class _StopRequested(BaseException):
    """Interrupt blocking network I/O when the parent app terminates us."""


@dataclass(frozen=True)
class _IncomingMedia:
    file_id: str
    filename: str
    mime_type: str
    file_size: int | None
    kind: str


def _keychain_secret(service: str) -> str:
    return subprocess.check_output(
        ["security", "find-generic-password", "-w", "-a", BOT_ACCOUNT, "-s", service],
        text=True,
    ).strip()


def _retry_delay(attempt: int, retry_after: float | None = None) -> float:
    """Return a bounded delay; Telegram's retry_after wins when supplied."""
    if retry_after is not None:
        return min(max(retry_after, 0.0), MAX_RETRY_DELAY_SECONDS)
    return min(0.75 * (2**attempt), MAX_RETRY_DELAY_SECONDS)


def _json_object(raw: bytes, method: str) -> dict[str, Any]:
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise TelegramProtocolError(method, retryable=True) from error
    if not isinstance(payload, dict):
        raise TelegramProtocolError(method, retryable=True)
    return payload


def _retry_after(payload: dict[str, Any], header_value: str | None = None) -> float | None:
    parameters = payload.get("parameters")
    value = parameters.get("retry_after") if isinstance(parameters, dict) else None
    if value is None:
        value = header_value
    if value is None:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return max(parsed, 0.0)


def _telegram_result(
    payload: dict[str, Any],
    method: str,
    *,
    http_status: int | None = None,
    retry_after_header: str | None = None,
) -> Any:
    if payload.get("ok") is True:
        return payload.get("result")
    try:
        error_code = int(payload.get("error_code") or http_status or 0)
    except (TypeError, ValueError):
        error_code = http_status or 0
    rate_limited = error_code == 429
    retry_after = _retry_after(payload, retry_after_header) if rate_limited else None
    raise TelegramError(
        method,
        retryable=rate_limited or error_code >= 500,
        retry_after=retry_after,
        rate_limited=rate_limited,
    )


def _telegram_request(
    token: str,
    method: str,
    body: bytes,
    content_type: str,
    *,
    timeout: float = TELEGRAM_REQUEST_TIMEOUT,
    safe_to_retry: bool = False,
    max_attempts: int = MAX_TELEGRAM_ATTEMPTS,
) -> Any:
    """Call Telegram with bounded retries and mutation-aware duplicate protection."""
    attempts = max(max_attempts, 1)
    for attempt in range(attempts):
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/{method}",
            data=body,
            headers={"Content-Type": content_type},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return _telegram_result(_json_object(response.read(), method), method)
        except urllib.error.HTTPError as error:
            try:
                payload = _json_object(error.read(), method)
            except TelegramProtocolError:
                payload = {}
            header_value = error.headers.get("Retry-After") if error.headers else None
            failure = TelegramError(
                method,
                retryable=error.code == 429 or error.code >= 500,
                retry_after=_retry_after(payload, header_value) if error.code == 429 else None,
                rate_limited=error.code == 429,
            )
            try:
                _telegram_result(
                    payload,
                    method,
                    http_status=error.code,
                    retry_after_header=header_value,
                )
            except TelegramError as parsed_failure:
                failure = parsed_failure
            can_retry = failure.rate_limited or (safe_to_retry and failure.retryable)
            if not can_retry or attempt + 1 >= attempts:
                raise failure from None
            time.sleep(_retry_delay(attempt, failure.retry_after))
        except TelegramError as error:
            can_retry = error.rate_limited or (safe_to_retry and error.retryable)
            if not can_retry or attempt + 1 >= attempts:
                raise
            time.sleep(_retry_delay(attempt, error.retry_after))
        except (OSError, TimeoutError, urllib.error.URLError):
            # A network failure after a mutating request has an ambiguous result.
            # Never resend sendMessage/sendDocument automatically in that case.
            if not safe_to_retry or attempt + 1 >= attempts:
                raise TelegramError(method, retryable=True) from None
            time.sleep(_retry_delay(attempt))
    raise TelegramError(method)


def _telegram(token: str, method: str, payload: dict[str, Any]) -> Any:
    return _telegram_request(
        token,
        method,
        json.dumps(payload).encode("utf-8"),
        "application/json",
        safe_to_retry=method in _SAFE_RETRY_METHODS,
    )


def _api_json(
    api_url: str,
    api_token: str,
    path: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    content_type: str | None = None,
) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {api_token}"}
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(f"{api_url}{path}", data=body, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=LOCAL_API_TIMEOUT) as response:
        try:
            payload = json.loads(response.read().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise RuntimeError("La API local devolvió JSON inválido") from error
    if not isinstance(payload, dict):
        raise RuntimeError("La API local devolvió una respuesta inesperada")
    return payload


UPLOAD_BUTTON = "📷 Cargar fotos"
CURRENT_REPORT_BUTTON = "📄 Reporte del mes"
CHOOSE_MONTH_BUTTON = "🗓 Elegir otro mes"
RECENT_BUTTON = "🖼 Últimos registros"
RULES_BUTTON = "ℹ️ Reglas y ayuda"


def _main_menu() -> dict[str, Any]:
    return {
        "keyboard": [
            [{"text": UPLOAD_BUTTON}, {"text": CURRENT_REPORT_BUTTON}],
            [{"text": CHOOSE_MONTH_BUTTON}, {"text": RECENT_BUTTON}],
            [{"text": RULES_BUTTON}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
        "input_field_placeholder": "Elige una opción o envía una foto",
    }


def _send(
    token: str,
    chat_id: int,
    text: str,
    *,
    reply_markup: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    _telegram(token, "sendMessage", payload)


def _month_label(month: str) -> str:
    names = (
        "enero",
        "febrero",
        "marzo",
        "abril",
        "mayo",
        "junio",
        "julio",
        "agosto",
        "septiembre",
        "octubre",
        "noviembre",
        "diciembre",
    )
    year, number = (int(part) for part in month.split("-"))
    return f"{names[number - 1]} {year}"


def _month_choices(now: datetime | None = None, count: int = 8) -> list[tuple[str, str]]:
    current = now or datetime.now()
    year, month = current.year, current.month
    choices = []
    for _ in range(count):
        value = f"{year:04d}-{month:02d}"
        choices.append((value, _month_label(value).capitalize()))
        month -= 1
        if month == 0:
            year -= 1
            month = 12
    return choices


def _month_menu() -> dict[str, Any]:
    choices = _month_choices()
    return {
        "inline_keyboard": [
            [
                {"text": label, "callback_data": f"report:{month}"}
                for month, label in choices[index : index + 2]
            ]
            for index in range(0, len(choices), 2)
        ]
    }


def _read_limited(response: Any, limit: int) -> bytes:
    declared = (
        response.headers.get("Content-Length") if getattr(response, "headers", None) else None
    )
    try:
        if declared is not None and int(declared) > limit:
            raise IncomingFileTooLarge
    except ValueError:
        pass
    content = BytesIO()
    remaining = limit + 1
    while remaining:
        chunk = response.read(min(64 * 1024, remaining))
        if not chunk:
            break
        content.write(chunk)
        remaining -= len(chunk)
    if content.tell() > limit:
        raise IncomingFileTooLarge
    return content.getvalue()


def _api_bytes(
    api_url: str,
    api_token: str,
    path: str,
    *,
    max_bytes: int = MAX_REPORT_BYTES,
) -> bytes:
    request = urllib.request.Request(
        f"{api_url}{path}",
        headers={"Authorization": f"Bearer {api_token}"},
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=LOCAL_API_TIMEOUT) as response:
        return _read_limited(response, max_bytes)


def _multipart_document(
    chat_id: int,
    filename: str,
    content: bytes,
    caption: str,
) -> tuple[bytes, str]:
    boundary = f"foto-logger-{secrets.token_hex(12)}"
    safe_name = _safe_filename(filename, "reporte.pdf")
    fields = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="document"; '
        f'filename="{safe_name}"\r\nContent-Type: application/pdf\r\n\r\n'
    ).encode()
    body = fields + content + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def _send_document(
    token: str,
    chat_id: int,
    filename: str,
    content: bytes,
    caption: str,
) -> None:
    if len(content) > MAX_REPORT_BYTES:
        raise IncomingFileTooLarge
    body, content_type = _multipart_document(chat_id, filename, content, caption)
    _telegram_request(
        token,
        "sendDocument",
        body,
        content_type,
        timeout=LOCAL_API_TIMEOUT,
        safe_to_retry=False,
    )


def _send_report(token: str, chat_id: int, api_url: str, api_token: str, month: str) -> None:
    _send(token, chat_id, f"Preparando el reporte de {_month_label(month)}…")
    try:
        content = _api_bytes(api_url, api_token, f"/reports/monthly?month={month}&per_page=6")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            _send(token, chat_id, f"No hay fotos para el reporte de {_month_label(month)}.")
            return
        raise
    except IncomingFileTooLarge:
        _send(
            token,
            chat_id,
            "El reporte supera el tamaño permitido por Telegram. "
            "La copia sigue disponible en Foto Logger y en el Escritorio.",
        )
        return
    filename = f"foto_logger_{month}_6pp.pdf"
    _send_document(
        token,
        chat_id,
        filename,
        content,
        f"Reporte general de Foto Logger · {_month_label(month)}",
    )


def _recent(token: str, chat_id: int, api_url: str, api_token: str) -> None:
    payload = _api_json(api_url, api_token, "/media?limit=5")
    raw_items = payload.get("items")
    if raw_items is not None and not isinstance(raw_items, list):
        raise RuntimeError("La API local devolvió una lista de medios inválida")
    items = [item for item in (raw_items or []) if isinstance(item, dict)]
    if not items:
        _send(token, chat_id, "La galería está vacía.")
        return
    lines = [
        f"{item.get('code')} · {item.get('name')} · {item.get('captured_at')}" for item in items
    ]
    _send(token, chat_id, "Últimos registros:\n" + "\n".join(lines))


def _safe_filename(filename: str, fallback: str) -> str:
    candidate = Path(str(filename).replace("\\", "/")).name
    candidate = "".join(character for character in candidate if character.isprintable())
    return candidate.replace('"', "").replace("\r", "").replace("\n", "") or fallback


def _safe_mime_type(mime_type: str) -> str:
    candidate = str(mime_type).strip().lower()
    if not _MIME_TYPE_RE.fullmatch(candidate):
        return "application/octet-stream"
    return candidate


def _multipart_media(filename: str, content: bytes, mime_type: str) -> tuple[bytes, str]:
    boundary = f"foto-logger-{secrets.token_hex(12)}"
    safe_name = _safe_filename(filename, "telegram-media")
    safe_type = _safe_mime_type(mime_type)
    body = (
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{safe_name}"\r\n'
            f"Content-Type: {safe_type}\r\n\r\n"
        ).encode()
        + content
        + f"\r\n--{boundary}--\r\n".encode()
    )
    return body, f"multipart/form-data; boundary={boundary}"


def _multipart_photo(filename: str, content: bytes) -> tuple[bytes, str]:
    """Backward-compatible helper retained for callers of the original adapter."""
    return _multipart_media(filename, content, "image/jpeg")


def _file_size(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _incoming_media(message: dict[str, Any]) -> _IncomingMedia | None:
    photos = message.get("photo")
    if isinstance(photos, list) and photos and isinstance(photos[-1], dict):
        photo = photos[-1]
        file_id = str(photo.get("file_id") or "")
        if file_id:
            return _IncomingMedia(
                file_id=file_id,
                filename="telegram-photo.jpg",
                mime_type="image/jpeg",
                file_size=_file_size(photo.get("file_size")),
                kind="foto",
            )
    for key, fallback, default_type, label in (
        ("document", "telegram-document", "application/octet-stream", "archivo"),
        ("video", "telegram-video.mp4", "video/mp4", "vídeo"),
    ):
        item = message.get(key)
        if not isinstance(item, dict):
            continue
        file_id = str(item.get("file_id") or "")
        if not file_id:
            continue
        return _IncomingMedia(
            file_id=file_id,
            filename=_safe_filename(str(item.get("file_name") or ""), fallback),
            mime_type=_safe_mime_type(str(item.get("mime_type") or default_type)),
            file_size=_file_size(item.get("file_size")),
            kind=label,
        )
    return None


def _download_file(token: str, file_path: str) -> bytes:
    safe_path = urllib.parse.quote(str(file_path).lstrip("/"), safe="/")
    if not safe_path:
        raise TelegramProtocolError("getFile")
    url = f"https://api.telegram.org/file/bot{token}/{safe_path}"
    for attempt in range(MAX_TELEGRAM_ATTEMPTS):
        try:
            with urllib.request.urlopen(url, timeout=TELEGRAM_REQUEST_TIMEOUT) as response:
                return _read_limited(response, MAX_INCOMING_FILE_BYTES)
        except IncomingFileTooLarge:
            raise
        except urllib.error.HTTPError as error:
            if error.code != 429 and error.code < 500:
                raise TelegramError("downloadFile") from None
            if attempt + 1 >= MAX_TELEGRAM_ATTEMPTS:
                raise TelegramError("downloadFile", retryable=True) from None
            header = error.headers.get("Retry-After") if error.headers else None
            time.sleep(_retry_delay(attempt, _retry_after({}, header)))
        except (OSError, TimeoutError, urllib.error.URLError):
            if attempt + 1 >= MAX_TELEGRAM_ATTEMPTS:
                raise TelegramError("downloadFile", retryable=True) from None
            time.sleep(_retry_delay(attempt))
    raise TelegramError("downloadFile")


def _import_media(
    token: str,
    chat_id: int,
    message: dict[str, Any],
    api_url: str,
    api_token: str,
) -> None:
    incoming = _incoming_media(message)
    if incoming is None:
        return
    if incoming.file_size is not None and incoming.file_size > MAX_INCOMING_FILE_BYTES:
        _send(
            token,
            chat_id,
            f"Ese {incoming.kind} supera el límite de 20 MB para importar desde Telegram.",
        )
        return
    file_info = _telegram(token, "getFile", {"file_id": incoming.file_id})
    if not isinstance(file_info, dict) or not file_info.get("file_path"):
        raise TelegramProtocolError("getFile")
    remote_size = _file_size(file_info.get("file_size"))
    if remote_size is not None and remote_size > MAX_INCOMING_FILE_BYTES:
        _send(
            token,
            chat_id,
            f"Ese {incoming.kind} supera el límite de 20 MB para importar desde Telegram.",
        )
        return
    try:
        content = _download_file(token, str(file_info["file_path"]))
    except IncomingFileTooLarge:
        _send(
            token,
            chat_id,
            f"Ese {incoming.kind} supera el límite de 20 MB para importar desde Telegram.",
        )
        return
    if not content:
        _send(token, chat_id, f"Telegram devolvió el {incoming.kind} vacío; no se importó.")
        return
    body, content_type = _multipart_media(incoming.filename, content, incoming.mime_type)
    try:
        # api_token is intentionally passed once; this call is covered against the
        # historical duplicate-positional-argument regression.
        payload = _api_json(
            api_url,
            api_token,
            "/media",
            method="POST",
            body=body,
            content_type=content_type,
        )
    except urllib.error.HTTPError as error:
        if error.code == 413:
            _send(token, chat_id, "El archivo supera el límite de importación de Foto Logger.")
            return
        raise
    items = payload.get("items") or []
    first = items[0] if isinstance(items, list) and items and isinstance(items[0], dict) else {}
    media = first.get("media") if first.get("ok") else None
    if not isinstance(media, dict):
        _send(
            token,
            chat_id,
            f"No se pudo importar {incoming.filename}. "
            "Comprueba que el formato esté admitido y el archivo no esté dañado.",
        )
        return
    code = str(media.get("code") or "").strip()
    if not code:
        raise RuntimeError("Foto Logger importó el archivo sin devolver su código")
    _send(token, chat_id, f"Archivo importado: {code}")


def _import_photo(
    token: str,
    chat_id: int,
    message: dict[str, Any],
    api_url: str,
    api_token: str,
) -> None:
    """Backward-compatible alias for the original photo-only entry point."""
    _import_media(token, chat_id, message, api_url, api_token)


def _handle(
    token: str,
    allowed: set[int],
    message: dict[str, Any],
    api_url: str,
    api_token: str,
) -> None:
    try:
        chat_id = int((message.get("chat") or {}).get("id", 0))
    except (TypeError, ValueError):
        logger.warning("Ignored malformed Telegram message")
        return
    if chat_id not in allowed:
        # Chat identifiers are authorization data; do not persist them in logs.
        logger.warning("Ignored unauthorized Telegram chat")
        return
    text = str(message.get("text") or "")
    if text.startswith(("/start", "/menu")):
        _send(
            token,
            chat_id,
            "Foto Logger está conectado. Desde este menú puedes cargar fotos y recibir "
            "un reporte PDF del mes vigente o de otro mes.",
            reply_markup=_main_menu(),
        )
    elif text.startswith("/help") or text.startswith("/rules") or text == RULES_BUTTON:
        _send(
            token,
            chat_id,
            "Reglas de uso:\n"
            "• Solo los chats autorizados pueden usar este bot.\n"
            "• Foto Logger debe permanecer abierto en el Mac.\n"
            "• Envía fotos, RAW o vídeos admitidos como imagen, vídeo o archivo.\n"
            "• El límite de entrada desde Telegram es 20 MB por archivo.\n"
            "• /report genera el mes vigente y /report YYYY-MM genera otro mes.\n"
            "• Telegram almacena los mensajes en su nube; evita contenido altamente sensible.",
            reply_markup=_main_menu(),
        )
    elif text.startswith("/recent") or text == RECENT_BUTTON:
        _recent(token, chat_id, api_url, api_token)
    elif text == UPLOAD_BUTTON:
        _send(
            token,
            chat_id,
            "Envíame fotos, archivos RAW o vídeos de hasta 20 MB. "
            "Importaré cada archivo admitido en la galería.",
        )
    elif text == CHOOSE_MONTH_BUTTON:
        _send(token, chat_id, "Selecciona el mes del reporte:", reply_markup=_month_menu())
    elif text == CURRENT_REPORT_BUTTON or text.startswith("/report"):
        parts = text.split(maxsplit=1) if text.startswith("/report") else []
        month = parts[1].strip() if len(parts) == 2 else datetime.now().strftime("%Y-%m")
        if not _valid_month(month):
            _send(token, chat_id, "Mes inválido. Usa /report YYYY-MM, por ejemplo /report 2026-08.")
            return
        _send_report(token, chat_id, api_url, api_token, month)
    elif any(message.get(key) for key in ("photo", "document", "video")):
        _import_media(token, chat_id, message, api_url, api_token)


def _valid_month(value: str) -> bool:
    try:
        parsed = datetime.strptime(value, "%Y-%m")
    except ValueError:
        return False
    return parsed.strftime("%Y-%m") == value


def _handle_callback(
    token: str,
    allowed: set[int],
    callback: dict[str, Any],
    api_url: str,
    api_token: str,
) -> None:
    callback_id = str(callback.get("id") or "")
    message = callback.get("message") or {}
    try:
        chat_id = int((message.get("chat") or {}).get("id", 0))
    except (TypeError, ValueError):
        logger.warning("Ignored malformed Telegram callback")
        return
    if chat_id not in allowed:
        logger.warning("Ignored unauthorized Telegram callback")
        return
    if callback_id:
        try:
            _telegram(token, "answerCallbackQuery", {"callback_query_id": callback_id})
        except TelegramError:
            # A failed acknowledgement must not discard the requested report.
            logger.warning("Telegram callback acknowledgement failed")
    data = str(callback.get("data") or "")
    if data.startswith("report:") and _valid_month(data[7:]):
        _send_report(token, chat_id, api_url, api_token, data[7:])


def _allowed_chat_ids(raw: str) -> set[int]:
    try:
        parsed = {int(value.strip()) for value in raw.split(",") if value.strip()}
    except ValueError as error:
        raise RuntimeError("La lista de chats autorizados de Telegram es inválida") from error
    if not parsed:
        raise RuntimeError("Telegram no tiene chats autorizados configurados")
    return parsed


def _stop_on_signal(_signum: int, _frame: Any) -> None:
    raise _StopRequested


def run_telegram_service(paths: AppPaths) -> int:
    """Run until terminated; intended for the per-user macOS LaunchAgent."""
    token = _keychain_secret(TOKEN_KEYCHAIN_SERVICE)
    if not token:
        raise RuntimeError("El token de Telegram no está configurado")
    allowed = _allowed_chat_ids(_keychain_secret(CHATS_KEYCHAIN_SERVICE))
    api_token = secrets.token_urlsafe(32)
    app = create_app(
        {
            **paths.as_flask_config(),
            "APP_PATHS": paths,
            "STARTUP_BACKUP": False,
            "API_TOKEN": api_token,
        }
    )
    server = make_server("127.0.0.1", 0, app, threaded=True)
    api_url = f"http://127.0.0.1:{server.server_port}/api/v1"
    server_thread = threading.Thread(
        target=server.serve_forever,
        name="telegram-api",
        daemon=True,
    )
    server_thread.start()
    previous_handlers: dict[signal.Signals, Any] = {}
    if threading.current_thread() is threading.main_thread():
        for handled_signal in (signal.SIGTERM, signal.SIGINT):
            previous_handlers[handled_signal] = signal.getsignal(handled_signal)
            signal.signal(handled_signal, _stop_on_signal)
    logger.info("Telegram service started for %s", BOT_ACCOUNT)
    offset = 0
    consecutive_errors = 0
    try:
        _telegram(
            token,
            "setMyCommands",
            {
                "commands": [
                    {"command": "menu", "description": "Abrir el menú principal"},
                    {"command": "report", "description": "Generar el reporte PDF mensual"},
                    {"command": "recent", "description": "Ver los últimos registros"},
                    {"command": "rules", "description": "Consultar reglas y ayuda"},
                ]
            },
        )
        while True:
            try:
                updates = _telegram(
                    token,
                    "getUpdates",
                    {
                        "offset": offset,
                        "timeout": TELEGRAM_LONG_POLL_SECONDS,
                        "allowed_updates": ["message", "callback_query"],
                    },
                )
                if not isinstance(updates, list):
                    raise TelegramProtocolError("getUpdates", retryable=True)
                consecutive_errors = 0
                for update in updates:
                    if not isinstance(update, dict):
                        logger.warning("Ignored malformed Telegram update")
                        continue
                    try:
                        update_id = int(update["update_id"])
                    except (KeyError, TypeError, ValueError):
                        logger.warning("Ignored Telegram update without a valid id")
                        continue
                    if update_id < offset:
                        continue
                    # Advance before dispatch. A handler may already have produced a
                    # side effect when a later request fails, so replaying it could
                    # duplicate messages or imports.
                    offset = update_id + 1
                    try:
                        if isinstance(update.get("message"), dict):
                            _handle(token, allowed, update["message"], api_url, api_token)
                        elif isinstance(update.get("callback_query"), dict):
                            _handle_callback(
                                token,
                                allowed,
                                update["callback_query"],
                                api_url,
                                api_token,
                            )
                    except (
                        KeyError,
                        OSError,
                        RuntimeError,
                        TypeError,
                        ValueError,
                        urllib.error.URLError,
                    ) as error:
                        # Never include exception text: urllib errors can contain a
                        # bot-token URL, and local errors can contain private paths.
                        logger.error("Telegram update failed (%s)", type(error).__name__)
            except (
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
                urllib.error.URLError,
            ) as error:
                consecutive_errors += 1
                logger.error("Telegram polling error (%s)", type(error).__name__)
                time.sleep(_retry_delay(min(consecutive_errors - 1, 6)))
    except _StopRequested:
        logger.info("Telegram service stopping")
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=5)
        for handled_signal, previous in previous_handlers.items():
            signal.signal(handled_signal, previous)
    return 0
