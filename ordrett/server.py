"""The app window: a page served on 127.0.0.1 that runs the CLI in the background.

Jobs run as child processes. That keeps the window responsive, frees GPU memory after each
job, and lets Cancel stop a job while its cleanup in Resolve still runs.
"""
import json
import secrets
import subprocess
import sys
import threading
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import library, models, subtitles
from .config import OrdrettError
from .resolve import true_fps

PAGE = Path(__file__).parent / "web/index.html"
CLI = [sys.executable, "-m", "ordrett.cli"]


class Jobs:
    """One job at a time: Resolve and the GPU are both shared."""

    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.state = {"stage": "idle"}

    def start(self, kind: str, args: list[str]):
        with self.lock:
            if self.process and self.process.poll() is None:
                raise OrdrettError("Something is already running.")
            self.state = {"stage": "starting", "kind": kind, "progress": 0}
            self.process = subprocess.Popen([*CLI, *args, "--events"], stdout=subprocess.PIPE, encoding="utf-8")
        threading.Thread(target=self._follow, args=(self.process, kind), daemon=True).start()

    def _follow(self, process, kind):
        for line in process.stdout:
            try:
                self.state = {"kind": kind, **json.loads(line)}
            except json.JSONDecodeError:
                print(line, end="", file=sys.stderr)
        process.wait()
        if self.state["stage"] not in ("done", "error", "cancelled"):
            self.state = {"kind": kind, "stage": "error", "message": "The job stopped unexpectedly."}

    def cancel(self, wait=False):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            if wait:
                self.process.wait()


jobs = Jobs()


def timeline() -> dict:
    try:
        r = subprocess.run([*CLI, "timeline", "--json"], capture_output=True, encoding="utf-8", timeout=60)  # connecting can take 30 s when Resolve is busy
    except subprocess.TimeoutExpired as e:
        raise OrdrettError("DaVinci Resolve did not answer. Is a dialog open in it?") from e
    if r.returncode:
        raise OrdrettError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "Could not read the timeline.")
    return json.loads(r.stdout)


def transcript(entry_id: str) -> dict:
    folder = library.folder(entry_id)
    data = json.loads((folder / "transcript.json").read_text(encoding="utf-8"))
    return {
        **{k: v for k, v in data.items() if k != "segments"},
        "id": entry_id,
        "path": str(folder / "transcript.md"),
        "markdown": (folder / "transcript.md").read_text(encoding="utf-8"),
        "segments": [{"timecode": s["timecode"], "text": s["text"]} for s in data["segments"]],
    }


def _options(body: dict) -> subtitles.Options:
    given = body.get("options")
    try:
        return subtitles.Options(**given)
    except TypeError as e:
        raise OrdrettError("Invalid subtitle settings.") from e


def preview(entry_id: str, options: subtitles.Options) -> dict:
    data = json.loads((library.folder(entry_id) / "transcript.json").read_text(encoding="utf-8"))
    fps = true_fps(data["fps"])
    blocks = subtitles.build(data["segments"], options, fps)
    return {"count": len(blocks), "blocks": [
        {"start": b["start"] / fps, "end": b["end"] / fps, "text": b["text"]} for b in blocks[:40]]}


def _choice(value, allowed=None) -> str:
    if not isinstance(value, str) or value.startswith("-") or (allowed and value not in allowed):
        raise OrdrettError("Invalid request.")
    return value


def _post(path: str, body: dict):
    if path == "/api/transcribe":
        model = _choice(body.get("model"), {m["id"] for m in models.catalog()})
        language = _choice(body.get("language"), {"no", "nn", "en", "auto"})
        jobs.start("transcribe", ["transcribe", "--model", model, "--language", language])
    elif path == "/api/download":
        jobs.start("download", ["models", "download", _choice(body.get("model"), models.DEFAULTS)])
    elif path == "/api/subtitles":
        options = _options(body)
        flags = [part for key, value in asdict(options).items() for part in (f"--{key}", str(value))]
        jobs.start("subtitles", ["subtitles", str(library.folder(_choice(body.get("id")))), *flags])
        subtitles.save(options)
    elif path == "/api/preview":
        return preview(_choice(body.get("id")), _options(body))
    elif path == "/api/cancel":
        jobs.cancel()
    elif path == "/api/reveal":
        subprocess.run(["open", "-R", str(library.folder(_choice(body.get("id"))) / "transcript.md")], check=False)
    else:
        return None
    return {"ok": True}


class Handler(BaseHTTPRequestHandler):
    token = ""

    def log_message(self, *_):
        pass

    def _send(self, status, body: bytes, kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, data):
        self._send(status, json.dumps(data, ensure_ascii=False).encode())

    def _allowed(self) -> bool:
        """Other websites open in a browser must not reach this server."""
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return False
        return not self.path.startswith("/api/") or secrets.compare_digest(self.headers.get("X-Ordrett", ""), self.token)

    def _answer(self, action):
        if not self._allowed():
            return self._json(403, {"error": "Not allowed."})
        try:
            data = action()
        except OrdrettError as e:
            return self._json(400, {"error": str(e)})
        return self._json(404, {"error": "Not found."}) if data is None else self._json(200, data)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/" and self._allowed():
            return self._send(200, PAGE.read_text(encoding="utf-8").replace("{{TOKEN}}", self.token).encode(), "text/html")
        routes = {
            "/api/timeline": timeline,
            "/api/models": models.catalog,
            "/api/transcripts": library.entries,
            "/api/subtitle-settings": lambda: asdict(subtitles.saved()),
            "/api/job": lambda: jobs.state,
            "/api/transcript": lambda: transcript(parse_qs(url.query).get("id", [""])[0]),
        }
        self._answer(routes.get(url.path, lambda: None))

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(min(length, 100_000))

        def action():
            try:
                body = json.loads(raw or b"{}")
            except ValueError as e:
                raise OrdrettError("Invalid request.") from e
            return _post(self.path, body if isinstance(body, dict) else {})

        self._answer(action)


def main(window=True, port=0):
    Handler.token = secrets.token_urlsafe(24)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        if window:
            import webview
            threading.Thread(target=server.serve_forever, daemon=True).start()
            webview.create_window("Ordrett", url, width=1180, height=780, min_size=(820, 560), background_color="#120d1c")
            webview.start()
        else:
            print(url, flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        jobs.cancel(wait=True)
