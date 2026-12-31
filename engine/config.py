"""The key file. The app writes a placeholder once, and the player pastes the key in."""

import tomllib
from pathlib import Path
from typing import Literal

from pydantic import SecretStr

PLACEHOLDER = "paste-your-key-here"

TEMPLATE = f"""# Your OpenRouter key. Get one at https://openrouter.ai/settings/keys
# and give it a monthly limit there too. Save this file; no restart is needed.
openrouter_api_key = "{PLACEHOLDER}"
"""

KeyStatus = Literal["ready", "missing", "unreadable"]


def ensure_config(path: Path) -> None:
    if not path.exists():
        path.write_text(TEMPLATE, encoding="utf-8")


def read_key(path: Path) -> tuple[KeyStatus, SecretStr | None]:
    """Read on every use, so pasting a key works straight away."""
    try:
        # utf-8-sig, because some Windows editors add a byte order mark
        value = tomllib.loads(path.read_text("utf-8-sig")).get("openrouter_api_key")
    except FileNotFoundError:
        return "missing", None
    except (OSError, ValueError):
        return "unreadable", None
    if not isinstance(value, str) or value.strip() in ("", PLACEHOLDER):
        return "missing", None
    return "ready", SecretStr(value.strip())
