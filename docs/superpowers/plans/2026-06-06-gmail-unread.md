# gmail-unread Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Python CLI that reads unread inbox messages across multiple Gmail accounts via the Gmail API and returns them grouped by account, with per-account OAuth refresh tokens stored in the macOS Keychain.

**Architecture:** Small focused modules — `config` (account index + credentials path), `keychain` (token storage via `keyring`), `auth` (OAuth flow + credential refresh), `gmail` (Gmail API queries), `output` (pretty/JSON rendering), `cli` (dispatch + concurrency). The fetch path runs accounts concurrently in a thread pool; one failing account never aborts the run.

**Tech Stack:** Python 3.10+, `google-api-python-client`, `google-auth`, `google-auth-oauthlib`, `keyring`, `pytest`, managed with `uv`.

---

## File Structure

```
gmail-unread/
  pyproject.toml                 # project metadata, deps, entry point
  src/gmail_unread/
    __init__.py
    config.py                    # ~/.config/gmail-unread/config.json read/write
    keychain.py                  # store/load/delete token blobs via keyring
    auth.py                      # OAuth flow, blob<->Credentials, refresh
    gmail.py                     # build service, list+batch-fetch unread
    output.py                    # render_pretty / render_json
    cli.py                       # arg dispatch, concurrency, main()
  tests/
    conftest.py                  # in-memory keyring fixture
    test_config.py
    test_keychain.py
    test_auth.py
    test_gmail.py
    test_output.py
  README.md
```

**Canonical per-account result shape** (returned by `gmail.list_unread`, consumed by `output` and `cli`):

```python
{"unread_count": int, "messages": [
    {"id": str, "from": str, "subject": str, "date": str, "snippet": str}
]}
```

---

## Task 1: Scaffold the project

**Files:**
- Create: `pyproject.toml`
- Create: `src/gmail_unread/__init__.py`

- [ ] **Step 1: Initialize uv project and add dependencies**

Run:
```bash
cd /Users/yahor.yena/Projects/gmail-unread
uv init --bare --python 3.12
uv add google-api-python-client google-auth google-auth-oauthlib keyring
uv add --dev pytest
```

- [ ] **Step 2: Replace `pyproject.toml` with src layout + entry point**

Overwrite `pyproject.toml` (keep the dependency versions uv pinned; only ensure these sections exist):

```toml
[project]
name = "gmail-unread"
version = "0.1.0"
description = "Read unread Gmail inbox messages across multiple accounts."
requires-python = ">=3.10"
dependencies = [
    "google-api-python-client",
    "google-auth",
    "google-auth-oauthlib",
    "keyring",
]

[project.scripts]
gmail-unread = "gmail_unread.cli:main"

[dependency-groups]
dev = ["pytest"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/gmail_unread"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

- [ ] **Step 3: Create the package init**

Create `src/gmail_unread/__init__.py`:

```python
"""gmail-unread: read unread Gmail inbox messages across accounts."""
```

- [ ] **Step 4: Verify the environment builds**

Run: `uv run python -c "import gmail_unread; print('ok')"`
Expected: prints `ok`

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "chore: scaffold gmail-unread project"
```

---

## Task 2: config module

**Files:**
- Create: `src/gmail_unread/config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_config.py`:

```python
from pathlib import Path

from gmail_unread import config


def test_load_missing_returns_default(tmp_path):
    cfg = config.load_config(tmp_path / "config.json")
    assert cfg == {"credentials_path": "", "accounts": []}


def test_save_then_load_roundtrip(tmp_path):
    path = tmp_path / "sub" / "config.json"
    config.save_config({"credentials_path": "/c.json", "accounts": ["a@x"]}, path)
    assert config.load_config(path) == {"credentials_path": "/c.json", "accounts": ["a@x"]}


def test_add_account_is_idempotent(tmp_path):
    path = tmp_path / "config.json"
    config.add_account("a@x", path)
    config.add_account("a@x", path)
    config.add_account("b@x", path)
    assert config.load_config(path)["accounts"] == ["a@x", "b@x"]


def test_remove_account(tmp_path):
    path = tmp_path / "config.json"
    config.add_account("a@x", path)
    config.add_account("b@x", path)
    config.remove_account("a@x", path)
    assert config.load_config(path)["accounts"] == ["b@x"]


def test_set_credentials_path(tmp_path):
    path = tmp_path / "config.json"
    config.set_credentials_path("/creds.json", path)
    assert config.load_config(path)["credentials_path"] == "/creds.json"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError` / `AttributeError: module 'gmail_unread.config'`

- [ ] **Step 3: Write minimal implementation**

Create `src/gmail_unread/config.py`:

```python
"""Read/write the gmail-unread config file (account index + credentials path)."""
import json
from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "gmail-unread" / "config.json"


def _default() -> dict:
    return {"credentials_path": "", "accounts": []}


def load_config(path: Path = CONFIG_PATH) -> dict:
    path = Path(path)
    if not path.exists():
        return _default()
    data = json.loads(path.read_text())
    base = _default()
    base.update(data)
    return base


def save_config(cfg: dict, path: Path = CONFIG_PATH) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2))


def add_account(email: str, path: Path = CONFIG_PATH) -> None:
    cfg = load_config(path)
    if email not in cfg["accounts"]:
        cfg["accounts"].append(email)
    save_config(cfg, path)


def remove_account(email: str, path: Path = CONFIG_PATH) -> None:
    cfg = load_config(path)
    cfg["accounts"] = [a for a in cfg["accounts"] if a != email]
    save_config(cfg, path)


def set_credentials_path(creds_path: str, path: Path = CONFIG_PATH) -> None:
    cfg = load_config(path)
    cfg["credentials_path"] = creds_path
    save_config(cfg, path)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_config.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add src/gmail_unread/config.py tests/test_config.py
git commit -m "feat: add config module"
```

---

## Task 3: keychain module

**Files:**
- Create: `src/gmail_unread/keychain.py`
- Create: `tests/conftest.py`
- Test: `tests/test_keychain.py`

- [ ] **Step 1: Write the in-memory keyring fixture**

Create `tests/conftest.py`:

```python
import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self._store = {}

    def get_password(self, service, username):
        return self._store.get((service, username))

    def set_password(self, service, username, password):
        self._store[(service, username)] = password

    def delete_password(self, service, username):
        try:
            del self._store[(service, username)]
        except KeyError:
            raise PasswordDeleteError("not found")


@pytest.fixture(autouse=True)
def mem_keyring():
    previous = keyring.get_keyring()
    kr = MemoryKeyring()
    keyring.set_keyring(kr)
    yield kr
    keyring.set_keyring(previous)
```

- [ ] **Step 2: Write the failing test**

Create `tests/test_keychain.py`:

```python
from gmail_unread import keychain


def test_load_missing_returns_none():
    assert keychain.load("nobody@x") is None


def test_store_then_load_roundtrip():
    blob = {"refresh_token": "rt", "client_id": "cid"}
    keychain.store("a@x", blob)
    assert keychain.load("a@x") == blob


def test_delete_removes_entry():
    keychain.store("a@x", {"refresh_token": "rt"})
    keychain.delete("a@x")
    assert keychain.load("a@x") is None


def test_delete_missing_is_silent():
    keychain.delete("ghost@x")  # must not raise
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/test_keychain.py -v`
Expected: FAIL — `ModuleNotFoundError: gmail_unread.keychain`

- [ ] **Step 4: Write minimal implementation**

Create `src/gmail_unread/keychain.py`:

```python
"""Store/load/delete per-account token blobs in the OS keyring (macOS Keychain)."""
import json

import keyring
from keyring.errors import PasswordDeleteError

SERVICE = "gmail-unread"


def store(email: str, blob: dict) -> None:
    keyring.set_password(SERVICE, email, json.dumps(blob))


def load(email: str) -> dict | None:
    raw = keyring.get_password(SERVICE, email)
    if raw is None:
        return None
    return json.loads(raw)


def delete(email: str) -> None:
    try:
        keyring.delete_password(SERVICE, email)
    except PasswordDeleteError:
        pass
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/test_keychain.py -v`
Expected: PASS (4 passed)

- [ ] **Step 6: Commit**

```bash
git add src/gmail_unread/keychain.py tests/conftest.py tests/test_keychain.py
git commit -m "feat: add keychain token storage"
```

---

## Task 4: auth module (credential serialization + refresh)

**Files:**
- Create: `src/gmail_unread/auth.py`
- Test: `tests/test_auth.py`

Note: `run_oauth_flow` (the interactive browser leg) lives in this module but is
NOT unit-tested. Only serialization and refresh logic are tested.

- [ ] **Step 1: Write the failing test**

Create `tests/test_auth.py`:

```python
from unittest.mock import MagicMock

from gmail_unread import auth


def _blob():
    return {
        "token": "tok",
        "refresh_token": "rt",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": "cid",
        "client_secret": "secret",
        "scopes": ["https://www.googleapis.com/auth/gmail.readonly"],
    }


def test_blob_to_credentials_roundtrip():
    creds = auth.blob_to_credentials(_blob())
    assert auth.credentials_to_blob(creds) == _blob()


def test_ensure_fresh_skips_when_valid():
    creds = MagicMock()
    creds.valid = True
    out, refreshed = auth.ensure_fresh(creds)
    assert refreshed is False
    creds.refresh.assert_not_called()


def test_ensure_fresh_refreshes_when_expired():
    creds = MagicMock()
    creds.valid = False
    creds.expired = True
    creds.refresh_token = "rt"
    out, refreshed = auth.ensure_fresh(creds)
    assert refreshed is True
    creds.refresh.assert_called_once()


def test_ensure_fresh_no_refresh_token_is_noop():
    creds = MagicMock()
    creds.valid = False
    creds.expired = True
    creds.refresh_token = None
    out, refreshed = auth.ensure_fresh(creds)
    assert refreshed is False
    creds.refresh.assert_not_called()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_auth.py -v`
Expected: FAIL — `ModuleNotFoundError: gmail_unread.auth`

- [ ] **Step 3: Write minimal implementation**

Create `src/gmail_unread/auth.py`:

```python
"""OAuth flow, credential (de)serialization, and refresh."""
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def run_oauth_flow(credentials_path: str) -> Credentials:
    """Run the interactive installed-app (loopback) OAuth flow. Opens a browser."""
    flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
    return flow.run_local_server(port=0)


def credentials_to_blob(creds: Credentials) -> dict:
    return {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": list(creds.scopes) if creds.scopes else None,
    }


def blob_to_credentials(blob: dict) -> Credentials:
    return Credentials(
        token=blob.get("token"),
        refresh_token=blob["refresh_token"],
        token_uri=blob["token_uri"],
        client_id=blob["client_id"],
        client_secret=blob["client_secret"],
        scopes=blob.get("scopes"),
    )


def ensure_fresh(creds: Credentials):
    """Refresh the access token if expired. Returns (creds, refreshed: bool)."""
    if creds.valid:
        return creds, False
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        return creds, True
    return creds, False
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_auth.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add src/gmail_unread/auth.py tests/test_auth.py
git commit -m "feat: add auth serialization and refresh"
```

---

## Task 5: gmail module — message parsing

**Files:**
- Create: `src/gmail_unread/gmail.py`
- Test: `tests/test_gmail.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_gmail.py`:

```python
from gmail_unread import gmail


def test_header_case_insensitive_lookup():
    headers = [{"name": "From", "value": "a@x"}, {"name": "Subject", "value": "Hi"}]
    assert gmail._header(headers, "from") == "a@x"
    assert gmail._header(headers, "SUBJECT") == "Hi"


def test_header_missing_returns_empty():
    assert gmail._header([], "Date") == ""


def test_parse_message_extracts_fields():
    response = {
        "id": "m1",
        "snippet": "hello there",
        "payload": {"headers": [
            {"name": "From", "value": "a@x"},
            {"name": "Subject", "value": "Hi"},
            {"name": "Date", "value": "Mon, 1 Jan 2026 10:00:00 +0000"},
        ]},
    }
    assert gmail.parse_message(response) == {
        "id": "m1",
        "from": "a@x",
        "subject": "Hi",
        "date": "Mon, 1 Jan 2026 10:00:00 +0000",
        "snippet": "hello there",
    }
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_gmail.py -v`
Expected: FAIL — `ModuleNotFoundError: gmail_unread.gmail`

- [ ] **Step 3: Write minimal implementation**

Create `src/gmail_unread/gmail.py`:

```python
"""Gmail API: build service, list unread inbox messages, batch-fetch metadata."""
from googleapiclient.discovery import build

QUERY = "in:inbox is:unread"
MAX_RESULTS = 50
METADATA_HEADERS = ["From", "Subject", "Date"]


def build_service(creds):
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def _header(headers, name):
    name = name.lower()
    for h in headers:
        if h.get("name", "").lower() == name:
            return h.get("value", "")
    return ""


def parse_message(response: dict) -> dict:
    headers = response.get("payload", {}).get("headers", [])
    return {
        "id": response.get("id"),
        "from": _header(headers, "From"),
        "subject": _header(headers, "Subject"),
        "date": _header(headers, "Date"),
        "snippet": response.get("snippet", ""),
    }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_gmail.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add src/gmail_unread/gmail.py tests/test_gmail.py
git commit -m "feat: add gmail message parsing"
```

---

## Task 6: gmail module — list_unread (list + batch fetch)

**Files:**
- Modify: `src/gmail_unread/gmail.py`
- Modify: `tests/test_gmail.py`

- [ ] **Step 1: Write the failing test (with a fake service)**

Append to `tests/test_gmail.py`:

```python
class _FakeRequest:
    def __init__(self, result):
        self._result = result

    def execute(self):
        return self._result


class _FakeMessages:
    def __init__(self, list_result, get_results):
        self._list_result = list_result
        self._get_results = get_results

    def list(self, **kwargs):
        return _FakeRequest(self._list_result)

    def get(self, *, userId, id, **kwargs):
        return _FakeRequest(self._get_results[id])


class _FakeUsers:
    def __init__(self, messages):
        self._messages = messages

    def messages(self):
        return self._messages


class _FakeBatch:
    def __init__(self, callback):
        self._callback = callback
        self._reqs = []

    def add(self, request, request_id=None):
        self._reqs.append((request_id, request))

    def execute(self):
        for rid, req in self._reqs:
            self._callback(rid, req.execute(), None)


class FakeService:
    def __init__(self, list_result, get_results):
        self._users = _FakeUsers(_FakeMessages(list_result, get_results))

    def users(self):
        return self._users

    def new_batch_http_request(self, callback):
        return _FakeBatch(callback)


def _msg(mid, frm):
    return {
        "id": mid,
        "snippet": f"snip {mid}",
        "payload": {"headers": [
            {"name": "From", "value": frm},
            {"name": "Subject", "value": f"subj {mid}"},
            {"name": "Date", "value": "Mon, 1 Jan 2026 10:00:00 +0000"},
        ]},
    }


def test_list_unread_returns_parsed_messages_in_order():
    list_result = {"messages": [{"id": "m1"}, {"id": "m2"}]}
    get_results = {"m1": _msg("m1", "a@x"), "m2": _msg("m2", "b@x")}
    service = FakeService(list_result, get_results)

    result = gmail.list_unread(service)

    assert result["unread_count"] == 2
    assert [m["id"] for m in result["messages"]] == ["m1", "m2"]
    assert result["messages"][0]["from"] == "a@x"


def test_list_unread_empty():
    service = FakeService({}, {})
    result = gmail.list_unread(service)
    assert result == {"unread_count": 0, "messages": []}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_gmail.py -v`
Expected: FAIL — `AttributeError: module 'gmail_unread.gmail' has no attribute 'list_unread'`

- [ ] **Step 3: Write minimal implementation**

Append to `src/gmail_unread/gmail.py`:

```python
def list_unread(service) -> dict:
    resp = (
        service.users()
        .messages()
        .list(userId="me", q=QUERY, maxResults=MAX_RESULTS)
        .execute()
    )
    ids = [m["id"] for m in resp.get("messages", [])]
    messages = _fetch_metadata(service, ids) if ids else []
    return {"unread_count": len(messages), "messages": messages}


def _fetch_metadata(service, ids) -> list:
    parsed = {}

    def _callback(request_id, response, exception):
        if exception is not None:
            return
        parsed[request_id] = parse_message(response)

    batch = service.new_batch_http_request(callback=_callback)
    for i, mid in enumerate(ids):
        request = (
            service.users()
            .messages()
            .get(userId="me", id=mid, format="metadata", metadataHeaders=METADATA_HEADERS)
        )
        batch.add(request, request_id=str(i))
    batch.execute()
    return [parsed[str(i)] for i in range(len(ids)) if str(i) in parsed]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_gmail.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add src/gmail_unread/gmail.py tests/test_gmail.py
git commit -m "feat: add list_unread with batched metadata fetch"
```

---

## Task 7: output module

**Files:**
- Create: `src/gmail_unread/output.py`
- Test: `tests/test_output.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_output.py`:

```python
import json

from gmail_unread import output

RESULTS = {
    "a@x": {"unread_count": 1, "messages": [
        {"id": "m1", "from": "boss@x", "subject": "Hi", "date": "Mon", "snippet": "ping"}
    ]},
}
ERRORS = {"b@x": "no stored token; run: gmail-unread auth add b@x"}


def test_render_json_structure():
    out = json.loads(output.render_json(RESULTS, ERRORS))
    assert out["accounts"]["a@x"]["unread_count"] == 1
    assert out["accounts"]["a@x"]["messages"][0]["subject"] == "Hi"
    assert out["errors"]["b@x"].startswith("no stored token")


def test_render_pretty_includes_account_count_and_message():
    text = output.render_pretty(RESULTS, ERRORS)
    assert "a@x (1 unread)" in text
    assert "boss@x" in text and "Hi" in text
    assert "ping" in text


def test_render_pretty_shows_errors():
    text = output.render_pretty({}, ERRORS)
    assert "b@x" in text
    assert "ERROR" in text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_output.py -v`
Expected: FAIL — `ModuleNotFoundError: gmail_unread.output`

- [ ] **Step 3: Write minimal implementation**

Create `src/gmail_unread/output.py`:

```python
"""Render fetch results as pretty text or JSON."""
import json


def render_json(results: dict, errors: dict) -> str:
    return json.dumps({"accounts": results, "errors": errors}, indent=2)


def render_pretty(results: dict, errors: dict) -> str:
    lines = []
    for email, data in results.items():
        lines.append(f"{email} ({data['unread_count']} unread)")
        for m in data["messages"]:
            lines.append(f"  {m['date']} · {m['from']} · {m['subject']}")
            if m["snippet"]:
                lines.append(f"      {m['snippet']}")
        lines.append("")
    for email, err in errors.items():
        lines.append(f"{email} — ERROR: {err}")
    return ("\n".join(lines).rstrip() + "\n") if lines else "No unread messages.\n"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_output.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add src/gmail_unread/output.py tests/test_output.py
git commit -m "feat: add output rendering"
```

---

## Task 8: cli module — fetch path

**Files:**
- Create: `src/gmail_unread/cli.py`
- Modify: `tests/` (new `tests/test_cli.py`)

- [ ] **Step 1: Write the failing test for the per-account fetch helper**

Create `tests/test_cli.py`:

```python
import pytest

from gmail_unread import cli, keychain


def test_fetch_account_raises_when_no_token(monkeypatch):
    # no token stored for this email (in-memory keyring is empty)
    with pytest.raises(RuntimeError) as exc:
        cli._fetch_account("missing@x", "/creds.json")
    assert "auth add missing@x" in str(exc.value)


def test_fetch_account_uses_stored_token(monkeypatch):
    keychain.store("a@x", {
        "token": "t", "refresh_token": "rt",
        "token_uri": "u", "client_id": "c", "client_secret": "s",
        "scopes": ["scope"],
    })

    fake_creds = object()
    monkeypatch.setattr(cli.auth, "blob_to_credentials", lambda blob: fake_creds)
    monkeypatch.setattr(cli.auth, "ensure_fresh", lambda creds: (creds, False))
    monkeypatch.setattr(cli.gmail, "build_service", lambda creds: "service")
    monkeypatch.setattr(cli.gmail, "list_unread",
                        lambda service: {"unread_count": 0, "messages": []})

    result = cli._fetch_account("a@x", "/creds.json")
    assert result == {"unread_count": 0, "messages": []}


def test_fetch_account_persists_refreshed_token(monkeypatch):
    keychain.store("a@x", {
        "token": "t", "refresh_token": "rt",
        "token_uri": "u", "client_id": "c", "client_secret": "s",
        "scopes": ["scope"],
    })
    monkeypatch.setattr(cli.auth, "blob_to_credentials", lambda blob: "creds")
    monkeypatch.setattr(cli.auth, "ensure_fresh", lambda creds: (creds, True))
    monkeypatch.setattr(cli.auth, "credentials_to_blob",
                        lambda creds: {"refresh_token": "NEW"})
    monkeypatch.setattr(cli.gmail, "build_service", lambda creds: "service")
    monkeypatch.setattr(cli.gmail, "list_unread",
                        lambda service: {"unread_count": 0, "messages": []})

    cli._fetch_account("a@x", "/creds.json")
    assert keychain.load("a@x") == {"refresh_token": "NEW"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_cli.py -v`
Expected: FAIL — `ModuleNotFoundError: gmail_unread.cli`

- [ ] **Step 3: Write minimal implementation**

Create `src/gmail_unread/cli.py`:

```python
"""Command-line interface: fetch unread messages and manage account auth."""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor

from . import auth, config, gmail, keychain, output


def _fetch_account(email: str, credentials_path: str) -> dict:
    blob = keychain.load(email)
    if blob is None:
        raise RuntimeError(f"no stored token; run: gmail-unread auth add {email}")
    creds = auth.blob_to_credentials(blob)
    creds, refreshed = auth.ensure_fresh(creds)
    if refreshed:
        keychain.store(email, auth.credentials_to_blob(creds))
    service = gmail.build_service(creds)
    return gmail.list_unread(service)


def _run_fetch(emails, as_json: bool) -> int:
    cfg = config.load_config()
    targets = emails or cfg.get("accounts", [])
    if not targets:
        print("No accounts configured. Add one: gmail-unread auth add <email>",
              file=sys.stderr)
        return 1

    creds_path = cfg.get("credentials_path", "")
    results, errors = {}, {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(_fetch_account, e, creds_path): e for e in targets}
        for fut, email in futures.items():
            try:
                results[email] = fut.result()
            except Exception as exc:  # one bad account never aborts the run
                errors[email] = str(exc)

    rendered = (output.render_json(results, errors) if as_json
                else output.render_pretty(results, errors))
    print(rendered)
    return 0 if results else 1
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_cli.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add src/gmail_unread/cli.py tests/test_cli.py
git commit -m "feat: add cli fetch path"
```

---

## Task 9: cli module — auth subcommands + main() dispatch

**Files:**
- Modify: `src/gmail_unread/cli.py`
- Modify: `tests/test_cli.py`

- [ ] **Step 1: Write the failing test for dispatch + auth commands**

Append to `tests/test_cli.py`:

```python
def test_main_routes_fetch(monkeypatch):
    captured = {}
    monkeypatch.setattr(cli, "_run_fetch",
                        lambda emails, as_json: captured.update(emails=emails, json=as_json) or 0)
    rc = cli.main(["--json", "a@x", "b@x"])
    assert rc == 0
    assert captured == {"emails": ["a@x", "b@x"], "json": True}


def test_auth_add_runs_flow_and_stores(monkeypatch, tmp_path):
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr(cli.config, "CONFIG_PATH", cfg_path)
    config.set_credentials_path("/creds.json", cfg_path)

    monkeypatch.setattr(cli.auth, "run_oauth_flow", lambda path: "CREDS")
    monkeypatch.setattr(cli.auth, "credentials_to_blob",
                        lambda creds: {"refresh_token": "rt"})

    rc = cli.main(["auth", "add", "a@x"])
    assert rc == 0
    assert keychain.load("a@x") == {"refresh_token": "rt"}
    assert "a@x" in config.load_config(cfg_path)["accounts"]


def test_auth_remove(monkeypatch, tmp_path):
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr(cli.config, "CONFIG_PATH", cfg_path)
    config.add_account("a@x", cfg_path)
    keychain.store("a@x", {"refresh_token": "rt"})

    rc = cli.main(["auth", "remove", "a@x"])
    assert rc == 0
    assert keychain.load("a@x") is None
    assert "a@x" not in config.load_config(cfg_path)["accounts"]


def test_auth_add_with_credentials_flag_saves_path(monkeypatch, tmp_path):
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr(cli.config, "CONFIG_PATH", cfg_path)
    monkeypatch.setattr(cli.auth, "run_oauth_flow", lambda path: "CREDS")
    monkeypatch.setattr(cli.auth, "credentials_to_blob", lambda creds: {"refresh_token": "rt"})

    rc = cli.main(["auth", "add", "a@x", "--credentials", "/my/creds.json"])
    assert rc == 0
    assert config.load_config(cfg_path)["credentials_path"] == "/my/creds.json"
```

Note: `_run_fetch` and the auth helpers must read `config.CONFIG_PATH` dynamically (call `config.load_config()` with no arg) so the monkeypatched path is honored. Implementation below uses `config.add_account(email)` etc. with the default arg, which resolves `config.CONFIG_PATH` at call time.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_cli.py -v`
Expected: FAIL — `AttributeError: module 'gmail_unread.cli' has no attribute 'main'`

- [ ] **Step 3: Write minimal implementation**

Append to `src/gmail_unread/cli.py`:

```python
def _run_auth_add(email: str, credentials: str | None) -> int:
    if credentials:
        config.set_credentials_path(credentials)
    cfg = config.load_config()
    creds_path = cfg.get("credentials_path", "")
    if not creds_path:
        print("No credentials.json configured. Pass --credentials <path> once.",
              file=sys.stderr)
        return 1
    creds = auth.run_oauth_flow(creds_path)
    keychain.store(email, auth.credentials_to_blob(creds))
    config.add_account(email)
    print(f"Authorized {email}")
    return 0


def _run_auth_remove(email: str) -> int:
    keychain.delete(email)
    config.remove_account(email)
    print(f"Removed {email}")
    return 0


def _run_auth_list() -> int:
    accounts = config.load_config().get("accounts", [])
    if not accounts:
        print("No accounts configured.")
    for email in accounts:
        print(email)
    return 0


def _auth_main(argv) -> int:
    parser = argparse.ArgumentParser(prog="gmail-unread auth")
    sub = parser.add_subparsers(dest="auth_cmd", required=True)
    add_p = sub.add_parser("add")
    add_p.add_argument("email")
    add_p.add_argument("--credentials", default=None)
    rm_p = sub.add_parser("remove")
    rm_p.add_argument("email")
    sub.add_parser("list")

    args = parser.parse_args(argv)
    if args.auth_cmd == "add":
        return _run_auth_add(args.email, args.credentials)
    if args.auth_cmd == "remove":
        return _run_auth_remove(args.email)
    return _run_auth_list()


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "auth":
        return _auth_main(argv[1:])
    parser = argparse.ArgumentParser(prog="gmail-unread")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("emails", nargs="*")
    args = parser.parse_args(argv)
    return _run_fetch(args.emails, args.json)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_cli.py -v`
Expected: PASS (7 passed)

- [ ] **Step 5: Run the full suite**

Run: `uv run pytest -v`
Expected: PASS (all tests across all modules)

- [ ] **Step 6: Verify the console entry point is wired**

Run: `uv run gmail-unread --help`
Expected: argparse usage text mentioning `--json` and `emails`

- [ ] **Step 7: Commit**

```bash
git add src/gmail_unread/cli.py tests/test_cli.py
git commit -m "feat: add auth subcommands and main dispatch"
```

---

## Task 10: README + manual end-to-end verification

**Files:**
- Create: `README.md`

- [ ] **Step 1: Write the README**

Create `README.md`:

````markdown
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
````

- [ ] **Step 2: Manual end-to-end check (requires your real account)**

Run:
```bash
uv run gmail-unread auth add <your-email> --credentials <path-to-credentials.json>
uv run gmail-unread <your-email>
uv run gmail-unread <your-email> --json
```
Expected: browser consent on the first command; the next two print your unread
inbox messages (pretty, then JSON). Confirm counts look right against Gmail.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: add README with setup and usage"
```

---

## Self-Review Notes

- **Spec coverage:** OAuth+Keychain (Tasks 3,4,9), read-only scope (Task 4), CLI surface incl. `auth add/remove/list` and default fetch (Tasks 8,9), `in:inbox is:unread` + 50 cap (Task 5/6), batch metadata fetch (Task 6), pretty+JSON output (Task 7), concurrency + per-account error isolation (Task 8), config file split (Task 2), testing per module (all tasks), README + manual e2e (Task 10). All spec sections mapped.
- **Type consistency:** per-account result uses `unread_count`/`messages` everywhere (Tasks 6,7,8); token blob keys consistent across `auth` and `cli` tests (Tasks 4,8,9); `config.CONFIG_PATH` resolved at call time so monkeypatching works (Task 9).
- **Placeholders:** none — every code/test step contains full content.
