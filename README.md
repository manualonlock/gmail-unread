# gmail-unread

Read unread Gmail **inbox** messages across multiple accounts, grouped by account.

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
is stored in the macOS Keychain (service `gmail-unread`).

## Read unread

```bash
uv run gmail-unread                      # all configured accounts, pretty output
uv run gmail-unread you@gmail.com        # one account
uv run gmail-unread --json               # machine-readable JSON
```

## Manage accounts

```bash
uv run gmail-unread auth list
uv run gmail-unread auth remove you@gmail.com
```

## Notes

- Scope is read-only (`gmail.readonly`); the tool never modifies your mailbox.
- "Unread" means `in:inbox is:unread`, capped at the 50 newest per account.
- Credentials live in the Keychain, not in the repo (`credentials.json` and
  `token*.json` are git-ignored).
- Config (account list + path to the client JSON) lives at
  `~/.config/gmail-unread/config.json`.
