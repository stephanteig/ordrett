"""Runs the CLI in the background for the window and the TUI.

Jobs run as child processes. That keeps the interface responsive, frees GPU memory after each
job, and lets Cancel stop a job while its cleanup in Resolve still runs.
"""

import json
import subprocess
import sys
import threading
from pathlib import Path

from .config import OrdrettError

CLI = [sys.executable, "-m", "ordrett.cli"]
FINAL = ("done", "error", "cancelled")


class Jobs:
    """One job at a time: Resolve and the GPU are both shared."""

    def __init__(self, log: Path | None = None):
        self.log = log  # where a job's stderr goes; None leaves it on this process's stderr
        self.lock = threading.Lock()
        self.process = None
        self.state = {"stage": "idle"}

    def start(self, kind: str, args: list[str]):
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

    def _follow(self, process, kind):
        last = None
        for line in process.stdout:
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
        return bool(self.process) and self.process.poll() is None

    def cancel(self, wait=False):
        if self.running():
            self.process.terminate()
            if wait:
                self.process.wait()


def read_timeline() -> dict:
    """The timeline open in Resolve. Connecting can take 30 s when Resolve is busy."""
    try:
        r = subprocess.run(
            [*CLI, "timeline", "--json"],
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
    return json.loads(r.stdout)
