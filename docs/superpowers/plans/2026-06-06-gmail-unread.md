# gmail-unread Current Implementation Plan

**Last updated:** 2026-06-10

This file replaces the original Gmail-only scaffold plan. The project now
includes Gmail fetching, delivery-state dedupe, Telegram delivery, and a
single automation agent that composes them.

## Implemented Commands

```text
gmail-unread          # auth + unread Gmail fetches
delivery-state        # delivered-ID filter/mark/vacuum
telegram-send         # Telegram bot setup and direct JSON sends
gmail-unread-agent    # unattended Gmail-to-Telegram automation
gmail-unread-codex-agent  # Codex CLI-selected daily Telegram digest
```

## Current Automation Goal

Run `gmail-unread-agent` on a schedule. Each run should:

1. Read the newest unread inbox messages for configured accounts.
2. Filter out Gmail IDs already delivered to Telegram.
3. Summarize remaining messages from sender, subject, date, and snippet.
4. Rank messages as `urgent`, `high`, `normal`, or `low`.
5. Skip low-signal messages by default.
6. Send selected summaries to Telegram.
7. Mark only successful Telegram deliveries in delivery state.
8. Leave failed sends eligible for a later retry.

## Operational Setup

One-time setup:

```bash
uv sync
uv run gmail-unread auth add you@gmail.com --credentials ~/gmail-unread-credentials.json
uv run telegram-send token set
uv run telegram-send chats
uv run telegram-send chat set CHAT_ID
uv run telegram-send test
```

Preview an automation run:

```bash
uv run gmail-unread-agent --since 30m --dry-run
```

Run for real:

```bash
uv run gmail-unread-agent --since 30m
```

Run the Codex-powered digest:

```bash
uv run gmail-unread-codex-agent --since 24h --dry-run
uv run gmail-unread-codex-agent --since 24h
```

Tune signal/noise:

```bash
uv run gmail-unread-agent --min-priority high --max-messages 5
uv run gmail-unread-agent --min-priority low
```

## Module Map

- `src/gmail_unread/cli.py` — account auth and Gmail unread fetch CLI.
- `src/gmail_unread/gmail.py` — Gmail API list + metadata batch fetch.
- `src/gmail_unread/delivery_state.py` — SQLite delivered-ID storage.
- `src/gmail_unread/telegram.py` — Telegram Bot API client/config.
- `src/gmail_unread/automation.py` — triage, summary formatting, sending, and
  delivery marking.
- `src/gmail_unread/automation_cli.py` — `gmail-unread-agent` CLI.
- `src/gmail_unread/codex_automation.py` — Codex CLI digest selection and
  sending.
- `src/gmail_unread/codex_automation_cli.py` — `gmail-unread-codex-agent` CLI.

## Verification

Focused automation tests:

```bash
uv run pytest tests/test_automation.py tests/test_automation_cli.py -v
```

Full suite:

```bash
uv run pytest
```

## Remaining Product Choices

These are intentionally left as future enhancements, not missing requirements
for the current automation:

- Add configurable keyword lists or sender allow/block rules for the
  deterministic agent.
