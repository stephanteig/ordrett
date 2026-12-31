"""Timeline or file to transcript: get the audio, transcribe, save."""

import shutil
import subprocess
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from . import library, media, models, resolve, subtitles, timecode, transcribe
from .config import TMP, OrdrettError, ffmpeg


def frame_range(
    info: dict[str, Any], start_tc: str | None, end_tc: str | None, stop_at_end: bool = False
) -> tuple[int, int]:
    """Absolute timeline frames as first and last, both inclusive. end_tc is exclusive.

    With stop_at_end, an end_tc after the end means the end.
    """
    zero = timecode.to_frames(info["start_timecode"], info["fps"])

    def frame(tc: str) -> int:
        try:
            return int(info["start_frame"] + timecode.to_frames(tc, info["fps"]) - zero)
        except ValueError as e:
            raise OrdrettError(f"{tc} is not a timecode. Use HH:MM:SS:FF.") from e

    first = frame(start_tc) if start_tc else info["start_frame"]
    last = (frame(end_tc) if end_tc else info["end_frame"]) - 1
    if stop_at_end:
        last = min(last, info["end_frame"] - 1)
    if not info["start_frame"] <= first <= last < info["end_frame"]:
        raise OrdrettError(f"The range must lie within {info['start_timecode']} to {info['end_timecode']}.")
    return first, last


Emit = Callable[[str, float], None]


def run(
    model_id: str,
    language: str | None,
    start_tc: str | None = None,
    end_tc: str | None = None,
    emit: Emit = lambda stage, progress: None,
    audio_format: str = "flac",
) -> Path:
    """Transcribe the timeline open in Resolve."""
    model = models.path(model_id)  # fail before touching Resolve
    ff = ffmpeg()
    app = resolve.connect()
    project, timeline = resolve.current(app)
    info = resolve.describe(project, timeline)
    if info["end_frame"] <= info["start_frame"]:
        raise OrdrettError(f"The timeline {info['timeline']} is empty.")
    first, last = frame_range(info, start_tc, end_tc)
    TMP.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=TMP) as tmp:
        emit("export", 0)
        wav = resolve.export_audio(
            app, project, timeline, Path(tmp), first, last, lambda p: emit("export", p)
        )
        audio = Path(tmp) / "audio.flac"
        done = subprocess.run(
            [ff, "-v", "error", "-i", str(wav), "-ac", "1", "-ar", "16000", str(audio)],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        if done.returncode:
            raise OrdrettError(f"ffmpeg could not read the exported audio: {done.stderr.strip()}")
        end = {"timeline_end_timecode": info["end_timecode"]}
        return _transcribe(audio, model, language, info, first, last, end, emit, audio_format)


def run_file(
    path: str | Path,
    model_id: str,
    language: str | None,
    start_tc: str | None = None,
    end_tc: str | None = None,
    emit: Emit = lambda stage, progress: None,
    audio_format: str = "flac",
) -> Path:
    """Transcribe a video or audio file. The file itself is only read."""
    model = models.path(model_id)
    file = media.describe(path)
    TMP.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=TMP) as tmp:
        emit("file", 0)
        audio = Path(tmp) / "audio.flac"
        media.extract(file, audio)
        info = media.as_timeline(file, audio)
        if not info["end_frame"]:
            raise OrdrettError(f"{file['name']} has no sound.")
        first, last = frame_range(
            info, start_tc, end_tc, stop_at_end=True
        )  # sound may end before the picture
        if start_tc or end_tc:
            whole = audio.rename(Path(tmp) / "whole.flac")
            fps = timecode.true_fps(info["fps"])
            media.cut(whole, audio, first / fps, (last - first + 1) / fps)
        return _transcribe(
            audio, model, language, info, first, last, {"source": file["path"]}, emit, audio_format
        )


def _transcribe(
    audio: Path,
    model: Path,
    language: str | None,
    info: dict[str, Any],
    first: int,
    last: int,
    extra: dict[str, Any],
    emit: Emit,
    audio_format: str,
) -> Path:
    """Run the model on frames first..last, and save the result and the audio in the library."""
    created = datetime.now()
    folder = library.new_folder(info["project"], info["timeline"], model.name, created)
    try:
        kept = Path(shutil.move(audio, folder / "audio.flac"))
        emit("transcribe", 0)
        result = transcribe.run(kept, model, language, lambda p: emit("transcribe", p))
        if audio_format == "mp3":  # after the model, which always hears the full quality
            media.compress(kept)
        fps, start_tc, offset = info["fps"], info["start_timecode"], first - info["start_frame"]
        library.write(
            folder,
            {
                "project": info["project"],
                "timeline": info["timeline"],
                "fps": fps,
                "range_start_timecode": timecode.shift(start_tc, offset, fps),
                "range_end_timecode": timecode.shift(start_tc, offset + last - first + 1, fps),
                **extra,
                "duration": (last - first + 1) / timecode.true_fps(fps),
                "model": model.name,
                "language": result["language"],
                "created": created.isoformat(timespec="seconds"),
            },
            result["segments"],
        )
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)  # created by this run, incomplete
        raise
    return folder


def add_subtitles(folder: Path, options: subtitles.Options) -> str:
    """Put a saved transcript on a new subtitle track in the timeline it came from."""
    data = library.read(folder)
    if data.get("source"):
        raise OrdrettError(library.NO_TIMELINE)
    if not any(s["text"] for s in data["segments"]):
        raise OrdrettError("This transcript has no text to add.")
    app = resolve.connect()
    project, timeline = resolve.find_timeline(app, data["project"], data["timeline"])
    info = resolve.describe(project, timeline)
    first = frame_range(info, data["range_start_timecode"], None)[0]
    fps = timecode.true_fps(info["fps"])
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
