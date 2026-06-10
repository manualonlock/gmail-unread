"""Standalone CLI for Telegram bot setup and message delivery."""
import argparse
import getpass
import json
import sys

from . import telegram


def _require_token() -> str:
    token = telegram.load_token()
    if not token:
        raise telegram.TelegramError(
            "No bot token configured. Run: telegram-send token set"
        )
    return token


def _require_chat_id(config_path: str | None) -> str:
    chat_id = telegram.load_config(config_path).get("chat_id", "")
    if not chat_id:
        raise telegram.TelegramError(
            "No destination configured. Run: telegram-send chat set CHAT_ID"
        )
    return chat_id


def _run_token_set() -> int:
    token = getpass.getpass("Telegram bot token: ")
    telegram.get_me(token)
    telegram.store_token(token)
    print("Telegram bot token verified and stored in SQLite.")
    return 0


def _run_token_remove() -> int:
    telegram.delete_token()
    print("Telegram bot token removed from SQLite.")
    return 0


def _run_chats() -> int:
    chats = telegram.get_chats(_require_token())
    print(json.dumps({"chats": chats}, indent=2))
    return 0


def _run_chat_set(chat_id: str, config_path: str | None) -> int:
    telegram.set_chat_id(chat_id, config_path)
    print(f"Telegram destination set to {chat_id}.")
    return 0


def _run_test(config_path: str | None) -> int:
    result = telegram.send_message(
        _require_token(),
        _require_chat_id(config_path),
        "gmail-unread Telegram delivery is working.",
    )
    print(f"Test message sent (Telegram message {result['message_id']}).")
    return 0


def _run_send(config_path: str | None) -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        print(f"Invalid JSON input: {exc}", file=sys.stderr)
        return 1

    notifications = payload.get("notifications")
    if not isinstance(notifications, list):
        print(
            'Input must contain a "notifications" array.',
            file=sys.stderr,
        )
        return 1

    token = _require_token()
    chat_id = _require_chat_id(config_path)
    sent, failed = [], []
    for notification in notifications:
        identity = {
            key: notification[key]
            for key in ("account", "message_id")
            if key in notification
        }
        try:
            result = telegram.send_message(
                token, chat_id, notification.get("text", "")
            )
            sent.append(
                {**identity, "telegram_message_id": result["message_id"]}
            )
        except (KeyError, TypeError, ValueError, telegram.TelegramError) as exc:
            failed.append({**identity, "error": str(exc)})

    print(json.dumps({"sent": sent, "failed": failed}, indent=2))
    return 1 if failed else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="telegram-send")
    parser.add_argument(
        "--config",
        default=None,
        help="override the Telegram destination config path",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    token_parser = subparsers.add_parser("token")
    token_subparsers = token_parser.add_subparsers(
        dest="token_command", required=True
    )
    token_subparsers.add_parser("set")
    token_subparsers.add_parser("remove")

    subparsers.add_parser(
        "chats",
        help="list chats that have recently contacted the bot",
    )

    chat_parser = subparsers.add_parser("chat")
    chat_subparsers = chat_parser.add_subparsers(
        dest="chat_command", required=True
    )
    chat_set_parser = chat_subparsers.add_parser("set")
    chat_set_parser.add_argument("chat_id")

    subparsers.add_parser("test", help="send a test message")
    subparsers.add_parser(
        "send",
        help='send a JSON "notifications" array read from stdin',
    )

    args = parser.parse_args(argv)
    try:
        if args.command == "token":
            return (
                _run_token_set()
                if args.token_command == "set"
                else _run_token_remove()
            )
        if args.command == "chats":
            return _run_chats()
        if args.command == "chat":
            return _run_chat_set(args.chat_id, args.config)
        if args.command == "test":
            return _run_test(args.config)
        return _run_send(args.config)
    except (ValueError, telegram.TelegramError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
