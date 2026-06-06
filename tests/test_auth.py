from unittest.mock import MagicMock

from gmail_unread import auth


def _blob():
    return {
        "token": "tok",
        "refresh_token": "rt",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": "cid",
        "client_secret": "secret",
        "scopes": ["https://www.googleapis.com/auth/gmail.readonly"],
    }


def test_blob_to_credentials_roundtrip():
    creds = auth.blob_to_credentials(_blob())
    assert auth.credentials_to_blob(creds) == _blob()


def test_ensure_fresh_skips_when_valid():
    creds = MagicMock()
    creds.valid = True
    out, refreshed = auth.ensure_fresh(creds)
    assert refreshed is False
    creds.refresh.assert_not_called()


def test_ensure_fresh_refreshes_when_expired():
    creds = MagicMock()
    creds.valid = False
    creds.expired = True
    creds.refresh_token = "rt"
    out, refreshed = auth.ensure_fresh(creds)
    assert refreshed is True
    creds.refresh.assert_called_once()


def test_ensure_fresh_no_refresh_token_is_noop():
    creds = MagicMock()
    creds.valid = False
    creds.expired = True
    creds.refresh_token = None
    out, refreshed = auth.ensure_fresh(creds)
    assert refreshed is False
    creds.refresh.assert_not_called()
