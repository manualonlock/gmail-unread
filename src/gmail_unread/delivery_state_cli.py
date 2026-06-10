"""CLI for filtering, marking, and vacuuming delivered message IDs."""
import argparse
import json
import re
import sys

from . import delivery_state

DEFAULT_RETENTION = 7 * 24 * 60 * 60
_DURATION_SECONDS = {
    "m": 60,
    "h": 60 * 60,
    "d": 24 * 60 * 60,
}


def _parse_duration(value: str) -> int:
    match = re.fullmatch(r"([1-9]\d*)([mhd])", value.lower())
    if not match:
        raise argparse.ArgumentTypeError(
            "must be a duration such as 30m, 6h, or 7d"
        )
    amount, unit = match.groups()
    return int(amount) * _DURATION_SECONDS[unit]


def _run_filter(database: str | None) -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        print(f"Invalid JSON input: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(delivery_state.filter_results(payload, database), indent=2))
    return 0


def _run_mark(account: str, message_ids: list[str], database: str | None) -> int:
    count = delivery_state.mark_delivered(account, message_ids, database)
    print(f"Marked {count} message(s) delivered.")
    return 0


def _run_vacuum(older_than: int, database: str | None) -> int:
    count = delivery_state.vacuum(older_than, database)
    print(f"Removed {count} expired delivery record(s).")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="delivery-state")
    parser.add_argument(
        "--database",
        default=None,
        help="override the delivery-state SQLite database path",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser(
        "filter",
        help="read gmail-unread JSON from stdin and remove delivered messages",
    )

    mark_parser = subparsers.add_parser(
        "mark",
        help="mark one or more Gmail message IDs as delivered",
    )
    mark_parser.add_argument("account")
    mark_parser.add_argument("message_ids", nargs="+")

    vacuum_parser = subparsers.add_parser(
        "vacuum",
        help="remove old delivery records (default: older than 7d)",
    )
    vacuum_parser.add_argument(
        "--older-than",
        type=_parse_duration,
        default=DEFAULT_RETENTION,
        metavar="DURATION",
    )

    args = parser.parse_args(argv)
    if args.command == "filter":
        return _run_filter(args.database)
    if args.command == "mark":
        return _run_mark(args.account, args.message_ids, args.database)
    return _run_vacuum(args.older_than, args.database)
