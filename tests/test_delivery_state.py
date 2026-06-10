from gmail_unread import delivery_state


def test_mark_and_lookup_are_scoped_by_account(tmp_path):
    path = tmp_path / "state.sqlite3"
    delivery_state.mark_delivered(
        "work@x", ["m1", "m2"], path, delivered_at=1_000
    )

    assert delivery_state.delivered_ids("work@x", ["m1", "m3"], path) == {
        "m1"
    }
    assert delivery_state.delivered_ids("personal@x", ["m1"], path) == set()


def test_marking_same_message_again_updates_timestamp(tmp_path):
    path = tmp_path / "state.sqlite3"
    delivery_state.mark_delivered("a@x", ["m1"], path, delivered_at=100)
    delivery_state.mark_delivered("a@x", ["m1"], path, delivered_at=900)

    removed = delivery_state.vacuum(older_than_seconds=500, path=path, now=1_000)

    assert removed == 0
    assert delivery_state.delivered_ids("a@x", ["m1"], path) == {"m1"}


def test_filter_results_removes_delivered_messages(tmp_path):
    path = tmp_path / "state.sqlite3"
    delivery_state.mark_delivered("a@x", ["m1"], path, delivered_at=1_000)
    payload = {
        "accounts": {
            "a@x": {
                "unread_count": 2,
                "messages": [
                    {"id": "m1", "subject": "Already sent"},
                    {"id": "m2", "subject": "New"},
                ],
            },
            "b@x": {
                "unread_count": 1,
                "messages": [{"id": "m1", "subject": "Different account"}],
            },
        },
        "errors": {"c@x": "network error"},
    }

    filtered = delivery_state.filter_results(payload, path)

    assert filtered["accounts"]["a@x"]["unread_count"] == 1
    assert filtered["accounts"]["a@x"]["messages"] == [
        {"id": "m2", "subject": "New"}
    ]
    assert filtered["accounts"]["b@x"]["unread_count"] == 1
    assert filtered["errors"] == {"c@x": "network error"}


def test_vacuum_defaults_to_seven_days(tmp_path):
    path = tmp_path / "state.sqlite3"
    now = 1_000_000
    delivery_state.mark_delivered(
        "a@x",
        ["expired"],
        path,
        delivered_at=now - 7 * 24 * 60 * 60 - 1,
    )
    delivery_state.mark_delivered(
        "a@x",
        ["kept"],
        path,
        delivered_at=now - 7 * 24 * 60 * 60,
    )

    removed = delivery_state.vacuum(path=path, now=now)

    assert removed == 1
    assert delivery_state.delivered_ids(
        "a@x", ["expired", "kept"], path
    ) == {"kept"}
