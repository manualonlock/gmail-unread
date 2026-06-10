"""Automation agent: triage unread Gmail and deliver Telegram summaries."""
from __future__ import annotations

import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from textwrap import shorten

from . import cli, config, delivery_state, telegram

PRIORITIES = ("low", "normal", "high", "urgent")
PRIORITY_RANK = {priority: rank for rank, priority in enumerate(PRIORITIES)}

URGENT_TERMS = (
    "urgent",
    "asap",
    "immediate",
    "immediately",
    "incident",
    "outage",
    "production",
    "prod",
    "down",
    "failed",
    "failure",
    "security alert",
    "breach",
    "password reset",
    "verification code",
)

HIGH_TERMS = (
    "action required",
    "deadline",
    "due today",
    "approval",
    "approve",
    "invoice",
    "payment",
    "contract",
    "customer",
    "client",
    "support",
    "reply needed",
    "important",
)

LOW_TERMS = (
    "newsletter",
    "digest",
    "roundup",
    "webinar",
    "promotion",
    "promotional",
    "sale",
    "discount",
    "unsubscribe",
    "marketing",
    "social notification",
)

PRIORITY_SCORES = {
    "urgent": 100,
    "high": 75,
    "normal": 50,
    "low": 10,
}

SUMMARY_LIMIT = 360
FIELD_LIMIT = 180


class AutomationError(RuntimeError):
    """The automation agent cannot continue because setup is incomplete."""


def _clean(value: object, limit: int | None = None) -> str:
    text = unescape(str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if limit is not None and len(text) > limit:
        return shorten(text, width=limit, placeholder="...")
    return text


def _contains_term(text: str, term: str) -> bool:
    if re.fullmatch(r"[a-z0-9_-]+", term):
        return re.search(rf"\b{re.escape(term)}\b", text) is not None
    return term in text


def _matching_terms(text: str, terms: tuple[str, ...]) -> list[str]:
    return [term for term in terms if _contains_term(text, term)]


def classify_message(message: dict) -> dict:
    """Return a deterministic priority assessment for a Gmail metadata item."""
    text = " ".join(
        _clean(message.get(key)).lower()
        for key in ("from", "subject", "snippet")
    )

    urgent = _matching_terms(text, URGENT_TERMS)
    high = _matching_terms(text, HIGH_TERMS)
    low = _matching_terms(text, LOW_TERMS)

    if urgent:
        priority = "urgent"
        reasons = [f"urgent keyword: {urgent[0]}"]
    elif high:
        priority = "high"
        reasons = [f"important keyword: {high[0]}"]
    elif low:
        priority = "low"
        reasons = [f"low-signal keyword: {low[0]}"]
    else:
        priority = "normal"
        reasons = ["unread inbox message"]

    return {
        "priority": priority,
        "score": PRIORITY_SCORES[priority],
        "reasons": reasons,
    }


def summarize_message(message: dict) -> str:
    """Build a compact summary from Gmail metadata and snippet text."""
    subject = _clean(message.get("subject"), FIELD_LIMIT)
    snippet = _clean(message.get("snippet"), SUMMARY_LIMIT)
    if subject and snippet:
        return _clean(f"{subject}: {snippet}", SUMMARY_LIMIT)
    if subject:
        return subject
    if snippet:
        return snippet
    return "(no subject or snippet)"


def format_notification(account: str, message: dict, triage: dict) -> str:
    """Render a single Telegram notification as plain text."""
    lines = [
        f"Gmail {triage['priority'].upper()}",
        f"Account: {account}",
    ]

    sender = _clean(message.get("from"), FIELD_LIMIT)
    subject = _clean(message.get("subject"), FIELD_LIMIT)
    date = _clean(message.get("date"), FIELD_LIMIT)
    if sender:
        lines.append(f"From: {sender}")
    if subject:
        lines.append(f"Subject: {subject}")
    if date:
        lines.append(f"Date: {date}")
    lines.append(f"Why: {', '.join(triage['reasons'])}")
    lines.append(f"Summary: {summarize_message(message)}")
    return "\n".join(lines)


def _is_at_least(priority: str, minimum: str) -> bool:
    return PRIORITY_RANK[priority] >= PRIORITY_RANK[minimum]


def build_notifications(
    payload: dict,
    minimum_priority: str = "normal",
    max_messages: int | None = None,
) -> tuple[list[dict], list[dict]]:
    """Turn filtered Gmail JSON into ranked Telegram notification payloads."""
    if minimum_priority not in PRIORITY_RANK:
        raise ValueError(f"unknown priority: {minimum_priority}")
    if max_messages is not None and max_messages < 1:
        raise ValueError("max_messages must be at least 1")

    candidates: list[tuple[tuple[int, int, int, int], dict]] = []
    skipped: list[dict] = []

    for account_index, (account, data) in enumerate(
        payload.get("accounts", {}).items()
    ):
        for message_index, message in enumerate(data.get("messages", [])):
            message_id = _clean(message.get("id"))
            if not message_id:
                skipped.append({
                    "account": account,
                    "message_id": "",
                    "priority": "low",
                    "reason": "missing message id",
                })
                continue

            triage = classify_message(message)
            if not _is_at_least(triage["priority"], minimum_priority):
                skipped.append({
                    "account": account,
                    "message_id": message_id,
                    "priority": triage["priority"],
                    "reason": "below minimum priority",
                })
                continue

            notification = {
                "account": account,
                "message_id": message_id,
                "priority": triage["priority"],
                "score": triage["score"],
                "reasons": triage["reasons"],
                "summary": summarize_message(message),
                "text": format_notification(account, message, triage),
            }
            sort_key = (
                -PRIORITY_RANK[triage["priority"]],
                -triage["score"],
                account_index,
                message_index,
            )
            candidates.append((sort_key, notification))

    ranked = [item for _, item in sorted(candidates, key=lambda item: item[0])]
    if max_messages is not None and len(ranked) > max_messages:
        for notification in ranked[max_messages:]:
            skipped.append({
                "account": notification["account"],
                "message_id": notification["message_id"],
                "priority": notification["priority"],
                "reason": "over max messages",
            })
        ranked = ranked[:max_messages]
    return ranked, skipped


def fetch_unread(emails: list[str] | None = None, since: int | None = None) -> dict:
    """Fetch unread messages for target accounts without printing CLI output."""
    cfg = config.load_config()
    targets = list(emails or cfg.get("accounts", []))
    if not targets:
        raise AutomationError(
            "No accounts configured. Add one: gmail-unread auth add <email>"
        )

    credentials_path = cfg.get("credentials_path", "")
    results: dict[str, dict] = {}
    errors: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            email: pool.submit(cli._fetch_account, email, credentials_path, since)
            for email in targets
        }
        for email in targets:
            try:
                results[email] = futures[email].result()
            except Exception as exc:  # one bad account never aborts the run
                errors[email] = str(exc)
    return {"accounts": results, "errors": errors}


def send_notifications(
    notifications: list[dict],
    telegram_config: str | None = None,
) -> tuple[list[dict], list[dict]]:
    """Send notifications to Telegram, returning separate successes/failures."""
    token = telegram.load_token()
    if not token:
        raise AutomationError(
            "No bot token configured. Run: telegram-send token set"
        )
    chat_id = telegram.load_config(telegram_config).get("chat_id", "")
    if not chat_id:
        raise AutomationError(
            "No destination configured. Run: telegram-send chat set CHAT_ID"
        )

    sent: list[dict] = []
    failed: list[dict] = []
    for notification in notifications:
        identity = {
            key: notification[key]
            for key in ("account", "message_id", "priority")
        }
        try:
            result = telegram.send_message(token, chat_id, notification["text"])
            sent.append({
                **identity,
                "telegram_message_id": result["message_id"],
            })
        except (KeyError, TypeError, ValueError, telegram.TelegramError) as exc:
            failed.append({**identity, "error": str(exc)})
    return sent, failed


def mark_sent(sent: list[dict], delivery_database: str | None = None) -> int:
    """Record successfully sent Gmail IDs in delivery state."""
    grouped: dict[str, list[str]] = defaultdict(list)
    for item in sent:
        account = item.get("account")
        message_id = item.get("message_id")
        if account and message_id:
            grouped[account].append(message_id)

    marked = 0
    for account, message_ids in grouped.items():
        marked += delivery_state.mark_delivered(
            account, message_ids, delivery_database
        )
    return marked


def run_once(
    emails: list[str] | None = None,
    since: int | None = None,
    minimum_priority: str = "normal",
    max_messages: int | None = None,
    dry_run: bool = False,
    telegram_config: str | None = None,
    delivery_database: str | None = None,
) -> dict:
    """Fetch, dedupe, triage, send, and mark delivered messages once."""
    fetched = fetch_unread(emails, since)
    filtered = delivery_state.filter_results(fetched, delivery_database)
    notifications, skipped = build_notifications(
        filtered,
        minimum_priority=minimum_priority,
        max_messages=max_messages,
    )

    report = {
        "dry_run": dry_run,
        "minimum_priority": minimum_priority,
        "fetched": {
            "accounts": {
                account: data.get("unread_count", 0)
                for account, data in filtered.get("accounts", {}).items()
            },
            "errors": filtered.get("errors", {}),
        },
        "notifications": notifications,
        "skipped": skipped,
        "sent": [],
        "failed": [],
        "marked_delivered": 0,
    }

    if dry_run or not notifications:
        return report

    sent, failed = send_notifications(notifications, telegram_config)
    report["sent"] = sent
    report["failed"] = failed
    report["marked_delivered"] = mark_sent(sent, delivery_database)
    return report
