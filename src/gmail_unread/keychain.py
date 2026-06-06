"""Store/load/delete per-account token blobs in the OS keyring (macOS Keychain)."""
import json

import keyring
from keyring.errors import PasswordDeleteError

SERVICE = "gmail-unread"


def store(email: str, blob: dict) -> None:
    keyring.set_password(SERVICE, email, json.dumps(blob))


def load(email: str) -> dict | None:
    raw = keyring.get_password(SERVICE, email)
    if raw is None:
        return None
    return json.loads(raw)


def delete(email: str) -> None:
    try:
        keyring.delete_password(SERVICE, email)
    except PasswordDeleteError:
        pass
