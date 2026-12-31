"""Timeline to transcript: export from Resolve, compress, transcribe, save."""

import shutil
import subprocess
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from . import library, models, resolve, subtitles, timecode, transcribe
from .config import TMP, OrdrettError, ffmpeg


def frame_range(info: dict[str, Any], start_tc: str | None, end_tc: str | None) -> tuple[int, int]:
    """Absolute timeline frames as first and last, both inclusive. end_tc is exclusive."""
    zero = timecode.to_frames(info["start_timecode"], info["fps"])

    def frame(tc: str) -> int:
        try:
            return int(info["start_frame"] + timecode.to_frames(tc, info["fps"]) - zero)
        except ValueError as e:
            raise OrdrettError(f"{tc} is not a timecode. Use HH:MM:SS:FF.") from e

    first = frame(start_tc) if start_tc else info["start_frame"]
    last = (frame(end_tc) if end_tc else info["end_frame"]) - 1
    if not info["start_frame"] <= first <= last < info["end_frame"]:
        raise OrdrettError(f"The range must lie within {info['start_timecode']} to {info['end_timecode']}.")
    return first, last


def run(
    model_id: str,
    language: str | None,
    start_tc: str | None = None,
    end_tc: str | None = None,
    emit: Callable[[str, float], None] = lambda stage, progress: None,
) -> Path:
    model = models.path(model_id)  # fail before touching Resolve
    ff = ffmpeg()
    app = resolve.connect()
    project, timeline = resolve.current(app)
    info = resolve.describe(project, timeline)
    if info["end_frame"] <= info["start_frame"]:
        raise OrdrettError(f"The timeline {info['timeline']} is empty.")
    first, last = frame_range(info, start_tc, end_tc)
    TMP.mkdir(parents=True, exist_ok=True)
    folder = None
    with tempfile.TemporaryDirectory(dir=TMP) as tmp:
        try:
            emit("export", 0)
            wav = resolve.export_audio(
                app, project, timeline, Path(tmp), first, last, lambda p: emit("export", p)
            )
            created = datetime.now()
            folder = library.new_folder(info["project"], info["timeline"], model_id, created)
            audio = folder / "audio.flac"
            done = subprocess.run(
                [ff, "-v", "error", "-i", str(wav), "-ac", "1", "-ar", "16000", str(audio)],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
            )
            if done.returncode:
                raise OrdrettError(f"ffmpeg could not read the exported audio: {done.stderr.strip()}")
            emit("transcribe", 0)
            result = transcribe.run(audio, model, language, lambda p: emit("transcribe", p))
            offset = first - info["start_frame"]
            library.write(
                folder,
                {
                    "project": info["project"],
                    "timeline": info["timeline"],
                    "fps": info["fps"],
                    "range_start_timecode": resolve.shift(info["start_timecode"], offset, info["fps"]),
                    "range_end_timecode": resolve.shift(
                        info["start_timecode"], offset + last - first + 1, info["fps"]
                    ),
                    "timeline_end_timecode": info["end_timecode"],
                    "duration": (last - first + 1) / resolve.true_fps(info["fps"]),
                    "model": model_id,
                    "language": result["language"],
                    "created": created.isoformat(timespec="seconds"),
                },
                result["segments"],
            )
        except BaseException:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)  # created by this run, incomplete
            raise
    return folder


def add_subtitles(folder: Path, options: subtitles.Options) -> str:
    """Put a saved transcript on a new subtitle track in the timeline it came from."""
    data = library.read(folder)
    if not any(s["text"] for s in data["segments"]):
        raise OrdrettError("This transcript has no text to add.")
    app = resolve.connect()
    project, timeline = resolve.find_timeline(app, data["project"], data["timeline"])
    info = resolve.describe(project, timeline)
    first = frame_range(info, data["range_start_timecode"], None)[0]
    fps = resolve.true_fps(info["fps"])
    blocks = subtitles.build(data["segments"], options, fps)
    first += blocks[0]["start"]
    TMP.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=TMP) as tmp:
        file = Path(tmp) / "Ordrett.srt"
        file.write_text(subtitles.srt(blocks, fps), encoding="utf-8")
        track, enabled = resolve.add_subtitle_track(project, timeline, file, first, len(blocks))
    message = f"Added {len(blocks)} subtitles to {data['timeline']}, on subtitle track {track}."
    if not enabled:
        message += (
            " The track is off because there are other subtitle tracks. "
            "Turn it on in DaVinci Resolve to see it."
        )
    if info["end_timecode"] != data.get("timeline_end_timecode", data["range_end_timecode"]):
        message += " The timeline's length has changed since it was transcribed, so check the timing."
    return message
