"""Reads the sound of the user's own video and audio files, with ffmpeg."""

import json
import math
import re
import shutil
import subprocess
from functools import cache
from pathlib import Path
from typing import Any

from .config import OrdrettError, ffmpeg
from .timecode import from_frames, true_fps

RATES = (23.976, 24, 25, 29.97, 30, 47.952, 48, 50, 59.94, 60, 100, 119.88, 120)
AUDIO_FPS = 25.0  # sound has no frames, and at a whole rate the timecodes follow the clock
WAVE_RATE = 4000  # samples a second, enough to draw


def _run(tool: str, *args: str) -> subprocess.CompletedProcess[str]:
    # Only local files are read, also when a playlist points somewhere else.
    return subprocess.run(
        [tool, "-v", "error", "-protocol_whitelist", "file", *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )


def _probe(file: Path) -> dict[str, Any]:
    ffmpeg()  # also makes sure Homebrew is on PATH
    tool = shutil.which("ffprobe")
    if not tool:
        raise OrdrettError("ffprobe was not found. Install it with: brew install ffmpeg")
    done = _run(tool, "-of", "json", "-show_streams", "-show_format", str(file))
    if done.returncode:
        raise OrdrettError(f"{file.name} could not be read as video or audio.")
    data: dict[str, Any] = json.loads(done.stdout)
    return data


@cache
def _readable() -> frozenset[str]:
    """The sound formats this ffmpeg can decode. Some, such as Apple's spatial audio, it only recognises."""
    done = subprocess.run(
        [ffmpeg(), "-v", "error", "-codecs"], stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8"
    )
    return frozenset(re.findall(r"(?m)^ D.A\S* (\S+)", done.stdout))


def _fps(stream: dict[str, Any]) -> float:
    """The nearest usual frame rate. Phones and screen recordings vary a little around it."""
    for key in ("avg_frame_rate", "r_frame_rate"):
        top, _, bottom = stream.get(key, "").partition("/")
        if top.isdigit() and bottom.isdigit() and int(top) and int(bottom):
            rate = int(top) / int(bottom)
            nearest = min(RATES, key=lambda r: abs(r - rate))
            if abs(nearest - rate) / rate < 0.0005:
                return float(nearest)
    return AUDIO_FPS


def describe(path: str | Path) -> dict[str, Any]:
    """What a file holds: name, path, video, fps, tracks, and duration when the file says it.

    tracks are the numbers of the audio tracks that can be read. An iPhone video has the same sound
    twice, as stereo and as spatial audio, and only the first can.
    """
    file = Path(path).expanduser().resolve()
    if not file.is_file():
        raise OrdrettError(f"The file was not found: {file}")
    data = _probe(file)
    streams = data.get("streams", [])
    sound = [s for s in streams if s["codec_type"] == "audio"]
    tracks = [i for i, s in enumerate(sound) if s.get("codec_name") in _readable()]
    video = [s for s in streams if s["codec_type"] == "video" and not s["disposition"].get("attached_pic")]
    if sound and not tracks:
        raise OrdrettError(f"The sound in {file.name} is in a format that ffmpeg cannot read.")
    if not tracks:
        raise OrdrettError(f"{file.name} has no sound.")
    return {
        "name": file.name,
        "path": str(file),
        "video": bool(video),
        "fps": _fps(video[0]) if video else AUDIO_FPS,
        "tracks": tracks,
        "duration": float(data.get("format", {}).get("duration") or 0),
    }


def _mix(tracks: list[int]) -> str:
    """The ffmpeg filter that puts all the tracks together, starting where the picture starts."""
    each = "".join(f"[0:a:{i}]aresample=async=1:first_pts=0[a{i}];" for i in tracks)
    joined = "".join(f"[a{i}]" for i in tracks)
    return f"{each}{joined}amix=inputs={len(tracks)}:normalize=0,alimiter=limit=0.97:level=false[out]"


def extract(info: dict[str, Any], target: Path) -> None:
    """Save all of the file's sound as 16 kHz mono, starting where the picture starts."""
    done = _run(
        ffmpeg(), "-i", info["path"], "-filter_complex", _mix(info["tracks"]), "-map", "[out]",
        "-ac", "1", "-ar", "16000", str(target),
    )  # fmt: skip
    if done.returncode:
        reason = (done.stderr.strip().splitlines() or ["no reason given"])[-1]
        raise OrdrettError(f"ffmpeg could not read the sound in {info['name']}: {reason}")


def wave(info: dict[str, Any], parts: int = 1200) -> dict[str, Any]:
    """The shape of the file's sound: the loudest point, 0 to 100, in each stretch of so many seconds."""
    import numpy as np

    size = max(1, math.ceil(info["duration"] * WAVE_RATE / parts))
    peaks = []
    with subprocess.Popen(
        [ffmpeg(), "-v", "error", "-protocol_whitelist", "file", "-i", info["path"],
         "-filter_complex", _mix(info["tracks"]), "-map", "[out]",
         "-ac", "1", "-ar", str(WAVE_RATE), "-f", "s16le", "pipe:1"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as process:  # fmt: skip
        while process.stdout and (part := process.stdout.read(size * 2)):
            sound = np.frombuffer(part[: len(part) // 2 * 2], np.int16).astype(np.int32)
            peaks.append(int(np.abs(sound).max(initial=0) * 100 // 32768))
    if process.returncode or not peaks:
        raise OrdrettError(f"ffmpeg could not read the sound in {info['name']}.")
    return {"seconds": size / WAVE_RATE, "peaks": peaks}


def cut(source: Path, target: Path, start: float, length: float) -> None:
    """Copy a part of the extracted sound."""
    if _run(
        ffmpeg(), "-i", str(source), "-ss", f"{start:.4f}", "-t", f"{length:.4f}", str(target)
    ).returncode:
        raise OrdrettError("That part of the file could not be read.")


def as_timeline(info: dict[str, Any], audio: Path) -> dict[str, Any]:
    """The file described like a timeline that starts at 00:00:00:00, as long as its sound."""
    length = float(_probe(audio)["format"].get("duration") or 0)
    frames = math.ceil(length * true_fps(info["fps"]))
    return {
        "project": "Files",
        "timeline": info["name"],
        "fps": info["fps"],
        "start_frame": 0,
        "end_frame": frames,  # exclusive
        "start_timecode": from_frames(0, info["fps"]),
        "end_timecode": from_frames(frames, info["fps"]),
    }


def compress(audio: Path) -> None:
    """Replace a FLAC with an MP3, about 70 % smaller. If that fails, the FLAC stays."""
    small = audio.with_suffix(".mp3")
    done = subprocess.run(
        [ffmpeg(), "-v", "error", "-i", str(audio), "-c:a", "libmp3lame", "-b:a", "48k", str(small)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
    )
    (small if done.returncode else audio).unlink(missing_ok=True)
