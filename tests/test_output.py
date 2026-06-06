import json

from gmail_unread import output

RESULTS = {
    "a@x": {"unread_count": 1, "messages": [
        {"id": "m1", "from": "boss@x", "subject": "Hi", "date": "Mon", "snippet": "ping"}
    ]},
}
ERRORS = {"b@x": "no stored token; run: gmail-unread auth add b@x"}


def test_render_json_structure():
    out = json.loads(output.render_json(RESULTS, ERRORS))
    assert out["accounts"]["a@x"]["unread_count"] == 1
    assert out["accounts"]["a@x"]["messages"][0]["subject"] == "Hi"
    assert out["errors"]["b@x"].startswith("no stored token")


def test_render_pretty_includes_account_count_and_message():
    text = output.render_pretty(RESULTS, ERRORS)
    assert "a@x (1 unread)" in text
    assert "boss@x" in text and "Hi" in text
    assert "ping" in text


def test_render_pretty_shows_errors():
    text = output.render_pretty({}, ERRORS)
    assert "b@x" in text
    assert "ERROR" in text
