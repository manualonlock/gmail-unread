import json

from gmail_unread import codex_automation_cli


def _report(failed=None):
    return {
        "dry_run": True,
        "fetched": {"accounts": {"a@x": 1}, "errors": {}},
        "codex": {"invoked": True, "candidate_messages": 1},
        "telegram_text": "",
        "selected": [],
        "skipped": [],
        "sent": [],
        "failed": failed or [],
        "marked_delivered": 0,
    }


def test_cli_passes_options_and_prints_json(monkeypatch, capsys):
    captured = {}
    monkeypatch.setattr(
        codex_automation_cli.codex_automation,
        "run_once",
        lambda **kwargs: captured.update(kwargs) or _report(),
    )

    result = codex_automation_cli.main([
        "--max-messages",
        "3",
        "--dry-run",
        "--telegram-config",
        "telegram.json",
        "--database",
        "state.sqlite3",
        "--codex-path",
        "/bin/codex",
        "--codex-model",
        "gpt-test",
        "--codex-timeout",
        "9",
        "a@x",
    ])

    assert result == 0
    assert captured == {
        "emails": ["a@x"],
        "since": None,
        "max_messages": 3,
        "dry_run": True,
        "telegram_config": "telegram.json",
        "delivery_database": "state.sqlite3",
        "codex_path": "/bin/codex",
        "codex_model": "gpt-test",
        "codex_timeout": 9,
    }
    assert json.loads(capsys.readouterr().out)["codex"]["invoked"] is True


def test_cli_returns_failure_when_any_send_fails(monkeypatch, capsys):
    monkeypatch.setattr(
        codex_automation_cli.codex_automation,
        "run_once",
        lambda **kwargs: _report(failed=[{"message_id": "m1"}]),
    )

    result = codex_automation_cli.main([])

    assert result == 1
    assert json.loads(capsys.readouterr().out)["failed"] == [
        {"message_id": "m1"}
    ]
