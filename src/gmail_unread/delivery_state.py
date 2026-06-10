"""Track delivered Gmail message IDs in a small SQLite database."""
import sqlite3
import time
from pathlib import Path

DATABASE_PATH = Path(".gmail-unread") / "delivery-state.sqlite3"


def _resolve(path) -> Path:
    return Path(path) if path is not None else Path.cwd() / DATABASE_PATH


def _connect(path=None) -> sqlite3.Connection:
    database_path = _resolve(path)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS delivered_messages (
            account TEXT NOT NULL,
            message_id TEXT NOT NULL,
            delivered_at INTEGER NOT NULL,
            PRIMARY KEY (account, message_id)
        )
        """
    )
    return connection


def mark_delivered(
    account: str,
    message_ids: list[str],
    path=None,
    delivered_at: int | None = None,
) -> int:
    timestamp = int(time.time()) if delivered_at is None else delivered_at
    rows = [(account, message_id, timestamp) for message_id in message_ids]
    with _connect(path) as connection:
        before = connection.total_changes
        connection.executemany(
            """
            INSERT INTO delivered_messages (account, message_id, delivered_at)
            VALUES (?, ?, ?)
            ON CONFLICT(account, message_id)
            DO UPDATE SET delivered_at = excluded.delivered_at
            """,
            rows,
        )
        return connection.total_changes - before


def delivered_ids(account: str, message_ids: list[str], path=None) -> set[str]:
    if not message_ids:
        return set()
    placeholders = ", ".join("?" for _ in message_ids)
    with _connect(path) as connection:
        rows = connection.execute(
            f"""
            SELECT message_id
            FROM delivered_messages
            WHERE account = ? AND message_id IN ({placeholders})
            """,
            [account, *message_ids],
        )
        return {row[0] for row in rows}


def filter_results(payload: dict, path=None) -> dict:
    filtered = {"accounts": {}, "errors": payload.get("errors", {})}
    for account, data in payload.get("accounts", {}).items():
        messages = data.get("messages", [])
        seen = delivered_ids(
            account,
            [message["id"] for message in messages if message.get("id")],
            path,
        )
        remaining = [
            message for message in messages if message.get("id") not in seen
        ]
        account_data = dict(data)
        account_data["messages"] = remaining
        account_data["unread_count"] = len(remaining)
        filtered["accounts"][account] = account_data
    return filtered


def vacuum(
    older_than_seconds: int = 7 * 24 * 60 * 60,
    path=None,
    now: int | None = None,
) -> int:
    current_time = int(time.time()) if now is None else now
    cutoff = current_time - older_than_seconds
    with _connect(path) as connection:
        cursor = connection.execute(
            "DELETE FROM delivered_messages WHERE delivered_at < ?",
            (cutoff,),
        )
        return cursor.rowcount
