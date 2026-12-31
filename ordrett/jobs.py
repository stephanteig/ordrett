"""Runs the CLI in the background for the window and the TUI.

Jobs run as child processes. That keeps the interface responsive, frees GPU memory after each
job, and lets Cancel stop a job while its cleanup in Resolve still runs.
"""

import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from .config import OrdrettError

CLI = [sys.executable, "-m", "ordrett.cli"]
FINAL = ("done", "error", "cancelled")


class Jobs:
    """One job at a time: Resolve and the GPU are both shared."""

    def __init__(self, log: Path | None = None) -> None:
        self.log = log  # where a job's stderr goes; None leaves it on this process's stderr
        self.lock = threading.Lock()
        self.process: subprocess.Popen[str] | None = None
        self.state: dict[str, Any] = {"stage": "idle"}

    def start(self, kind: str, args: list[str]) -> None:
        with self.lock:
            if self.running():
                raise OrdrettError("Something is already running.")
            self.state = {"stage": "starting", "kind": kind, "progress": 0}
            errors = None
            if self.log:
                self.log.parent.mkdir(parents=True, exist_ok=True)
                errors = self.log.open("w", encoding="utf-8")
            try:
                self.process = subprocess.Popen(
                    [*CLI, *args, "--events"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=errors,
                    encoding="utf-8",
                )
            finally:
                if errors:
                    errors.close()  # the child has its own copy
        threading.Thread(target=self._follow, args=(self.process, kind), daemon=True).start()

    def _follow(self, process: subprocess.Popen[str], kind: str) -> None:
        last = None
        for line in process.stdout or ():
            try:
                state = {"kind": kind, **json.loads(line)}
            except (json.JSONDecodeError, TypeError):
                continue  # a library printed something
            if state["stage"] in FINAL:
                last = state  # held back until the process is gone, so a new job can start at once
            else:
                self.state = state
        process.wait()
        self.state = last or {"kind": kind, "stage": "error", "message": "The job stopped unexpectedly."}

    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def cancel(self, wait: bool = False) -> None:
        if self.process and self.running():
            self.process.terminate()
            if wait:
                self.process.wait()


def read_timeline(clips: bool = False) -> dict[str, Any]:
    """The timeline open in Resolve. Connecting can take 30 s when Resolve is busy."""
    try:
        r = subprocess.run(
            [*CLI, "timeline", "--json", *(["--clips"] if clips else [])],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            timeout=60,
        )
    except subprocess.TimeoutExpired as e:
        raise OrdrettError("DaVinci Resolve did not answer. Is a dialog open in it?") from e
    if r.returncode:
        raise OrdrettError(
            r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "Could not read the timeline."
        )
    timeline: dict[str, Any] = json.loads(r.stdout)
    return timeline
