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
