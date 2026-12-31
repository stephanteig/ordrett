"""Paths and small shared helpers."""

import os
import shutil
from collections.abc import Callable
from pathlib import Path

SUPPORT = Path.home() / "Library/Application Support/Ordrett"
MODELS = Path(os.environ.get("ORDRETT_MODELS", SUPPORT / "models"))
LIBRARY = Path(os.environ.get("ORDRETT_LIBRARY", Path.home() / "Documents/Ordrett"))
TMP = SUPPORT / "tmp"
LOG = SUPPORT / "tui.log"
Progress = Callable[[float], None]  # called with 0 to 1
LANGUAGES = {
    "no": "Norwegian (Bokmål)",
    "nn": "Norwegian (Nynorsk)",
    "en": "English",
    "sv": "Swedish",
    "auto": "Detect automatically",
}


class OrdrettError(Exception):
    """An error whose message is meant to be read by the user."""


def ffmpeg() -> str:
    """Find ffmpeg, also when started from Finder where PATH lacks Homebrew."""
    for folder in ("/opt/homebrew/bin", "/usr/local/bin"):
        if folder not in os.environ.get("PATH", "").split(os.pathsep):
            os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + folder
    path = shutil.which("ffmpeg")
    if not path:
        raise OrdrettError("ffmpeg was not found. Install it with: brew install ffmpeg")
    return path
