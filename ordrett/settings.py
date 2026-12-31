"""What the app remembers between runs: how audio is saved, which model, and which transcripts are open."""

import json
from typing import Any

from .config import SUPPORT, OrdrettError

FILE = SUPPORT / "settings.json"
AUDIO_FORMATS = ("flac", "mp3")
# tabs is a list of transcript ids, or None before the first run, and tab is the one shown.
DEFAULTS: dict[str, Any] = {"audio": "flac", "model": None, "tabs": None, "tab": None}


def read() -> dict[str, Any]:
    """Every setting, with the default for one that is missing or damaged."""
    try:
        found = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        found = {}
    found = found if isinstance(found, dict) else {}
    return {
        key: found[key] if key in found and _valid(key, found[key]) else default
        for key, default in DEFAULTS.items()
    }


def _valid(key: str, value: object) -> bool:
    if key == "audio":
        return value in AUDIO_FORMATS
    if key == "tabs":
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    return key in ("model", "tab") and (value is None or isinstance(value, str))


def update(changes: dict[str, Any]) -> None:
    if not all(_valid(key, value) for key, value in changes.items()):
        raise OrdrettError("Invalid settings.")
    FILE.parent.mkdir(parents=True, exist_ok=True)
    part = FILE.with_name(f".{FILE.name}.part")
    part.write_text(json.dumps({**read(), **changes}, ensure_ascii=False), encoding="utf-8")
    part.replace(FILE)
