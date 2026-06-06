"""Read/write the gmail-unread config file (account index + credentials path)."""
import json
from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "gmail-unread" / "config.json"


def _default() -> dict:
    return {"credentials_path": "", "accounts": []}


def _resolve(path) -> Path:
    # Resolve the module-level CONFIG_PATH at call time so it stays patchable.
    return Path(path) if path is not None else CONFIG_PATH


def load_config(path=None) -> dict:
    path = _resolve(path)
    if not path.exists():
        return _default()
    data = json.loads(path.read_text())
    base = _default()
    base.update(data)
    return base


def save_config(cfg: dict, path=None) -> None:
    path = _resolve(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2))


def add_account(email: str, path=None) -> None:
    cfg = load_config(path)
    if email not in cfg["accounts"]:
        cfg["accounts"].append(email)
    save_config(cfg, path)


def remove_account(email: str, path=None) -> None:
    cfg = load_config(path)
    cfg["accounts"] = [a for a in cfg["accounts"] if a != email]
    save_config(cfg, path)


def set_credentials_path(creds_path: str, path=None) -> None:
    cfg = load_config(path)
    cfg["credentials_path"] = creds_path
    save_config(cfg, path)
