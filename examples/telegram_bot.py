"""Telegram adapter example for Foto Logger's authenticated local API.

Requires: python -m pip install requests
"""

from __future__ import annotations

import os
import time

import requests

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
API_URL = os.environ.get("FOTO_LOGGER_API_URL", "http://127.0.0.1:5000/api/v1").rstrip("/")
API_TOKEN = os.environ["FOTO_LOGGER_API_TOKEN"]
ALLOWED_CHAT_IDS = {
    int(value.strip())
    for value in os.environ["TELEGRAM_ALLOWED_CHAT_IDS"].split(",")
    if value.strip()
}
TELEGRAM_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
TELEGRAM_FILE_URL = f"https://api.telegram.org/file/bot{BOT_TOKEN}"
API_HEADERS = {"Authorization": f"Bearer {API_TOKEN}"}


def telegram(method: str, **payload):
    response = requests.post(f"{TELEGRAM_URL}/{method}", json=payload, timeout=35)
    response.raise_for_status()
    return response.json()["result"]


def send(chat_id: int, text: str) -> None:
    telegram("sendMessage", chat_id=chat_id, text=text)


def recent(chat_id: int) -> None:
    response = requests.get(
        f"{API_URL}/media", headers=API_HEADERS, params={"limit": 5}, timeout=20
    )
    response.raise_for_status()
    items = response.json()["items"]
    if not items:
        send(chat_id, "La galería está vacía.")
        return
    lines = [f"{item['code']} · {item['name']} · {item['captured_at']}" for item in items]
    send(chat_id, "Últimos registros:\n" + "\n".join(lines))


def import_photo(chat_id: int, message: dict) -> None:
    photo = message["photo"][-1]
    file_info = telegram("getFile", file_id=photo["file_id"])
    file_path = file_info["file_path"]
    downloaded = requests.get(f"{TELEGRAM_FILE_URL}/{file_path}", timeout=60)
    downloaded.raise_for_status()
    filename = file_path.rsplit("/", 1)[-1]
    response = requests.post(
        f"{API_URL}/media",
        headers=API_HEADERS,
        files={"file": (filename, downloaded.content, "image/jpeg")},
        timeout=180,
    )
    response.raise_for_status()
    item = response.json()["items"][0]
    send(chat_id, f"Importada: {item['media']['code']}")


def handle(message: dict) -> None:
    chat_id = int(message["chat"]["id"])
    if chat_id not in ALLOWED_CHAT_IDS:
        return
    text = message.get("text", "")
    if text.startswith("/start"):
        send(chat_id, "Foto Logger conectado. Usa /recent o envía una foto.")
    elif text.startswith("/recent"):
        recent(chat_id)
    elif message.get("photo"):
        import_photo(chat_id, message)


def main() -> None:
    offset = 0
    while True:
        try:
            updates = telegram("getUpdates", offset=offset, timeout=25, allowed_updates=["message"])
            for update in updates:
                offset = update["update_id"] + 1
                if "message" in update:
                    handle(update["message"])
        except (requests.RequestException, KeyError, ValueError) as error:
            print(f"Error temporal: {error}", flush=True)
            time.sleep(3)


if __name__ == "__main__":
    main()
