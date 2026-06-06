# gmail-unread — Design

**Date:** 2026-06-06
**Status:** Approved for planning

## Summary

A Python CLI that reads **unread inbox messages** across **multiple Gmail
accounts** and returns them grouped by account. Authentication uses the
**Gmail API over OAuth2**; per-account refresh tokens are stored in the
**macOS Keychain**. Output is human-readable by default, JSON with `--json`.

## Why not cookies

The original idea was to pull Gmail session cookies from the macOS Keychain
and call the Gmail API with them. This is not possible:

- macOS Keychain does not store Gmail cookies. It stores one item — *"Chrome
  Safe Storage"* — the AES key Chrome uses to encrypt its cookie database. The
  cookies themselves live in an encrypted SQLite file in Chrome's profile.
- The Gmail API (`gmail.googleapis.com`) only accepts OAuth2 bearer tokens. It
  rejects browser session cookies entirely.
- The only thing cookies enable is scraping the Gmail *web frontend* via
  undocumented endpoints — fragile, against Gmail's ToS, and a frequent trigger
  for Google "suspicious sign-in" account lockouts. Rejected.

The legitimate analog of "a reusable credential in Keychain" is an **OAuth
refresh token**, which is what this design stores.

IMAP + app password was considered (avoids the Google Cloud project) but the
user chose the Gmail API + OAuth path.

## One-time prerequisite (manual, by the user)

1. Create a Google Cloud project.
2. Enable the **Gmail API**.
3. Create an OAuth client of type **Desktop app**.
4. Download the resulting `credentials.json`.

The script is pointed at this `credentials.json`; it is the app identity that
lets the OAuth consent flow run. Requested scope is read-only:
`https://www.googleapis.com/auth/gmail.readonly`.

## Credential storage

- **Per-account refresh tokens → macOS Keychain**, via the Python `keyring`
  library (Security framework backend). Service `gmail-unread`, username = the
  account email, value = a small JSON token blob (refresh token, token URI,
  client id/secret, scopes).
- **Account index + path to `credentials.json` → config file** at
  `~/.config/gmail-unread/config.json`. The *list* of which emails exist is not
  sensitive; the tokens are, and those stay in Keychain. `keyring` cannot
  enumerate accounts, so the config file is the source of truth for "all
  stored accounts".

## CLI surface

```
gmail-unread [--json] [EMAIL ...]    # default action: fetch unread.
                                     #   no EMAIL => all accounts in config index
gmail-unread auth add <email>        # run OAuth in browser, store refresh token,
                                     #   add email to config index
gmail-unread auth remove <email>     # delete token from Keychain, remove from index
gmail-unread auth list               # print configured accounts
```

## Modules

Each module has one clear purpose and is independently testable.

- **`config.py`** — read/write `~/.config/gmail-unread/config.json` (account
  list, `credentials.json` path). Creates the dir/file on first use.
- **`keychain.py`** — `store(email, blob)`, `load(email) -> blob | None`,
  `delete(email)` via `keyring`. JSON-encodes the token blob.
- **`auth.py`** — run the OAuth installed-app (loopback redirect) flow using
  `google-auth-oauthlib`; build `google.oauth2.credentials.Credentials` from a
  stored blob; refresh when expired and persist the refreshed blob back to
  Keychain. The interactive browser leg lives here and is kept thin.
- **`gmail.py`** — given `Credentials`, build the service and:
  1. `users().messages().list(userId="me", q="in:inbox is:unread",
     maxResults=50)` — newest 50 unread inbox message IDs.
  2. One `BatchHttpRequest` of `users().messages().get(id, format="metadata",
     metadataHeaders=["From","Subject","Date"])` — collect From/Subject/Date +
     `snippet` from each response.
  3. Return `{"count": int, "messages": [ {id, from, subject, date, snippet} ]}`.
- **`output.py`** — `render_pretty(results)` and `render_json(results)`.
- **`cli.py` / `__main__.py`** — argparse, subcommand dispatch, concurrency,
  wiring modules together.

## Data flow (fetch)

Target accounts are processed **concurrently** via a thread pool (I/O-bound):

1. Load token blob from Keychain → build `Credentials` → refresh if expired
   (write the refreshed blob back to Keychain).
2. List unread inbox message IDs (cap 50 newest).
3. Batch-fetch metadata + snippet for those IDs.
4. Produce `{count, messages[]}` for the account.

## Output

- **Pretty (default):** one block per account — header `email (N unread)`, then
  one line per message: `date · from · subject · snippet`. Accounts with errors
  show the error instead of a count.
- **`--json`:**
  ```json
  {
    "accounts": {
      "<email>": {
        "unread_count": 3,
        "messages": [
          {"id": "...", "from": "...", "subject": "...", "date": "...", "snippet": "..."}
        ]
      }
    },
    "errors": { "<email>": "human-readable error" }
  }
  ```

## Error handling

- **No token for a requested email** → clear message: run
  `gmail-unread auth add <email>`.
- **Revoked/expired refresh token** (`invalid_grant`) → record the account under
  `errors` with a "re-auth needed" message; continue other accounts.
- **Network / API error on one account** → recorded under `errors`; other
  accounts still returned. A single bad account never aborts the run.
- Exit code is non-zero if *all* requested accounts failed, zero otherwise.

## Testing

- **`gmail.py`** — mock the Google service object; feed canned `list`/`get`
  responses; assert parsing, field extraction, and the 50-message cap.
- **`keychain.py`** — use `keyring`'s in-memory backend; round-trip
  store/load/delete; `load` of a missing account returns `None`.
- **`config.py`** — round-trip read/write against a temp dir; first-use
  creation.
- **`output.py`** — assert pretty and JSON rendering from fixture results,
  including the errors section.
- **`auth.py`** — test the token-refresh path with mocked `Credentials`. The
  browser/loopback leg is not unit-tested.

## Dependencies & tooling

- Runtime: Python 3.
- Libraries: `google-api-python-client`, `google-auth`,
  `google-auth-oauthlib`, `keyring`.
- Managed with `uv` in a project venv. Console entry point `gmail-unread`.

## Out of scope (YAGNI)

- Reading message bodies / attachments.
- Marking messages read, sending, or any write operation.
- Non-inbox labels, search beyond `in:inbox is:unread`.
- Caching / incremental sync.
- Non-macOS Keychain backends (relies on `keyring` defaulting to Keychain on macOS).
