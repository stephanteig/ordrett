"""Plays a transcript's audio for the TUI, with ffplay, which comes with ffmpeg."""

import re
import shutil
import subprocess
import threading
from io import BufferedReader
from pathlib import Path
from typing import cast

from .config import OrdrettError, ffmpeg


class Player:
    def __init__(self) -> None:
        self.position = 0.0  # seconds, as reported by ffplay
        self.process: subprocess.Popen[bytes] | None = None

    def play(self, file: Path, at: float, until: float | None = None) -> None:
        self.stop()
        ffmpeg()  # also makes sure Homebrew is on PATH
        ffplay = shutil.which("ffplay")
        if not ffplay:
            raise OrdrettError("ffplay was not found. Install it with: brew install ffmpeg")
        if not file.exists():
            raise OrdrettError("The audio for this transcript is gone.")
        self.position = max(at, 0.0)
        length = [] if until is None else ["-t", f"{until - self.position:.3f}"]
        self.process = subprocess.Popen(
            [
                ffplay,
                "-hide_banner",
                "-loglevel",
                "error",
                "-stats",
                "-nodisp",
                "-autoexit",
                "-ss",
                f"{self.position:.3f}",
                *length,
                str(file),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        threading.Thread(target=self._follow, args=(self.process,), daemon=True).start()

    def _follow(self, process: subprocess.Popen[bytes]) -> None:
        text = b""
        output = cast(BufferedReader, process.stderr)
        while part := output.read1(4096):
            text = (text + part)[-4096:]
            clock = re.findall(rb"([\d.]+) M-A:", text)
            if clock and process is self.process:
                self.position = float(clock[-1])
        process.wait()

    def playing(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def stop(self) -> None:
        process, self.process = self.process, None
        if process and process.poll() is None:
            process.terminate()
            process.wait()
