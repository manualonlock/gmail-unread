"""Telegram Bot API client and local configuration."""
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from . import secret_store

TOKEN_NAMESPACE = "telegram"
TOKEN_USERNAME = "bot-token"
CONFIG_PATH = Path(".gmail-unread") / "telegram.json"
API_BASE = "https://api.telegram.org"
MAX_MESSAGE_LENGTH = 4096


class TelegramError(RuntimeError):
    """A Telegram request or configuration error."""


def _resolve_config(path) -> Path:
    return Path(path) if path is not None else Path.cwd() / CONFIG_PATH


def store_token(token: str) -> None:
    token = token.strip()
    if not token:
        raise ValueError("Telegram bot token cannot be empty")
    secret_store.store(TOKEN_NAMESPACE, TOKEN_USERNAME, token)


def load_token() -> str | None:
    return secret_store.load(TOKEN_NAMESPACE, TOKEN_USERNAME)


def delete_token() -> None:
    secret_store.delete(TOKEN_NAMESPACE, TOKEN_USERNAME)


def load_config(path=None) -> dict:
    config_path = _resolve_config(path)
    if not config_path.exists():
        return {"chat_id": ""}
    data = json.loads(config_path.read_text())
    return {"chat_id": str(data.get("chat_id", ""))}


def set_chat_id(chat_id: str, path=None) -> None:
    config_path = _resolve_config(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps({"chat_id": str(chat_id)}, indent=2))


def _request(token: str, method: str, payload: dict | None = None) -> object:
    body = json.dumps(payload or {}).encode()
    request = Request(
        f"{API_BASE}/bot{token}/{method}",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            result = json.load(response)
    except HTTPError as exc:
        try:
            detail = json.load(exc).get("description", str(exc))
        except (json.JSONDecodeError, AttributeError):
            detail = str(exc)
        raise TelegramError(detail) from exc
    except URLError as exc:
        raise TelegramError(f"Telegram network error: {exc.reason}") from exc
    if not result.get("ok"):
        raise TelegramError(result.get("description", "Telegram API error"))
    return result.get("result")


def get_me(token: str) -> dict:
    return _request(token, "getMe")


def get_chats(token: str) -> list[dict]:
    updates = _request(token, "getUpdates")
    chats = {}
    for update in updates:
        message = (
            update.get("message")
            or update.get("channel_post")
            or update.get("edited_message")
        )
        if not message or "chat" not in message:
            continue
        chat = message["chat"]
        chat_id = str(chat["id"])
        chats[chat_id] = {
            "id": chat_id,
            "type": chat.get("type", ""),
            "title": (
                chat.get("title")
                or " ".join(
                    part
                    for part in [chat.get("first_name"), chat.get("last_name")]
                    if part
                )
                or chat.get("username", "")
            ),
        }
    return list(chats.values())


def send_message(token: str, chat_id: str, text: str) -> dict:
    if not text:
        raise ValueError("Telegram message text cannot be empty")
    if len(text) > MAX_MESSAGE_LENGTH:
        raise ValueError(
            f"Telegram message exceeds {MAX_MESSAGE_LENGTH} characters"
        )
    return _request(token, "sendMessage", {"chat_id": chat_id, "text": text})
