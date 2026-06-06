from gmail_unread import config


def test_load_missing_returns_default(tmp_path):
    cfg = config.load_config(tmp_path / "config.json")
    assert cfg == {"credentials_path": "", "accounts": []}


def test_save_then_load_roundtrip(tmp_path):
    path = tmp_path / "sub" / "config.json"
    config.save_config({"credentials_path": "/c.json", "accounts": ["a@x"]}, path)
    assert config.load_config(path) == {"credentials_path": "/c.json", "accounts": ["a@x"]}


def test_add_account_is_idempotent(tmp_path):
    path = tmp_path / "config.json"
    config.add_account("a@x", path)
    config.add_account("a@x", path)
    config.add_account("b@x", path)
    assert config.load_config(path)["accounts"] == ["a@x", "b@x"]


def test_remove_account(tmp_path):
    path = tmp_path / "config.json"
    config.add_account("a@x", path)
    config.add_account("b@x", path)
    config.remove_account("a@x", path)
    assert config.load_config(path)["accounts"] == ["b@x"]


def test_set_credentials_path(tmp_path):
    path = tmp_path / "config.json"
    config.set_credentials_path("/creds.json", path)
    assert config.load_config(path)["credentials_path"] == "/creds.json"
