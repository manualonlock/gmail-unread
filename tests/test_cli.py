import pytest

from gmail_unread import cli, config, keychain


def test_fetch_account_raises_when_no_token(monkeypatch):
    # no token stored for this email (test SQLite store is empty)
    with pytest.raises(RuntimeError) as exc:
        cli._fetch_account("missing@x", "/creds.json")
    assert "auth add missing@x" in str(exc.value)


def test_fetch_account_uses_stored_token(monkeypatch):
    keychain.store("a@x", {
        "token": "t", "refresh_token": "rt",
        "token_uri": "u", "client_id": "c", "client_secret": "s",
        "scopes": ["scope"],
    })

    fake_creds = object()
    monkeypatch.setattr(cli.auth, "blob_to_credentials", lambda blob: fake_creds)
    monkeypatch.setattr(cli.auth, "ensure_fresh", lambda creds: (creds, False))
    monkeypatch.setattr(cli.gmail, "build_service", lambda creds: "service")
    monkeypatch.setattr(
        cli.gmail,
        "list_unread",
        lambda service, after=None: {"unread_count": 0, "messages": []},
    )

    result = cli._fetch_account("a@x", "/creds.json")
    assert result == {"unread_count": 0, "messages": []}


def test_fetch_account_persists_refreshed_token(monkeypatch):
    keychain.store("a@x", {
        "token": "t", "refresh_token": "rt",
        "token_uri": "u", "client_id": "c", "client_secret": "s",
        "scopes": ["scope"],
    })
    monkeypatch.setattr(cli.auth, "blob_to_credentials", lambda blob: "creds")
    monkeypatch.setattr(cli.auth, "ensure_fresh", lambda creds: (creds, True))
    monkeypatch.setattr(cli.auth, "credentials_to_blob",
                        lambda creds: {"refresh_token": "NEW"})
    monkeypatch.setattr(cli.gmail, "build_service", lambda creds: "service")
    monkeypatch.setattr(
        cli.gmail,
        "list_unread",
        lambda service, after=None: {"unread_count": 0, "messages": []},
    )

    cli._fetch_account("a@x", "/creds.json")
    assert keychain.load("a@x") == {"refresh_token": "NEW"}


def test_main_routes_fetch(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        cli,
        "_run_fetch",
        lambda emails, as_json, since=None: captured.update(
            emails=emails, json=as_json, since=since
        ) or 0,
    )
    rc = cli.main(["--json", "a@x", "b@x"])
    assert rc == 0
    assert captured == {
        "emails": ["a@x", "b@x"],
        "json": True,
        "since": None,
    }


def test_main_parses_since_timestamp(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        cli,
        "_run_fetch",
        lambda emails, as_json, since=None: captured.update(since=since) or 0,
    )

    rc = cli.main(["--since", "2026-06-01T12:00:00+02:00"])

    assert rc == 0
    assert captured["since"] == 1780308000


@pytest.mark.parametrize(
    ("value", "seconds"),
    [
        ("30m", 30 * 60),
        ("6h", 6 * 60 * 60),
        ("7d", 7 * 24 * 60 * 60),
    ],
)
def test_parse_since_accepts_relative_duration(monkeypatch, value, seconds):
    monkeypatch.setattr(cli.time, "time", lambda: 2_000_000_000)
    assert cli._parse_since(value) == 2_000_000_000 - seconds


def test_parse_since_rejects_invalid_value():
    with pytest.raises(SystemExit):
        cli.main(["--since", "last Tuesday"])


def test_auth_add_runs_flow_and_stores(monkeypatch, tmp_path):
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr(cli.config, "CONFIG_PATH", cfg_path)
    config.set_credentials_path("/creds.json", cfg_path)

    monkeypatch.setattr(cli.auth, "run_oauth_flow", lambda path: "CREDS")
    monkeypatch.setattr(cli.auth, "credentials_to_blob",
                        lambda creds: {"refresh_token": "rt"})

    rc = cli.main(["auth", "add", "a@x"])
    assert rc == 0
    assert keychain.load("a@x") == {"refresh_token": "rt"}
    assert "a@x" in config.load_config(cfg_path)["accounts"]


def test_auth_remove(monkeypatch, tmp_path):
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr(cli.config, "CONFIG_PATH", cfg_path)
    config.add_account("a@x", cfg_path)
    keychain.store("a@x", {"refresh_token": "rt"})

    rc = cli.main(["auth", "remove", "a@x"])
    assert rc == 0
    assert keychain.load("a@x") is None
    assert "a@x" not in config.load_config(cfg_path)["accounts"]


def test_auth_add_with_credentials_flag_saves_path(monkeypatch, tmp_path):
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr(cli.config, "CONFIG_PATH", cfg_path)
    monkeypatch.setattr(cli.auth, "run_oauth_flow", lambda path: "CREDS")
    monkeypatch.setattr(cli.auth, "credentials_to_blob", lambda creds: {"refresh_token": "rt"})

    rc = cli.main(["auth", "add", "a@x", "--credentials", "/my/creds.json"])
    assert rc == 0
    assert config.load_config(cfg_path)["credentials_path"] == "/my/creds.json"
