import io
import json

from gmail_unread import telegram, telegram_cli


def test_token_set_verifies_then_stores(monkeypatch, capsys):
    captured = {}
    monkeypatch.setattr(
        telegram_cli.getpass, "getpass", lambda prompt: "secret"
    )
    monkeypatch.setattr(
        telegram_cli.telegram,
        "get_me",
        lambda token: captured.update(verified=token) or {"id": 1},
    )

    result = telegram_cli.main(["token", "set"])

    assert result == 0
    assert captured == {"verified": "secret"}
    assert telegram.load_token() == "secret"
    assert "verified" in capsys.readouterr().out


def test_chat_set_writes_config(tmp_path):
    path = tmp_path / "telegram.json"

    result = telegram_cli.main(
        ["--config", str(path), "chat", "set", "123"]
    )

    assert result == 0
    assert telegram.load_config(path) == {"chat_id": "123"}


def test_chats_prints_json(monkeypatch, capsys):
    telegram.store_token("secret")
    monkeypatch.setattr(
        telegram_cli.telegram,
        "get_chats",
        lambda token: [{"id": "123", "type": "private", "title": "Ada"}],
    )

    result = telegram_cli.main(["chats"])

    assert result == 0
    assert json.loads(capsys.readouterr().out)["chats"][0]["id"] == "123"


def test_send_reports_successes_and_failures(
    monkeypatch, capsys, tmp_path
):
    telegram.store_token("secret")
    config_path = tmp_path / "telegram.json"
    telegram.set_chat_id("123", config_path)
    payload = {
        "notifications": [
            {"account": "a@x", "message_id": "m1", "text": "first"},
            {"account": "a@x", "message_id": "m2", "text": ""},
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    monkeypatch.setattr(
        telegram_cli.telegram,
        "send_message",
        lambda token, chat_id, text: (
            {"message_id": 42}
            if text
            else (_ for _ in ()).throw(ValueError("empty"))
        ),
    )

    result = telegram_cli.main(
        ["--config", str(config_path), "send"]
    )

    output = json.loads(capsys.readouterr().out)
    assert result == 1
    assert output["sent"] == [
        {
            "account": "a@x",
            "message_id": "m1",
            "telegram_message_id": 42,
        }
    ]
    assert output["failed"] == [
        {"account": "a@x", "message_id": "m2", "error": "empty"}
    ]


def test_send_requires_notifications_array(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("{}"))

    result = telegram_cli.main(["send"])

    assert result == 1
    assert "notifications" in capsys.readouterr().err
