from gmail_unread import keychain


def test_load_missing_returns_none():
    assert keychain.load("nobody@x") is None


def test_store_then_load_roundtrip():
    blob = {"refresh_token": "rt", "client_id": "cid"}
    keychain.store("a@x", blob)
    assert keychain.load("a@x") == blob


def test_delete_removes_entry():
    keychain.store("a@x", {"refresh_token": "rt"})
    keychain.delete("a@x")
    assert keychain.load("a@x") is None


def test_delete_missing_is_silent():
    keychain.delete("ghost@x")  # must not raise
