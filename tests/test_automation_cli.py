import json

from gmail_unread import automation_cli


def _report(failed=None):
    return {
        "dry_run": True,
        "minimum_priority": "normal",
        "fetched": {"accounts": {"a@x": 1}, "errors": {}},
        "notifications": [],
        "skipped": [],
        "sent": [],
        "failed": failed or [],
        "marked_delivered": 0,
    }


def test_cli_passes_options_and_prints_json(monkeypatch, capsys):
    captured = {}
    monkeypatch.setattr(
        automation_cli.automation,
        "run_once",
        lambda **kwargs: captured.update(kwargs) or _report(),
    )

    result = automation_cli.main([
        "--min-priority",
        "high",
        "--max-messages",
        "2",
        "--dry-run",
        "--telegram-config",
        "telegram.json",
        "--database",
        "state.sqlite3",
        "a@x",
    ])

    assert result == 0
    assert captured == {
        "emails": ["a@x"],
        "since": None,
        "minimum_priority": "high",
        "max_messages": 2,
        "dry_run": True,
        "telegram_config": "telegram.json",
        "delivery_database": "state.sqlite3",
    }
    assert json.loads(capsys.readouterr().out)["dry_run"] is True


def test_cli_returns_failure_when_any_send_fails(monkeypatch, capsys):
    monkeypatch.setattr(
        automation_cli.automation,
        "run_once",
        lambda **kwargs: _report(failed=[{"message_id": "m1"}]),
    )

    result = automation_cli.main([])

    assert result == 1
    assert json.loads(capsys.readouterr().out)["failed"] == [
        {"message_id": "m1"}
    ]
