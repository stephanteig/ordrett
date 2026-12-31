"""The transcript library: <library>/<project>/<timeline>/<date time model>/."""

import fcntl
import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from . import subtitles
from .config import LIBRARY as LIBRARY
from .config import OrdrettError
from .timecode import shift, true_fps

ORIGINAL = "transcript.original.json"  # the model's own text, kept from the first correction on

NO_TIMELINE = (
    "This transcript comes from a file, not a timeline. "
    "Import the subtitles.srt in its folder in DaVinci Resolve instead."
)


def safe(name: str) -> str:
    return re.sub(r'[/\\:*?"<>|\x00-\x1f]+', "-", name).strip(" .") or "Untitled"


def new_folder(project: str, timeline: str, model_id: str, now: datetime) -> Path:
    base = LIBRARY / safe(project) / safe(timeline) / f"{now:%Y-%m-%d %H.%M.%S} {model_id}"
    base.mkdir(parents=True)
    return base


def _clock(seconds: float) -> str:
    s = round(seconds)
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}"


def _save(file: Path, text: str) -> None:
    """Replace the file in one step, so an interrupted save never leaves half a file."""
    part = file.with_name(f".{file.name}.part")
    part.write_text(text, encoding="utf-8")
    part.replace(file)


def write(folder: Path, meta: dict[str, Any], segments: list[dict[str, Any]]) -> None:
    """Write all of a transcript's files.

    Meta needs: project, timeline, fps, range_start_timecode, range_end_timecode, model, language, created
    and duration. A transcript of a file also has source, the file's path.
    """
    fps = meta["fps"]
    for s in segments:
        s["timecode"] = shift(meta["range_start_timecode"], round(s["start"] * true_fps(fps)), fps)
    counted = (
        "Timecodes count from the start of the file, as hours:minutes:seconds:frames."
        if meta.get("source")
        else "Timecodes are DaVinci Resolve timeline timecodes."
    )
    kept = [s for s in segments if s["text"]]  # a line emptied by hand is left out
    lines = [
        f"# {meta['timeline']}",
        "",
        f"- File: {meta['timeline']}" if meta.get("source") else f"- Project: {meta['project']}",
        f"- Range: {meta['range_start_timecode']} to {meta['range_end_timecode']} "
        f"({_clock(meta['duration'])}, {fps:g} fps)",
        f"- Language: {meta['language']}",
        f"- Model: {meta['model']}",
        f"- Transcribed: {meta['created']}",
        *([f"- Corrected by hand: {meta['edited']}"] if meta.get("edited") else []),
        "",
        f"{counted} The text is machine transcribed and may contain errors.",
        "",
    ]
    lines += [f"[{s['timecode']}] {s['text']}  " for s in kept] or ["No speech was found."]
    _save(folder / "transcript.md", "\n".join(lines) + "\n")
    _save(folder / "transcript.txt", "\n".join(s["text"] for s in kept) + "\n")
    _save(
        folder / "subtitles.srt",
        subtitles.srt(subtitles.build(segments, subtitles.Options(), true_fps(fps)), true_fps(fps)),
    )
    # Written last: its presence marks the folder as complete.
    _save(
        folder / "transcript.json", json.dumps({**meta, "segments": segments}, ensure_ascii=False, indent=1)
    )


def audio(folder: Path) -> Path:
    """The saved audio, in the format chosen when it was transcribed. The file may be gone."""
    small = folder / "audio.mp3"
    return small if small.exists() else folder / "audio.flac"


def read(folder: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((folder / "transcript.json").read_text(encoding="utf-8"))
    return data


@contextmanager
def _locked(folder: Path) -> Iterator[None]:
    """The window and the TUI may be open at the same time."""
    handle = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


def correct(folder: Path, index: int, before: str, text: str) -> None:
    """Replace the text of one line and rewrite the transcript's files.

    before is the text the user was shown. An empty text leaves the line out; it can be typed in again.
    Timings always come from the original, so several corrections of a line do not wear them down.
    """
    text = " ".join(text.split())
    with _locked(folder):
        data = read(folder)
        segments = data.pop("segments")
        if not 0 <= index < len(segments) or segments[index]["text"] != before:
            raise OrdrettError("This line has been changed somewhere else. Open the transcript again.")
        if text == before:
            return
        original = folder / ORIGINAL
        if not original.exists():
            _save(original, (folder / "transcript.json").read_text(encoding="utf-8"))
        first = json.loads(original.read_text(encoding="utf-8"))["segments"][index]
        segments[index] = {**first, "text": text}
        if text and text != first["text"]:
            segments[index]["words"] = subtitles.retime(first, text)
        write(folder, {**data, "edited": datetime.now().isoformat(timespec="seconds")}, segments)


def entries() -> list[dict[str, Any]]:
    found = []
    for f in LIBRARY.glob("*/*/*/transcript.json"):
        data = json.loads(f.read_text(encoding="utf-8"))
        found.append(
            {
                "id": str(f.parent.relative_to(LIBRARY)),
                "path": str(f.parent),
                **{k: data[k] for k in ("project", "timeline", "model", "language", "created", "duration")},
            }
        )
    return sorted(found, key=lambda e: e["created"], reverse=True)


def folder(entry_id: str) -> Path:
    path = (LIBRARY / entry_id).resolve()
    if not path.is_relative_to(LIBRARY.resolve()) or not (path / "transcript.json").exists():
        raise OrdrettError("That transcript was not found.")
    return path
