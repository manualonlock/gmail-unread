from gmail_unread import automation, delivery_state, telegram


def _message(message_id, subject, snippet="", sender="sender@example.com"):
    return {
        "id": message_id,
        "from": sender,
        "subject": subject,
        "date": "Wed, 10 Jun 2026 09:00:00 +0000",
        "snippet": snippet,
    }


def test_build_notifications_skips_low_by_default_and_ranks_important():
    payload = {
        "accounts": {
            "a@x": {
                "messages": [
                    _message("m1", "Weekly newsletter", "unsubscribe"),
                    _message("m2", "Production is down", "urgent incident"),
                ],
            },
            "b@x": {
                "messages": [
                    _message("m3", "Invoice due today", "please pay"),
                ],
            },
        }
    }

    notifications, skipped = automation.build_notifications(payload)

    assert [item["message_id"] for item in notifications] == ["m2", "m3"]
    assert [item["priority"] for item in notifications] == ["urgent", "high"]
    assert skipped == [
        {
            "account": "a@x",
            "message_id": "m1",
            "priority": "low",
            "reason": "below minimum priority",
        }
    ]


def test_build_notifications_respects_max_messages():
    payload = {
        "accounts": {
            "a@x": {
                "messages": [
                    _message("m1", "Weekly newsletter", "unsubscribe"),
                    _message("m2", "Production is down", "urgent incident"),
                    _message("m3", "Action required", "approval needed"),
                ],
            }
        }
    }

    notifications, skipped = automation.build_notifications(
        payload,
        minimum_priority="low",
        max_messages=1,
    )

    assert [item["message_id"] for item in notifications] == ["m2"]
    assert {item["message_id"] for item in skipped} == {"m1", "m3"}
    assert {item["reason"] for item in skipped} == {"over max messages"}


def test_run_once_filters_sends_and_marks_only_success(
    monkeypatch, tmp_path
):
    database = tmp_path / "state.sqlite3"
    telegram_config = tmp_path / "telegram.json"
    delivery_state.mark_delivered("a@x", ["m1"], database)
    telegram.store_token("secret")
    telegram.set_chat_id("123", telegram_config)

    payload = {
        "accounts": {
            "a@x": {
                "unread_count": 3,
                "messages": [
                    _message("m1", "Production is down", "already sent"),
                    _message("m2", "Production is down", "new urgent issue"),
                    _message("m3", "Action required", "approval needed"),
                ],
            }
        },
        "errors": {},
    }
    monkeypatch.setattr(
        automation,
        "fetch_unread",
        lambda emails, since: payload,
    )

    def fake_send(token, chat_id, text):
        if "Subject: Action required" in text:
            raise telegram.TelegramError("send failed")
        return {"message_id": 42}

    monkeypatch.setattr(automation.telegram, "send_message", fake_send)

    report = automation.run_once(
        emails=["a@x"],
        since=123,
        telegram_config=str(telegram_config),
        delivery_database=str(database),
    )

    assert [item["message_id"] for item in report["notifications"]] == [
        "m2",
        "m3",
    ]
    assert report["sent"] == [
        {
            "account": "a@x",
            "message_id": "m2",
            "priority": "urgent",
            "telegram_message_id": 42,
        }
    ]
    assert report["failed"] == [
        {
            "account": "a@x",
            "message_id": "m3",
            "priority": "high",
            "error": "send failed",
        }
    ]
    assert report["marked_delivered"] == 1
    assert delivery_state.delivered_ids(
        "a@x", ["m1", "m2", "m3"], database
    ) == {"m1", "m2"}


def test_dry_run_does_not_require_telegram_setup(monkeypatch, tmp_path):
    monkeypatch.setattr(
        automation,
        "fetch_unread",
        lambda emails, since: {
            "accounts": {
                "a@x": {
                    "unread_count": 1,
                    "messages": [_message("m1", "Production is down")],
                }
            },
            "errors": {},
        },
    )

    report = automation.run_once(dry_run=True, delivery_database=str(tmp_path / "db.sqlite3"))

    assert report["dry_run"] is True
    assert report["sent"] == []
    assert report["marked_delivered"] == 0
