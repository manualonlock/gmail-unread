"""Codex-powered automation: triage unread Gmail and send a Telegram digest."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from . import automation, delivery_state, telegram

DEFAULT_CODEX_PATH = "/Applications/Codex.app/Contents/Resources/codex"
DEFAULT_CODEX_MODEL = "gpt-5.4-mini"
DEFAULT_CODEX_TIMEOUT = 180
RUNTIME_DIR = Path(".gmail-unread") / "codex"
DIGEST_LIMIT = 3900
FIELD_LIMIT = 220
SNIPPET_LIMIT = 700
SELECTED_PRIORITIES = ("urgent", "high", "normal")

TRIAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "telegram_text": {
            "type": "string",
            "description": "Plain-text Telegram digest. Empty if no messages matter.",
        },
        "selected": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "account": {"type": "string"},
                    "message_id": {"type": "string"},
                    "priority": {
                        "type": "string",
                        "enum": list(SELECTED_PRIORITIES),
                    },
                    "headline": {"type": "string"},
                    "reason": {"type": "string"},
                    "summary": {"type": "string"},
                },
                "required": [
                    "account",
                    "message_id",
                    "priority",
                    "headline",
                    "reason",
                    "summary",
                ],
                "additionalProperties": False,
            },
        },
        "skipped": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "account": {"type": "string"},
                    "message_id": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["account", "message_id", "reason"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["telegram_text", "selected", "skipped"],
    "additionalProperties": False,
}


def _runtime_dir() -> Path:
    path = Path.cwd() / RUNTIME_DIR
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def _clean_text(value: object, limit: int | None = None) -> str:
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if limit is not None and len(text) > limit:
        return text[: limit - 3].rstrip() + "..."
    return text


def _compact_payload(payload: dict) -> dict:
    accounts: dict[str, dict] = {}
    for account, data in payload.get("accounts", {}).items():
        messages = []
        for message in data.get("messages", []):
            message_id = automation._clean(message.get("id"))
            if not message_id:
                continue
            messages.append({
                "id": message_id,
                "from": automation._clean(message.get("from"), FIELD_LIMIT),
                "subject": automation._clean(
                    message.get("subject"), FIELD_LIMIT
                ),
                "date": automation._clean(message.get("date"), FIELD_LIMIT),
                "snippet": automation._clean(
                    message.get("snippet"), SNIPPET_LIMIT
                ),
            })
        accounts[account] = {"messages": messages}
    return {"accounts": accounts, "errors": payload.get("errors", {})}


def _message_lookup(payload: dict) -> dict[tuple[str, str], dict]:
    lookup = {}
    for account, data in payload.get("accounts", {}).items():
        for message in data.get("messages", []):
            message_id = automation._clean(message.get("id"))
            if message_id:
                lookup[(account, message_id)] = message
    return lookup


def _candidate_count(payload: dict) -> int:
    return sum(
        len(data.get("messages", []))
        for data in payload.get("accounts", {}).values()
    )


def _codex_prompt(max_messages: int | None = None) -> str:
    limit_text = (
        f" Select at most {max_messages} messages."
        if max_messages is not None
        else ""
    )
    return (
        "You are triaging unread Gmail inbox metadata for a private Telegram "
        "digest. The input JSON on stdin contains only unread, undelivered "
        "message metadata and snippets; do not assume access to full bodies. "
        "Do not run shell commands, read files, edit files, or use tools. "
        "Select only messages that genuinely deserve attention: urgent or "
        "time-sensitive items, personal messages, direct work/customer/client "
        "requests, security/account alerts, payments/invoices/contracts, "
        "travel/logistics, or anything clearly requiring action. Skip "
        "newsletters, marketing, promotions, shopping/price drops, social "
        "notifications, recommendations, routine digests, and generic product "
        "updates unless they contain a concrete urgent action. "
        f"{limit_text} Write one concise plain-text Telegram digest in "
        "`telegram_text` using short bullets grouped by priority when useful. "
        "Keep it under 3900 characters. Use only facts from the provided "
        "metadata/snippets. If nothing is important, return an empty selected "
        "array and an empty telegram_text string. Return strict JSON matching "
        "the provided schema."
    )


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def run_codex_triage(
    payload: dict,
    *,
    codex_path: str | None = None,
    codex_model: str = DEFAULT_CODEX_MODEL,
    codex_timeout: int = DEFAULT_CODEX_TIMEOUT,
    max_messages: int | None = None,
) -> dict:
    """Ask Codex CLI to choose important messages and write a digest."""
    codex = codex_path or os.environ.get("GMAIL_UNREAD_CODEX_PATH")
    codex = codex or os.environ.get("CODEX_CLI_PATH") or DEFAULT_CODEX_PATH
    input_json = json.dumps(_compact_payload(payload), ensure_ascii=False)

    with tempfile.TemporaryDirectory(
        prefix="run-", dir=_runtime_dir()
    ) as temp_dir:
        temp_path = Path(temp_dir)
        schema_path = temp_path / "triage.schema.json"
        output_path = temp_path / "triage.output.json"
        schema_path.write_text(json.dumps(TRIAGE_SCHEMA), encoding="utf-8")

        command = [
            codex,
            "--sandbox",
            "read-only",
            "--ask-for-approval",
            "never",
            "exec",
            "--ephemeral",
            "--color",
            "never",
            "--model",
            codex_model,
            "--output-schema",
            str(schema_path),
            "-o",
            str(output_path),
            _codex_prompt(max_messages),
        ]
        env = os.environ.copy()
        env.setdefault("HOME", str(Path.home()))
        env.setdefault("CODEX_HOME", str(Path.home() / ".codex"))

        try:
            result = subprocess.run(
                command,
                input=input_json,
                text=True,
                capture_output=True,
                timeout=codex_timeout,
                env=env,
                check=False,
            )
        except FileNotFoundError as exc:
            raise automation.AutomationError(
                f"Codex CLI not found: {codex}"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise automation.AutomationError(
                f"Codex triage timed out after {codex_timeout}s"
            ) from exc

        if result.returncode != 0:
            detail = _clean_text(result.stderr or result.stdout, 1200)
            raise automation.AutomationError(
                f"Codex triage failed with exit {result.returncode}: {detail}"
            )

        output = (
            output_path.read_text(encoding="utf-8")
            if output_path.exists()
            else result.stdout
        )
        try:
            return _extract_json(output)
        except (json.JSONDecodeError, TypeError) as exc:
            detail = _clean_text(output or result.stdout, 1200)
            raise automation.AutomationError(
                f"Codex triage returned invalid JSON: {detail}"
            ) from exc


def _fallback_digest(selected: list[dict]) -> str:
    lines = ["Gmail digest"]
    for item in selected:
        priority = item.get("priority", "normal").upper()
        headline = _clean_text(item.get("headline"), 120)
        summary = _clean_text(item.get("summary"), 240)
        lines.append(f"- {priority}: {headline}")
        if summary:
            lines.append(f"  {summary}")
    return _clean_text("\n".join(lines), DIGEST_LIMIT)


def sanitize_triage(
    triage: dict,
    payload: dict,
    max_messages: int | None = None,
) -> tuple[str, list[dict], list[dict]]:
    """Keep only Codex selections that match real filtered Gmail IDs."""
    lookup = _message_lookup(payload)
    selected: list[dict] = []
    skipped: list[dict] = []
    decided: set[tuple[str, str]] = set()

    for item in triage.get("selected", []):
        account = automation._clean(item.get("account"))
        message_id = automation._clean(item.get("message_id"))
        key = (account, message_id)
        if key not in lookup:
            continue
        if key in decided:
            continue
        priority = automation._clean(item.get("priority")).lower()
        if priority not in SELECTED_PRIORITIES:
            priority = "normal"
        selected.append({
            "account": account,
            "message_id": message_id,
            "priority": priority,
            "headline": _clean_text(item.get("headline"), 160),
            "reason": _clean_text(item.get("reason"), 240),
            "summary": _clean_text(item.get("summary"), 500),
        })
        decided.add(key)

    if max_messages is not None and len(selected) > max_messages:
        for item in selected[max_messages:]:
            skipped.append({
                "account": item["account"],
                "message_id": item["message_id"],
                "reason": "over max messages",
            })
            decided.add((item["account"], item["message_id"]))
        selected = selected[:max_messages]

    for item in triage.get("skipped", []):
        account = automation._clean(item.get("account"))
        message_id = automation._clean(item.get("message_id"))
        key = (account, message_id)
        if key in lookup and key not in decided:
            skipped.append({
                "account": account,
                "message_id": message_id,
                "reason": _clean_text(item.get("reason"), 240)
                or "skipped by Codex",
            })
            decided.add(key)

    for account, message_id in lookup:
        if (account, message_id) not in decided:
            skipped.append({
                "account": account,
                "message_id": message_id,
                "reason": "not selected by Codex",
            })

    digest = _clean_text(triage.get("telegram_text"), DIGEST_LIMIT)
    if selected and not digest:
        digest = _fallback_digest(selected)
    if not selected:
        digest = ""
    return digest, selected, skipped


def _send_digest(
    text: str,
    selected: list[dict],
    telegram_config: str | None = None,
) -> tuple[list[dict], list[dict]]:
    token = telegram.load_token()
    if not token:
        raise automation.AutomationError(
            "No bot token configured. Run: telegram-send token set"
        )
    chat_id = telegram.load_config(telegram_config).get("chat_id", "")
    if not chat_id:
        raise automation.AutomationError(
            "No destination configured. Run: telegram-send chat set CHAT_ID"
        )

    try:
        result = telegram.send_message(token, chat_id, text)
    except (ValueError, telegram.TelegramError) as exc:
        return [
            {
                "account": item["account"],
                "message_id": item["message_id"],
                "priority": item["priority"],
                "error": str(exc),
            }
            for item in selected
        ], []

    sent = [
        {
            "account": item["account"],
            "message_id": item["message_id"],
            "priority": item["priority"],
            "telegram_message_id": result["message_id"],
        }
        for item in selected
    ]
    return [], sent


def run_once(
    emails: list[str] | None = None,
    since: int | None = None,
    max_messages: int | None = None,
    dry_run: bool = False,
    telegram_config: str | None = None,
    delivery_database: str | None = None,
    codex_path: str | None = None,
    codex_model: str = DEFAULT_CODEX_MODEL,
    codex_timeout: int = DEFAULT_CODEX_TIMEOUT,
) -> dict:
    """Fetch, dedupe, ask Codex to triage, send a digest, and mark delivered."""
    fetched = automation.fetch_unread(emails, since)
    filtered = delivery_state.filter_results(fetched, delivery_database)
    candidate_count = _candidate_count(filtered)

    report = {
        "dry_run": dry_run,
        "fetched": {
            "accounts": {
                account: data.get("unread_count", 0)
                for account, data in filtered.get("accounts", {}).items()
            },
            "errors": filtered.get("errors", {}),
        },
        "codex": {
            "invoked": False,
            "model": codex_model,
            "candidate_messages": candidate_count,
        },
        "telegram_text": "",
        "selected": [],
        "skipped": [],
        "sent": [],
        "failed": [],
        "marked_delivered": 0,
    }

    if candidate_count == 0:
        return report

    triage = run_codex_triage(
        filtered,
        codex_path=codex_path,
        codex_model=codex_model,
        codex_timeout=codex_timeout,
        max_messages=max_messages,
    )
    telegram_text, selected, skipped = sanitize_triage(
        triage,
        filtered,
        max_messages=max_messages,
    )
    report["codex"]["invoked"] = True
    report["telegram_text"] = telegram_text
    report["selected"] = selected
    report["skipped"] = skipped

    if dry_run or not selected:
        return report

    failed, sent = _send_digest(telegram_text, selected, telegram_config)
    report["sent"] = sent
    report["failed"] = failed
    report["marked_delivered"] = automation.mark_sent(sent, delivery_database)
    return report
