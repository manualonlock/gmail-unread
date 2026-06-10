"""Store/load/delete per-account OAuth token blobs in SQLite."""
import json

from . import secret_store

NAMESPACE = "gmail-oauth"


def store(email: str, blob: dict) -> None:
    secret_store.store(NAMESPACE, email, json.dumps(blob))


def load(email: str) -> dict | None:
    raw = secret_store.load(NAMESPACE, email)
    if raw is None:
        return None
    return json.loads(raw)


def delete(email: str) -> None:
    secret_store.delete(NAMESPACE, email)
