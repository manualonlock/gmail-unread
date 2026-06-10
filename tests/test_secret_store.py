from gmail_unread import secret_store


def test_store_load_delete_secret(tmp_path):
    database = tmp_path / "secrets.sqlite3"

    assert secret_store.load("namespace", "name", database) is None
    secret_store.store("namespace", "name", "secret", database)
    assert secret_store.load("namespace", "name", database) == "secret"

    secret_store.delete("namespace", "name", database)
    assert secret_store.load("namespace", "name", database) is None


def test_environment_override_is_used(monkeypatch, tmp_path):
    database = tmp_path / "custom.sqlite3"
    monkeypatch.setenv(secret_store.DATABASE_ENV, str(database))

    secret_store.store("namespace", "name", "secret")

    assert database.exists()
    assert secret_store.load("namespace", "name") == "secret"
