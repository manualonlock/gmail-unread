# gmail-unread — Current Design

**Date:** 2026-06-10
**Status:** Implemented, with Gmail-to-Telegram automation

## Summary

`gmail-unread` is a Python CLI toolkit for reading unread Gmail inbox messages
across multiple accounts and delivering important unread items to Telegram.
Authentication uses the Gmail API over OAuth2. Per-account refresh tokens and
the Telegram bot token are stored in a project-local, git-ignored SQLite
secret store. Git-ignored local files also hold config such as the Telegram
chat ID and delivery-state database.

The project has five user-facing commands:

```text
gmail-unread          # fetch unread Gmail metadata/snippets
delivery-state        # filter, mark, and vacuum delivered Gmail IDs
telegram-send         # configure/test/send Telegram bot messages
gmail-unread-agent    # fetch, dedupe, triage, send, and mark in one run
gmail-unread-codex-agent  # Codex CLI-selected Telegram digest
```

## Gmail Fetching

`gmail-unread` reads Gmail with the read-only scope
`https://www.googleapis.com/auth/gmail.readonly`. It never modifies the
mailbox. Fetching uses the query `in:inbox is:unread`, capped at the newest 50
messages per account. `--since` can add a Gmail `after:<epoch>` filter from a
relative duration such as `30m`, `6h`, or `7d`, or from an ISO date/timestamp.

Returned message data is intentionally small:

```json
{
  "id": "gmail-message-id",
  "from": "Sender <sender@example.com>",
  "subject": "Subject",
  "date": "Date header",
  "snippet": "Gmail snippet"
}
```

Message bodies and attachments remain out of scope.

## Local State

- Gmail account index and the OAuth client JSON path live at
  `~/.config/gmail-unread/config.json`.
- Gmail refresh tokens and the Telegram bot token live at
  `.gmail-unread/secrets.sqlite3` by default. The path can be overridden with
  `GMAIL_UNREAD_SECRETS_DB`.
- Telegram destination chat ID lives at `.gmail-unread/telegram.json` by
  default.
- Delivery state lives at `.gmail-unread/delivery-state.sqlite3` by default
  and stores only `(account, message_id, delivered_at)`.

The `.gmail-unread/` directory, OAuth client JSON, token files, caches, and
virtualenv are git-ignored.

## Modules

- `config.py` — read/write the account index and OAuth client path.
- `secret_store.py` — SQLite storage for OAuth and Telegram secrets.
- `keychain.py` — compatibility wrapper for Gmail OAuth token blobs.
- `auth.py` — run the OAuth installed-app flow, serialize credentials, and
  refresh expired access tokens.
- `gmail.py` — build the Gmail service, list unread IDs, batch-fetch metadata,
  and parse headers/snippets.
- `output.py` — render Gmail fetch results as pretty text or JSON.
- `cli.py` — `gmail-unread` CLI, auth subcommands, concurrent account fetches,
  and `--since` parsing.
- `delivery_state.py` — SQLite delivery dedupe primitives.
- `delivery_state_cli.py` — `delivery-state filter|mark|vacuum`.
- `telegram.py` — Telegram Bot API client, token storage, chat config.
- `telegram_cli.py` — `telegram-send token|chat|chats|test|send`.
- `automation.py` — local triage/ranking, notification formatting, Telegram
  send orchestration, and delivery marking.
- `automation_cli.py` — `gmail-unread-agent` command-line wrapper.
- `codex_automation.py` — Codex CLI digest selection, Telegram digest sending,
  and delivery marking.
- `codex_automation_cli.py` — `gmail-unread-codex-agent` command-line wrapper.

## Automation Flow

`gmail-unread-agent` is the unattended path:

1. Fetch unread inbox metadata/snippets for all configured accounts, or the
   accounts passed on the command line.
2. Remove Gmail IDs already present in delivery state.
3. Classify each remaining message as `urgent`, `high`, `normal`, or `low`
   using deterministic rules over sender, subject, and snippet.
4. Skip messages below `--min-priority` (`normal` by default, so low-signal
   newsletters/promotions are left out unless requested).
5. Sort selected messages by priority while preserving Gmail order within the
   same priority.
6. Send one plain-text Telegram summary per selected Gmail message.
7. Mark only successfully sent Gmail IDs as delivered. Failed sends stay
   eligible for the next run.

The agent prints a JSON report containing fetched account counts, fetch errors,
planned notifications, skipped messages, Telegram successes/failures, and the
number of Gmail IDs marked delivered. `--dry-run` performs every step except
Telegram delivery and marking.

`gmail-unread-codex-agent` is the smarter unattended path for the daily digest.
It fetches and dedupes unread Gmail metadata locally, asks `codex exec` to
select only important/actionable messages and write one Telegram digest, sends
that digest, and marks only the selected Gmail IDs after a successful Telegram
send.

## Error Handling

- Missing Gmail token for one account records an account error; other accounts
  still run.
- If all requested accounts fail, the relevant command exits non-zero.
- Missing Telegram bot token or chat ID prevents sending and exits non-zero
  only when there are notifications to send.
- Telegram send failures are reported per message. Successful sends are still
  marked delivered; failed sends are not.
- Delivery-state vacuum defaults to seven days and can be overridden with
  `--older-than`.

## Testing

Tests cover config and SQLite secret round-trips, OAuth serialization/refresh,
Gmail parsing/listing, pretty/JSON output, delivery-state filtering/marking,
Telegram client/CLI behavior, and automation triage/send/mark behavior.

Run the suite with:

```bash
uv run pytest
```

## Explicit Non-Goals

- Reading full message bodies or attachments.
- Marking Gmail messages read, archiving, labeling, deleting, or sending mail.
- Browser-cookie based Gmail access.
- Reading full message bodies or attachments for Codex triage. The Codex digest
  path receives only Gmail metadata and snippets.
