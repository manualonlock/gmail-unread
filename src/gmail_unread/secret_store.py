"""Project-local SQLite storage for OAuth and Telegram secrets."""
import os
import sqlite3
import time
from pathlib import Path

DATABASE_PATH = Path(".gmail-unread") / "secrets.sqlite3"
DATABASE_ENV = "GMAIL_UNREAD_SECRETS_DB"


def _resolve(path=None) -> Path:
    if path is not None:
        return Path(path)
    configured = os.environ.get(DATABASE_ENV)
    if configured:
        return Path(configured)
    return Path.cwd() / DATABASE_PATH


def _prepare_path(database_path: Path) -> None:
    database_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        database_path.parent.chmod(0o700)
    except OSError:
        pass
    if not database_path.exists():
        database_path.touch(mode=0o600)
    try:
        database_path.chmod(0o600)
    except OSError:
        pass


def _connect(path=None) -> sqlite3.Connection:
    database_path = _resolve(path)
    _prepare_path(database_path)
    connection = sqlite3.connect(database_path, timeout=30)
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS secrets (
            namespace TEXT NOT NULL,
            name TEXT NOT NULL,
            value TEXT NOT NULL,
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (namespace, name)
        )
        """
    )
    return connection


def store(namespace: str, name: str, value: str, path=None) -> None:
    with _connect(path) as connection:
        connection.execute(
            """
            INSERT INTO secrets (namespace, name, value, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(namespace, name)
            DO UPDATE SET value = excluded.value,
                          updated_at = excluded.updated_at
            """,
            (namespace, name, value, int(time.time())),
        )


def load(namespace: str, name: str, path=None) -> str | None:
    with _connect(path) as connection:
        row = connection.execute(
            """
            SELECT value
            FROM secrets
            WHERE namespace = ? AND name = ?
            """,
            (namespace, name),
        ).fetchone()
    return None if row is None else row[0]


def delete(namespace: str, name: str, path=None) -> None:
    with _connect(path) as connection:
        connection.execute(
            """
            DELETE FROM secrets
            WHERE namespace = ? AND name = ?
            """,
            (namespace, name),
        )
