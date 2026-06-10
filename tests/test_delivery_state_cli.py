import io
import json

import pytest

from gmail_unread import delivery_state, delivery_state_cli


def test_filter_command_reads_and_writes_json(monkeypatch, capsys, tmp_path):
    path = tmp_path / "state.sqlite3"
    delivery_state.mark_delivered("a@x", ["m1"], path)
    payload = {
        "accounts": {
            "a@x": {
                "unread_count": 2,
                "messages": [{"id": "m1"}, {"id": "m2"}],
            }
        },
        "errors": {},
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))

    result = delivery_state_cli.main(
        ["--database", str(path), "filter"]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert output["accounts"]["a@x"]["messages"] == [{"id": "m2"}]


def test_mark_command_records_multiple_ids(capsys, tmp_path):
    path = tmp_path / "state.sqlite3"

    result = delivery_state_cli.main(
        ["--database", str(path), "mark", "a@x", "m1", "m2"]
    )

    assert result == 0
    assert delivery_state.delivered_ids("a@x", ["m1", "m2"], path) == {
        "m1",
        "m2",
    }
    assert "Marked 2 message(s)" in capsys.readouterr().out


def test_vacuum_command_uses_seven_day_default(monkeypatch, tmp_path):
    captured = {}
    monkeypatch.setattr(
        delivery_state_cli.delivery_state,
        "vacuum",
        lambda older_than, path: captured.update(
            older_than=older_than, path=path
        ) or 0,
    )
    path = tmp_path / "state.sqlite3"

    result = delivery_state_cli.main(
        ["--database", str(path), "vacuum"]
    )

    assert result == 0
    assert captured == {
        "older_than": 7 * 24 * 60 * 60,
        "path": str(path),
    }


def test_duration_parser_accepts_supported_units():
    assert delivery_state_cli._parse_duration("30m") == 1_800
    assert delivery_state_cli._parse_duration("6h") == 21_600
    assert delivery_state_cli._parse_duration("7d") == 604_800


def test_duration_parser_rejects_zero():
    with pytest.raises(Exception):
        delivery_state_cli._parse_duration("0d")
