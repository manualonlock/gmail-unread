"""Command-line interface: fetch unread messages and manage account auth."""
import argparse
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from . import auth, config, gmail, keychain, output

_DURATION_SECONDS = {
    "m": 60,
    "h": 60 * 60,
    "d": 24 * 60 * 60,
}


def _parse_since(value: str) -> int:
    duration = re.fullmatch(r"([1-9]\d*)([mhd])", value.lower())
    if duration:
        amount, unit = duration.groups()
        return int(time.time()) - int(amount) * _DURATION_SECONDS[unit]

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "must be a duration such as 30m, 6h, or 7d, or an ISO date or "
            "timestamp such as 2026-06-01 or 2026-06-01T14:30:00+02:00"
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    return int(parsed.timestamp())


def _fetch_account(
    email: str, credentials_path: str, since: int | None = None
) -> dict:
    blob = keychain.load(email)
    if blob is None:
        raise RuntimeError(f"no stored token; run: gmail-unread auth add {email}")
    creds = auth.blob_to_credentials(blob)
    creds, refreshed = auth.ensure_fresh(creds)
    if refreshed:
        keychain.store(email, auth.credentials_to_blob(creds))
    service = gmail.build_service(creds)
    return gmail.list_unread(service, after=since)


def _run_fetch(emails, as_json: bool, since: int | None = None) -> int:
    cfg = config.load_config()
    targets = emails or cfg.get("accounts", [])
    if not targets:
        print("No accounts configured. Add one: gmail-unread auth add <email>",
              file=sys.stderr)
        return 1

    creds_path = cfg.get("credentials_path", "")
    results, errors = {}, {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            pool.submit(_fetch_account, e, creds_path, since): e for e in targets
        }
        for fut, email in futures.items():
            try:
                results[email] = fut.result()
            except Exception as exc:  # one bad account never aborts the run
                errors[email] = str(exc)

    rendered = (output.render_json(results, errors) if as_json
                else output.render_pretty(results, errors))
    print(rendered)
    return 0 if results else 1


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
    parser.add_argument(
        "--since",
        type=_parse_since,
        metavar="DATE_OR_TIME",
        help=(
            "only messages received after a relative duration (30m, 6h, 7d) "
            "or ISO date/timestamp"
        ),
    )
    parser.add_argument("emails", nargs="*")
    args = parser.parse_args(argv)
    return _run_fetch(args.emails, args.json, args.since)
