import io
import json
from urllib.error import HTTPError

import pytest

from gmail_unread import telegram


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def _response(payload):
    return _Response(json.dumps(payload).encode())


def test_token_roundtrip_uses_sqlite():
    assert telegram.load_token() is None
    telegram.store_token("secret-token")
    assert telegram.load_token() == "secret-token"
    telegram.delete_token()
    assert telegram.load_token() is None


def test_chat_config_roundtrip(tmp_path):
    path = tmp_path / "telegram.json"
    assert telegram.load_config(path) == {"chat_id": ""}
    telegram.set_chat_id("-100123", path)
    assert telegram.load_config(path) == {"chat_id": "-100123"}


def test_get_chats_extracts_unique_chat_details(monkeypatch):
    monkeypatch.setattr(
        telegram,
        "urlopen",
        lambda request, timeout: _response(
            {
                "ok": True,
                "result": [
                    {
                        "message": {
                            "chat": {
                                "id": 123,
                                "type": "private",
                                "first_name": "Ada",
                            }
                        }
                    },
                    {
                        "message": {
                            "chat": {
                                "id": 123,
                                "type": "private",
                                "first_name": "Ada",
                            }
                        }
                    },
                ],
            }
        ),
    )

    assert telegram.get_chats("token") == [
        {"id": "123", "type": "private", "title": "Ada"}
    ]


def test_send_message_posts_expected_payload(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["payload"] = json.loads(request.data)
        return _response(
            {"ok": True, "result": {"message_id": 42}}
        )

    monkeypatch.setattr(telegram, "urlopen", fake_urlopen)

    result = telegram.send_message("TOKEN", "123", "hello")

    assert captured["url"].endswith("/botTOKEN/sendMessage")
    assert captured["payload"] == {"chat_id": "123", "text": "hello"}
    assert result == {"message_id": 42}


def test_send_message_rejects_text_over_telegram_limit():
    with pytest.raises(ValueError, match="4096"):
        telegram.send_message("token", "123", "x" * 4097)


def test_request_surfaces_telegram_api_error(monkeypatch):
    error = HTTPError(
        "https://api.telegram.org",
        400,
        "Bad Request",
        {},
        _response({"ok": False, "description": "chat not found"}),
    )
    monkeypatch.setattr(
        telegram, "urlopen", lambda request, timeout: (_ for _ in ()).throw(error)
    )

    with pytest.raises(telegram.TelegramError, match="chat not found"):
        telegram.send_message("token", "123", "hello")
