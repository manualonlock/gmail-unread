"""CLI for the Gmail-to-Telegram automation agent."""
import argparse
import json
import sys

from . import automation, cli


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return parsed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="gmail-unread-agent")
    parser.add_argument(
        "--since",
        type=cli._parse_since,
        metavar="DATE_OR_TIME",
        help=(
            "only messages received after a relative duration (30m, 6h, 7d) "
            "or ISO date/timestamp"
        ),
    )
    parser.add_argument(
        "--min-priority",
        choices=automation.PRIORITIES,
        default="normal",
        help="lowest triage priority to send (default: normal)",
    )
    parser.add_argument(
        "--max-messages",
        type=_positive_int,
        default=None,
        help="send at most this many highest-priority messages",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="fetch and triage without sending Telegram messages or marking delivery",
    )
    parser.add_argument(
        "--telegram-config",
        default=None,
        help="override the Telegram destination config path",
    )
    parser.add_argument(
        "--database",
        default=None,
        help="override the delivery-state SQLite database path",
    )
    parser.add_argument("emails", nargs="*")
    args = parser.parse_args(argv)

    try:
        report = automation.run_once(
            emails=args.emails,
            since=args.since,
            minimum_priority=args.min_priority,
            max_messages=args.max_messages,
            dry_run=args.dry_run,
            telegram_config=args.telegram_config,
            delivery_database=args.database,
        )
    except (ValueError, automation.AutomationError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(json.dumps(report, indent=2))
    if report["failed"]:
        return 1
    if report["fetched"]["errors"] and not report["fetched"]["accounts"]:
        return 1
    return 0
