"""The app window: a page served on 127.0.0.1 that runs the CLI in the background."""

import json
import mimetypes
import re
import secrets
import subprocess
import tempfile
import threading
import unicodedata
from collections.abc import Callable, Container
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, urlparse

from . import library, media, models, settings, subtitles
from .config import LANGUAGES, OrdrettError, ffmpeg
from .jobs import Jobs, read_timeline
from .timecode import to_frames, true_fps

WEB = Path(__file__).parent / "web"
PAGE = WEB / "index.html"
IMAGES = ("/logo.svg", "/favicon.svg")
jobs = Jobs()
# Opens the Mac's dialog for a file, or for a folder when True. Only when there is a window.
picker: Callable[[bool], str | None] | None = None


class Unpacked:
    """The open transcript's audio as WAV, in a temporary file.

    WebKit lands up to half a second off when it seeks in FLAC, and then the wrong word is highlighted.
    """

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.source: Path | None = None
        self.folder: tempfile.TemporaryDirectory[str] | None = None

    def get(self, source: Path) -> Path:
        with self.lock:
            if self.folder is None or self.source != source:
                self.clear()
                self.folder = tempfile.TemporaryDirectory(prefix="ordrett-")
                done = subprocess.run(
                    [ffmpeg(), "-v", "error", "-i", str(source), str(Path(self.folder.name) / "audio.wav")],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                )
                if done.returncode:
                    raise OrdrettError("The audio could not be read.")
                self.source = source
            return Path(self.folder.name) / "audio.wav"

    def clear(self) -> None:
        if self.folder:
            self.folder.cleanup()  # a player still reading the old file keeps it until it is done
        self.source = self.folder = None


unpacked = Unpacked()


def _video(data: dict[str, Any]) -> tuple[Path, str] | None:
    """The user's own video that a transcript was made from, and its type."""
    source = data.get("source") or ""
    kind = mimetypes.guess_type(source)[0] or ""
    return (Path(source), kind) if kind.startswith("video/") else None


def _showable(video: Path) -> str:
    """Whether the window can show a video. It plays one audio track, so several are left to our own mix."""
    if not video.is_file():
        return "missing"
    try:
        return "ready" if len(media.describe(str(video))["tracks"]) == 1 else "tracks"
    except OrdrettError:
        return "ready"  # the window finds out, and plays the sound instead


def transcript(entry_id: str) -> dict[str, Any]:
    folder = library.folder(entry_id)
    data = library.read(folder)
    video = _video(data)
    return {
        **{k: v for k, v in data.items() if k != "segments"},
        "id": entry_id,
        "path": str(folder / "transcript.md"),
        "markdown": (folder / "transcript.md").read_text(encoding="utf-8"),
        "segments": [
            {**{k: s[k] for k in ("timecode", "text", "start", "end")}, "words": subtitles.words(s)}
            for s in data["segments"]
        ],
        "audio": library.audio(folder).exists(),
        "video": video and _showable(video[0]),
        "video_start": to_frames(data["range_start_timecode"], data["fps"]) / true_fps(data["fps"]),
    }


def _options(body: dict[str, Any]) -> subtitles.Options:
    given: Any = body.get("options")
    try:
        return subtitles.Options(**given)
    except TypeError as e:
        raise OrdrettError("Invalid subtitle settings.") from e


def preview(entry_id: str, options: subtitles.Options) -> dict[str, Any]:
    data = library.read(library.folder(entry_id))
    fps = true_fps(data["fps"])
    blocks = subtitles.build(data["segments"], options, fps)
    return {
        "count": len(blocks),
        "blocks": [
            {"start": b["start"] / fps, "end": b["end"] / fps, "text": b["text"]} for b in blocks[:40]
        ],
    }


def _choice(value: object, allowed: Container[str] | None = None) -> str:
    if not isinstance(value, str) or value.startswith("-") or (allowed and value not in allowed):
        raise OrdrettError("Invalid request.")
    return value


def _file(value: object) -> dict[str, Any]:
    path = _choice(value)
    if not Path(path).is_absolute():
        raise OrdrettError("Invalid request.")
    return media.describe(path)


def _timecode(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"\d\d(:\d\d){2}[:;]\d\d", value):
        raise OrdrettError("Invalid request.")
    return value


def _post(path: str, body: dict[str, Any]) -> dict[str, Any] | None:
    if path == "/api/transcribe":
        model = _choice(body.get("model"), {m["id"] for m in models.catalog()})
        language = _choice(body.get("language"), LANGUAGES)
        file = [_file(body["file"])["path"]] if body.get("file") else []
        part = [x for key in ("from", "to") if body.get(key) for x in (f"--{key}", _timecode(body[key]))]
        jobs.start("transcribe", ["transcribe", *file, "--model", model, "--language", language, *part])
    elif path == "/api/file":
        return _file(body.get("path"))
    elif path == "/api/wave":
        return media.wave(_file(body.get("path")))
    elif path == "/api/choose":
        if not picker:
            raise OrdrettError("Choosing a file needs the app window. Or run: ordrett transcribe <file>")
        chosen = picker(False)
        return _file(chosen) if chosen else {}
    elif path == "/api/download":
        missing = {m["id"] for m in models.catalog() if not m["installed"]}
        jobs.start("download", ["models", "download", _choice(body.get("model"), missing)])
    elif path == "/api/model-folder":
        if not picker:
            raise OrdrettError("Choosing a folder needs the app window. Or run: ordrett models add <folder>")
        folder = picker(True)
        return models.check(folder) if folder else {}
    elif path == "/api/check-model":
        return models.check(_choice(body.get("source")))
    elif path == "/api/add-model":
        jobs.start("download", ["models", "add", _choice(body.get("source"))])
    elif path == "/api/remove-model":
        if jobs.running():
            raise OrdrettError("Wait until the running job is done.")
        models.remove(_choice(body.get("model")))
    elif path == "/api/subtitles":
        options = _options(body)
        flags = [part for key, value in asdict(options).items() for part in (f"--{key}", str(value))]
        jobs.start("subtitles", ["subtitles", str(library.folder(_choice(body.get("id")))), *flags])
        subtitles.save(options)
    elif path == "/api/preview":
        return preview(_choice(body.get("id")), _options(body))
    elif path == "/api/correct":
        line, before, text = (body.get(k) for k in ("line", "before", "text"))
        if type(line) is not int or not isinstance(before, str) or not isinstance(text, str):
            raise OrdrettError("Invalid request.")
        entry_id = _choice(body.get("id"))
        library.correct(library.folder(entry_id), line, before, text)
        return transcript(entry_id)
    elif path == "/api/settings":
        settings.update(body)
    elif path == "/api/cancel":
        jobs.cancel()
    elif path == "/api/reveal":
        subprocess.run(
            ["open", "-R", str(library.folder(_choice(body.get("id"))) / "transcript.md")], check=False
        )
    else:
        return None
    return {"ok": True}


class Handler(BaseHTTPRequestHandler):
    token = ""

    def log_message(self, *_: object) -> None:
        pass

    def _send(self, status: int, body: bytes, kind: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: object) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode())

    def _media(self, file: Path, kind: str) -> None:
        """Send a file, or the part a player asks for when it seeks."""
        size = file.stat().st_size
        first, last, status = 0, size - 1, 200
        asked = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if asked and any(asked.groups()):
            start, end = asked.groups()
            first = int(start) if start else max(size - int(end), 0)
            last = min(int(end), size - 1) if start and end else size - 1
            status = 206 if first <= last else 416
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Accept-Ranges", "bytes")
        if status == 416:
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if status == 206:
            self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        self.send_header("Content-Length", str(last - first + 1))
        self.end_headers()
        try:
            with file.open("rb") as f:
                f.seek(first)
                left = last - first + 1
                while left and (part := f.read(min(left, 1 << 18))):
                    self.wfile.write(part)
                    left -= len(part)
        except ConnectionError:
            pass  # the player seeks by dropping the connection

    def _allowed(self) -> bool:
        """Other websites open in a browser must not reach this server."""
        port = cast(HTTPServer, self.server).server_port
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return False
        return not self.path.startswith("/api/") or secrets.compare_digest(
            self.headers.get("X-Ordrett", ""), self.token
        )

    def _answer(self, action: Callable[[], Any]) -> None:
        if not self._allowed():
            return self._json(403, {"error": "Not allowed."})
        try:
            data = action()
        except OrdrettError as e:
            return self._json(400, {"error": str(e)})
        return self._json(404, {"error": "Not found."}) if data is None else self._json(200, data)

    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path == "/" and self._allowed():
            return self._send(
                200, PAGE.read_text(encoding="utf-8").replace("{{TOKEN}}", self.token).encode(), "text/html"
            )
        if url.path in IMAGES and self._allowed():
            return self._send(200, (WEB / url.path[1:]).read_bytes(), "image/svg+xml")
        if url.path in (
            "/audio",
            "/video",
        ):  # media elements send no header, so the token is here
            query = parse_qs(url.query)
            if not self._allowed() or not secrets.compare_digest(
                query.get("token", [""])[0].encode(), self.token.encode()
            ):
                return self._json(403, {"error": "Not allowed."})
            try:
                folder = library.folder(query.get("id", [""])[0])
                if url.path == "/audio":
                    return self._media(unpacked.get(library.audio(folder)), "audio/wav")
                video = _video(library.read(folder))
                if not video or not video[0].is_file():
                    raise OrdrettError("The video was not found.")
                return self._media(*video)
            except OrdrettError as e:
                return self._json(404, {"error": str(e)})
        routes: dict[str, Callable[[], Any]] = {
            "/api/timeline": lambda: read_timeline(clips=True),
            "/api/models": models.catalog,
            "/api/recommended": models.recommended,
            "/api/transcripts": library.entries,
            "/api/settings": settings.read,
            "/api/subtitle-settings": lambda: asdict(subtitles.saved()),
            "/api/job": lambda: jobs.state,
            "/api/transcript": lambda: transcript(parse_qs(url.query).get("id", [""])[0]),
        }
        self._answer(routes.get(url.path, lambda: None))

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(min(length, 100_000))

        def action() -> dict[str, Any] | None:
            try:
                body = json.loads(raw or b"{}")
            except ValueError as e:
                raise OrdrettError("Invalid request.") from e
            return _post(self.path, body if isinstance(body, dict) else {})

        self._answer(action)


def _connect_files(window: Any) -> None:
    """Let the page open the Mac's file dialog and take files dropped on the window.

    A web page never learns where a file is, so both go through the window.
    """
    global picker
    from webview import FileDialog
    from webview.dom import DOMEventHandler, _dnd_state

    paths = cast(list[tuple[str, str]], _dnd_state["paths"])

    def pick(folder: bool) -> str | None:
        found = window.create_file_dialog(FileDialog.FOLDER if folder else FileDialog.OPEN)
        return str(found[0]) if found else None

    def dropped(event: dict[str, Any]) -> None:
        files = (event.get("dataTransfer") or {}).get("files") or []
        if files:
            path = files[0].get("pywebviewFullPath") or _path_of(files[0].get("name", ""), paths)
            window.run_js(f"useFile({json.dumps(path)})")
        paths.clear()

    def loaded() -> None:
        window.dom.document.events.drop += DOMEventHandler(dropped, prevent_default=True)

    picker = pick
    window.events.loaded += loaded


def _path_of(name: str, paths: list[tuple[str, str]]) -> str:
    """The path of a dropped file, also when å is stored as a and a ring, which pywebview misses."""
    wanted = unicodedata.normalize("NFC", name)
    return next((path for known, path in paths if unicodedata.normalize("NFC", known) == wanted), "")


def _dock_icon() -> None:
    """Without this the Dock shows Python's icon, because the app is not packaged."""
    try:
        from AppKit import NSApplication, NSImage
    except ImportError:
        return
    image = NSImage.alloc().initWithContentsOfFile_(str(WEB / "icon.png"))
    NSApplication.sharedApplication().setApplicationIconImage_(image)


def main(window: bool = True, port: int = 0) -> None:
    Handler.token = secrets.token_urlsafe(24)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        if window:
            import webview

            threading.Thread(target=server.serve_forever, daemon=True).start()
            view = webview.create_window(
                "Ordrett", url, width=1180, height=780, min_size=(820, 560), background_color="#111216"
            )
            _connect_files(view)
            _dock_icon()
            webview.start()
        else:
            print(url, flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        jobs.cancel(wait=True)
        unpacked.clear()
