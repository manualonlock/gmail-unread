# gmail-unread

[![Tests](https://github.com/manualonlock/gmail-unread/actions/workflows/test.yml/badge.svg)](https://github.com/manualonlock/gmail-unread/actions/workflows/test.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)

Read unread Gmail **inbox** messages across multiple accounts, grouped by
account, and optionally triage/send the important ones to Telegram.

## One-time Google Cloud setup

1. Create a Google Cloud project.
2. Enable the **Gmail API**.
3. Create an OAuth client of type **Desktop app**.
4. Download the client JSON (e.g. to `~/gmail-unread-credentials.json`).

## Install

```bash
uv sync
```

## Authorize an account

```bash
# First account: tell it where the client JSON is (stored in config thereafter)
uv run gmail-unread auth add you@gmail.com --credentials ~/gmail-unread-credentials.json
# Additional accounts:
uv run gmail-unread auth add other@gmail.com
```

A browser window opens for Google consent (read-only scope). The refresh token
is stored in the git-ignored SQLite secret store at
`.gmail-unread/secrets.sqlite3`.

## Read unread

```bash
uv run gmail-unread                      # all configured accounts, pretty output
uv run gmail-unread you@gmail.com        # one account
uv run gmail-unread --json               # machine-readable JSON
uv run gmail-unread --since 30m          # received in the last 30 minutes
uv run gmail-unread --since 6h           # received in the last 6 hours
uv run gmail-unread --since 7d           # received in the last 7 days
uv run gmail-unread --since 2026-06-01   # received since local midnight
uv run gmail-unread --since 2026-06-01T14:30:00+02:00  # precise cutoff
```

## Manage accounts

```bash
uv run gmail-unread auth list
uv run gmail-unread auth remove you@gmail.com
```

## Track delivered messages

The separate `delivery-state` tool keeps Telegram delivery deduplication out of
the Gmail fetcher. It stores only account/message-ID pairs and delivery times.

Filter previously delivered messages from Gmail JSON:

```bash
uv run gmail-unread --since 30m --json \
  | uv run delivery-state filter
```

After a Telegram send succeeds, mark the sent message IDs:

```bash
uv run delivery-state mark you@gmail.com MESSAGE_ID [MESSAGE_ID ...]
```

Remove delivery records older than seven days:

```bash
uv run delivery-state vacuum
```

The retention period can be overridden when needed:

```bash
uv run delivery-state vacuum --older-than 14d
```

Delivery state lives at `.gmail-unread/delivery-state.sqlite3` in the project
directory and is git-ignored. Each command also accepts `--database PATH`
before the subcommand.

## Send Telegram notifications

Telegram delivery is a separate tool. The bot token is stored in the
git-ignored SQLite secret store at `.gmail-unread/secrets.sqlite3`, and the
destination chat ID is stored in `.gmail-unread/telegram.json`.

Store and verify the bot token:

```bash
uv run telegram-send token set
```

After sending a message such as `/start` to the bot in Telegram, discover the
available chat ID:

```bash
uv run telegram-send chats
```

Configure the destination and send a test:

```bash
uv run telegram-send chat set CHAT_ID
uv run telegram-send test
```

To send notifications, provide JSON on stdin:

```bash
uv run telegram-send send <<'JSON'
{
  "notifications": [
    {
      "account": "you@gmail.com",
      "message_id": "18f123",
      "text": "URGENT\nFrom: customer@example.com\nProduction login is failing."
    }
  ]
}
JSON
```

The command returns JSON containing separate `sent` and `failed` arrays.
Successfully sent Gmail IDs can then be passed to `delivery-state mark`. This
separation ensures a failed Telegram request is never marked as delivered.
Telegram text is sent as plain text and must be at most 4096 characters.

## Run the automation agent

The `gmail-unread-agent` command composes the Gmail fetcher, delivery-state
dedupe, local triage rules, Telegram delivery, and post-send marking.

Preview what would be sent:

```bash
uv run gmail-unread-agent --since 30m --dry-run
```

Send the selected notifications:

```bash
uv run gmail-unread-agent --since 30m
```

Run it continuously on macOS with launchd:

```bash
mkdir -p .gmail-unread/logs ~/Library/LaunchAgents
cp launchd/com.gmail-unread.agent.plist ~/Library/LaunchAgents/
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/com.gmail-unread.agent.plist
```

The included LaunchAgent uses the Codex digest agent described below.

Tune how much gets through:

```bash
uv run gmail-unread-agent --min-priority high --max-messages 5
uv run gmail-unread-agent --min-priority low   # include low-signal mail too
```

By default the agent:

- fetches unread inbox messages for all configured accounts, or only the
  account emails passed as positional arguments;
- removes messages already recorded in delivery state;
- ranks each remaining message as `urgent`, `high`, `normal`, or `low` from
  the sender, subject, and Gmail snippet;
- skips `low` messages unless `--min-priority low` is used;
- sends one plain-text Telegram summary per selected Gmail message;
- marks only successfully sent Gmail IDs as delivered.

The command prints a JSON report with `notifications`, `skipped`, `sent`,
`failed`, and `marked_delivered` sections. It also accepts `--database PATH`
and `--telegram-config PATH` overrides for automation jobs that run outside the
project directory.

## Run the Codex digest agent

The `gmail-unread-codex-agent` command keeps the same Gmail fetch,
delivery-state dedupe, Telegram delivery, and post-send marking, but delegates
message selection and digest writing to the local Codex CLI. It passes only
unread, undelivered Gmail metadata/snippets to Codex and expects structured JSON
back. Codex returns one Telegram-ready digest plus the Gmail IDs it selected,
so the script can mark only successfully sent messages as delivered.

Preview the daily digest without sending:

```bash
uv run gmail-unread-codex-agent --since 24h --dry-run
```

Send the selected digest:

```bash
uv run gmail-unread-codex-agent --since 24h
```

The included LaunchAgent uses the Codex digest agent by default. It runs daily
at 10:00 local time with `--since 24h` and writes logs to
`.gmail-unread/logs/agent.out.log` and `.gmail-unread/logs/agent.err.log`.

## Notes

- Scope is read-only (`gmail.readonly`); the tool never modifies your mailbox.
- "Unread" means `in:inbox is:unread`, capped at the 50 newest per account.
- `--since` accepts relative durations using `m` (minutes), `h` (hours), or
  `d` (days), as well as an ISO date or timestamp. Dates and timestamps without
  an explicit offset use the computer's local timezone.
- Telegram summaries use Gmail metadata and snippets only; message bodies and
  attachments are not read.
- Gmail refresh tokens and the Telegram bot token live in
  `.gmail-unread/secrets.sqlite3`, not in the repo. Override that path with
  `GMAIL_UNREAD_SECRETS_DB` if an automation needs a different location.
- OAuth client JSON and token export files (`credentials.json`, `token*.json`)
  are git-ignored.
- Config (account list + path to the client JSON) lives at
  `~/.config/gmail-unread/config.json`.
