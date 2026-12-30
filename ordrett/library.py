"""The transcript library: <library>/<project>/<timeline>/<date time model>/."""
import json
import re
from datetime import datetime
from pathlib import Path

from . import subtitles
from .config import LIBRARY, OrdrettError
from .resolve import shift, true_fps


def safe(name: str) -> str:
    return re.sub(r'[/\\:*?"<>|\x00-\x1f]+', "-", name).strip(" .") or "Untitled"


def new_folder(project: str, timeline: str, model_id: str, now: datetime) -> Path:
    base = LIBRARY / safe(project) / safe(timeline) / f"{now:%Y-%m-%d %H.%M.%S} {model_id}"
    base.mkdir(parents=True)
    return base


def _clock(seconds: float) -> str:
    s = round(seconds)
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}"


def write(folder: Path, meta: dict, segments: list[dict]):
    """meta needs: project, timeline, fps, range_start_timecode, range_end_timecode, model, language, created, duration."""
    fps = meta["fps"]
    for s in segments:
        s["timecode"] = shift(meta["range_start_timecode"], round(s["start"] * true_fps(fps)), fps)
    lines = [
        f"# {meta['timeline']}", "",
        f"- Project: {meta['project']}",
        f"- Range: {meta['range_start_timecode']} to {meta['range_end_timecode']} ({_clock(meta['duration'])}, {fps:g} fps)",
        f"- Language: {meta['language']}",
        f"- Model: {meta['model']}",
        f"- Transcribed: {meta['created']}", "",
        "Timecodes are DaVinci Resolve timeline timecodes. The text is machine transcribed and may contain errors.", "",
    ]
    lines += [f"[{s['timecode']}] {s['text']}  " for s in segments] or ["No speech was found."]
    (folder / "transcript.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / "transcript.txt").write_text("\n".join(s["text"] for s in segments) + "\n", encoding="utf-8")
    (folder / "subtitles.srt").write_text(subtitles.srt(subtitles.build(segments, subtitles.Options(), true_fps(fps)), true_fps(fps)), encoding="utf-8")
    # Written last: its presence marks the folder as complete.
    (folder / "transcript.json").write_text(json.dumps({**meta, "segments": segments}, ensure_ascii=False, indent=1), encoding="utf-8")


def entries() -> list[dict]:
    found = []
    for f in LIBRARY.glob("*/*/*/transcript.json"):
        data = json.loads(f.read_text(encoding="utf-8"))
        found.append({
            "id": str(f.parent.relative_to(LIBRARY)),
            "path": str(f.parent),
            **{k: data[k] for k in ("project", "timeline", "model", "language", "created", "duration")},
        })
    return sorted(found, key=lambda e: e["created"], reverse=True)


def folder(entry_id: str) -> Path:
    path = (LIBRARY / entry_id).resolve()
    if not path.is_relative_to(LIBRARY.resolve()) or not (path / "transcript.json").exists():
        raise OrdrettError("That transcript was not found.")
    return path
