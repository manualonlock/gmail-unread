import pytest


@pytest.fixture(autouse=True)
def isolated_secret_store(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "GMAIL_UNREAD_SECRETS_DB",
        str(tmp_path / "secrets.sqlite3"),
    )
