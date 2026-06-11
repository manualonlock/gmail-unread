import json
from types import SimpleNamespace

from gmail_unread import codex_automation, delivery_state, telegram


def _message(message_id, subject, snippet="", sender="sender@example.com"):
    return {
        "id": message_id,
        "from": sender,
        "subject": subject,
        "date": "Wed, 10 Jun 2026 09:00:00 +0000",
        "snippet": snippet,
    }


def test_run_codex_triage_invokes_cli_and_reads_output(monkeypatch):
    payload = {
        "accounts": {
            "a@x": {
                "messages": [_message("m1", "Invoice due today")],
            }
        },
        "errors": {},
    }
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["input"] = json.loads(kwargs["input"])
        output_path = command[command.index("-o") + 1]
        with open(output_path, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "telegram_text": "Gmail digest\n- Invoice due today",
                    "selected": [
                        {
                            "account": "a@x",
                            "message_id": "m1",
                            "priority": "high",
                            "headline": "Invoice due today",
                            "reason": "payment deadline",
                            "summary": "Invoice needs attention.",
                        }
                    ],
                    "skipped": [],
                },
                handle,
            )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(codex_automation.subprocess, "run", fake_run)

    result = codex_automation.run_codex_triage(
        payload,
        codex_path="/bin/codex",
        codex_model="gpt-test",
        max_messages=2,
    )

    assert captured["command"][:6] == [
        "/bin/codex",
        "--sandbox",
        "read-only",
        "--ask-for-approval",
        "never",
        "exec",
    ]
    assert "--output-schema" in captured["command"]
    assert "m1" in json.dumps(captured["input"])
    assert result["selected"][0]["message_id"] == "m1"


def test_run_once_sends_digest_and_marks_selected_only(monkeypatch, tmp_path):
    database = tmp_path / "state.sqlite3"
    telegram_config = tmp_path / "telegram.json"
    telegram.store_token("secret")
    telegram.set_chat_id("123", telegram_config)
    payload = {
        "accounts": {
            "a@x": {
                "unread_count": 2,
                "messages": [
                    _message("m1", "Invoice due today", "please pay"),
                    _message("m2", "Weekly newsletter", "unsubscribe"),
                ],
            }
        },
        "errors": {},
    }
    monkeypatch.setattr(
        codex_automation.automation,
        "fetch_unread",
        lambda emails, since: payload,
    )
    monkeypatch.setattr(
        codex_automation,
        "run_codex_triage",
        lambda *args, **kwargs: {
            "telegram_text": "Gmail digest\n- Invoice due today",
            "selected": [
                {
                    "account": "a@x",
                    "message_id": "m1",
                    "priority": "high",
                    "headline": "Invoice due today",
                    "reason": "payment deadline",
                    "summary": "Invoice needs attention.",
                }
            ],
            "skipped": [
                {
                    "account": "a@x",
                    "message_id": "m2",
                    "reason": "newsletter",
                }
            ],
        },
    )
    monkeypatch.setattr(
        codex_automation.telegram,
        "send_message",
        lambda token, chat_id, text: {"message_id": 42},
    )

    report = codex_automation.run_once(
        since=123,
        telegram_config=str(telegram_config),
        delivery_database=str(database),
    )

    assert report["codex"]["invoked"] is True
    assert report["selected"][0]["message_id"] == "m1"
    assert report["skipped"][0]["message_id"] == "m2"
    assert report["sent"] == [
        {
            "account": "a@x",
            "message_id": "m1",
            "priority": "high",
            "telegram_message_id": 42,
        }
    ]
    assert report["marked_delivered"] == 1
    assert delivery_state.delivered_ids(
        "a@x", ["m1", "m2"], database
    ) == {"m1"}


def test_run_once_skips_codex_when_no_candidate_messages(monkeypatch, tmp_path):
    monkeypatch.setattr(
        codex_automation.automation,
        "fetch_unread",
        lambda emails, since: {
            "accounts": {"a@x": {"unread_count": 0, "messages": []}},
            "errors": {},
        },
    )

    report = codex_automation.run_once(
        dry_run=True,
        delivery_database=str(tmp_path / "db.sqlite3"),
    )

    assert report["codex"]["invoked"] is False
    assert report["selected"] == []
    assert report["sent"] == []
