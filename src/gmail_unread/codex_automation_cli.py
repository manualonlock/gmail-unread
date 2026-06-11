"""CLI for the Codex-powered Gmail-to-Telegram digest agent."""
import argparse
import json
import sys

from . import automation, cli, codex_automation


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return parsed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="gmail-unread-codex-agent")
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
        "--max-messages",
        type=_positive_int,
        default=None,
        help="ask Codex to select at most this many messages",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="fetch and ask Codex to triage without sending Telegram messages",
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
    parser.add_argument(
        "--codex-path",
        default=None,
        help="override the Codex CLI path",
    )
    parser.add_argument(
        "--codex-model",
        default=codex_automation.DEFAULT_CODEX_MODEL,
        help="Codex model to use for message triage",
    )
    parser.add_argument(
        "--codex-timeout",
        type=_positive_int,
        default=codex_automation.DEFAULT_CODEX_TIMEOUT,
        help="seconds to wait for Codex triage",
    )
    parser.add_argument("emails", nargs="*")
    args = parser.parse_args(argv)

    try:
        report = codex_automation.run_once(
            emails=args.emails,
            since=args.since,
            max_messages=args.max_messages,
            dry_run=args.dry_run,
            telegram_config=args.telegram_config,
            delivery_database=args.database,
            codex_path=args.codex_path,
            codex_model=args.codex_model,
            codex_timeout=args.codex_timeout,
        )
    except (ValueError, automation.AutomationError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(json.dumps(report, indent=2, ensure_ascii=False))
    if report["failed"]:
        return 1
    if report["fetched"]["errors"] and not report["fetched"]["accounts"]:
        return 1
    return 0
