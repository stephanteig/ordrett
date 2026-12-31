"""Correcting transcripts, and the window's requests for listening and correcting."""

import json
import shutil
import subprocess
import threading
import urllib.error
import urllib.parse
import urllib.request
import wave
from datetime import datetime
from http.server import ThreadingHTTPServer
from itertools import pairwise
from typing import Any

import pytest

from ordrett import library, media, server, subtitles
from ordrett.config import OrdrettError

WORDS = ["Vi", "kjører", "til", "Bergen", "i", "morgen."]
SEGMENT: dict[str, Any] = {
    "start": 1.0,
    "end": 5.0,
    "text": " ".join(WORDS),
    "words": [{"start": 1 + i * 0.5, "end": 1.4 + i * 0.5, "word": w} for i, w in enumerate(WORDS)],
}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "LIBRARY", tmp_path)
    folder = library.new_folder("P", "Åpen", "m", datetime(2026, 1, 1))
    library.write(
        folder,
        {
            "project": "P",
            "timeline": "Åpen",
            "fps": 25.0,
            "range_start_timecode": "01:00:00:00",
            "range_end_timecode": "01:01:00:00",
            "duration": 60.0,
            "model": "m",
            "language": "no",
            "created": "2026-01-01T10:00:00",
        },
        [
            json.loads(json.dumps(SEGMENT)),
            {"start": 8.0, "end": 9.0, "text": "Takk.", "words": [{"start": 8, "end": 9, "word": "Takk."}]},
        ],
    )
    (folder / "audio.flac").write_bytes(bytes(range(256)) * 4)
    return folder


@pytest.mark.parametrize(
    "text",
    [
        "Vi kjører til Voss i morgen.",
        "Vi kjører helt til Bergen i morgen.",
        "Så vi kjører til Bergen i morgen.",
        "Vi kjører, til Bergen i morgen tidlig!",
        "Vi kjører i morgen.",
        "Noe helt annet",
        "Ja",
        "- Vi kjører til 65 -åring . i morgen",
        "Vi vi vi kjører kjører til til Bergen i i morgen.",
    ],
)
def test_retiming_keeps_every_word_in_order(text):
    timed = subtitles.retime(SEGMENT, text)
    assert [w["word"] for w in timed] == text.split()
    assert all(w["start"] < w["end"] for w in timed) and all(
        a["end"] <= b["start"] + 1e-9 for a, b in pairwise(timed)
    )
    assert timed[0]["start"] >= 1 and timed[-1]["end"] <= 5
    shown = subtitles.words({**SEGMENT, "text": text, "words": timed})
    assert " ".join(w["word"] for w in shown) == text


def test_unchanged_words_keep_their_times():
    timed = {w["word"]: w["start"] for w in subtitles.retime(SEGMENT, "Vi kjører helt til Voss i morgen.")}
    assert [timed[w] for w in ("Vi", "til", "Voss", "i", "morgen.")] == [1.0, 2.0, 2.5, 3.0, 3.5]


def test_correcting_rewrites_every_file_and_keeps_the_original(folder):
    before = json.loads((folder / "transcript.json").read_text())
    library.correct(folder, 0, SEGMENT["text"], "  Vi kjører til\nVoss i morgen. ")
    for name in ("transcript.md", "transcript.txt", "subtitles.srt", "transcript.json"):
        text = (folder / name).read_text()
        assert "Voss" in text and "Bergen" not in text and "Takk." in text
    assert "Corrected by hand" in (folder / "transcript.md").read_text()
    assert json.loads((folder / library.ORIGINAL).read_text()) == before
    assert len(library.entries()) == 1 and not list(folder.glob(".*"))
    library.correct(folder, 0, "Vi kjører til Voss i morgen.", SEGMENT["text"])
    assert library.read(folder)["segments"] == before["segments"]


def test_an_emptied_line_is_left_out_and_can_come_back(folder):
    library.correct(folder, 1, "Takk.", " ")
    assert "Takk" not in "".join(
        (folder / n).read_text() for n in ("transcript.md", "transcript.txt", "subtitles.srt")
    )
    assert len(library.read(folder)["segments"]) == 2
    library.correct(folder, 1, "", "Takk.")
    assert library.read(folder)["segments"][1]["words"] == [{"start": 8, "end": 9, "word": "Takk."}]


def test_a_line_changed_elsewhere_is_not_overwritten(folder):
    library.correct(folder, 1, "Takk.", "Tusen takk.")
    for index, before in ((1, "Takk."), (9, ""), (-1, "Tusen takk.")):
        with pytest.raises(OrdrettError):
            library.correct(folder, index, before, "Nei")
    assert library.read(folder)["segments"][1]["text"] == "Tusen takk."


@pytest.fixture
def get(folder, monkeypatch):
    monkeypatch.setattr(server.Handler, "token", "secret")
    monkeypatch.setattr(server.unpacked, "get", lambda source: source)
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()

    def request(path, body=None, **headers):
        r = urllib.request.Request(
            f"http://127.0.0.1:{http.server_address[1]}{path}",
            headers={"X-Ordrett": "secret", **headers},
            data=json.dumps(body).encode() if body is not None else None,
        )
        try:
            with urllib.request.urlopen(r) as answer:  # noqa: S310, always this test's own server
                return answer.status, answer.read(), answer.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    yield request
    http.shutdown()
    http.server_close()


def test_audio_is_served_in_parts(folder, get):
    data = (folder / "audio.flac").read_bytes()
    url = "/audio?" + urllib.parse.urlencode(
        {"id": str(folder.relative_to(library.LIBRARY)), "token": "secret"}
    )
    assert get(url)[:2] == (200, data)
    for asked, part in (
        ("0-1", data[:2]),
        ("1000-", data[1000:]),
        ("5-99999", data[5:]),
        ("-10", data[-10:]),
    ):
        status, body, headers = get(url, Range=f"bytes={asked}")
        assert (status, body) == (206, part) and headers["Content-Range"].endswith("/1024")
    assert get(url, Range="bytes=5000-")[0] == 416
    assert get(url.replace("secret", "wr%C3%B8ng"))[0] == 403 and get("/audio")[0] == 403
    assert get("/audio?token=secret&id=../..")[0] == 404
    assert get(url, Host="evil.example")[0] == 403


def test_the_users_video_is_served(folder, get, tmp_path, monkeypatch):
    tracks = [0]
    monkeypatch.setattr(media, "describe", lambda path: {"tracks": tracks})

    def source(name):
        data = library.read(folder)
        library.write(folder, {**data, "source": str(tmp_path / name)}, data.pop("segments"))

    entry = str(folder.relative_to(library.LIBRARY))
    url = "/video?" + urllib.parse.urlencode({"id": entry, "token": "secret"})
    assert get(url)[0] == 404  # from a timeline
    assert server.transcript(entry)["video"] is None
    video = tmp_path / "Ferie å.MOV"
    video.write_bytes(bytes(range(100)))
    source(video.name)
    assert server.transcript(entry)["video"] == "ready"
    tracks.append(1)
    assert server.transcript(entry)["video"] == "tracks"
    status, body, headers = get(url, Range="bytes=10-19")
    assert (status, body, headers["Content-Type"]) == (206, bytes(range(10, 20)), "video/quicktime")
    assert get(url.replace("secret", "wrong"))[0] == 403
    video.unlink()
    assert server.transcript(entry)["video"] == "missing"
    assert get(url)[0] == 404
    source("a.wav")
    assert server.transcript(entry)["video"] is None
    assert get(url)[0] == 404


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_audio_is_unpacked_once_and_cleaned_up(tmp_path):
    files = [tmp_path / "a.flac", tmp_path / "b.flac"]
    for f in files:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", "-ar", "16000", str(f)],
            check=True,
        )
    unpacked = server.Unpacked()
    first = unpacked.get(files[0])
    with wave.open(str(first)) as w:
        assert (w.getframerate(), w.getnframes()) == (16000, 32000)
    assert unpacked.get(files[0]) == first
    second = unpacked.get(files[1])
    assert second.exists() and not first.exists()
    with pytest.raises(OrdrettError):
        unpacked.get(tmp_path / "gone.flac")
    unpacked.clear()
    assert not second.exists()


def test_the_logo_is_served(get):
    page = get("/")[1].decode()
    for name in server.IMAGES:
        status, body, headers = get(name)
        assert (
            name in page
            and status == 200
            and body.startswith(b"<svg")
            and headers["Content-Type"].startswith("image/svg+xml")
        )


def test_the_window_can_correct(folder, get):
    entry = str(folder.relative_to(library.LIBRARY))
    status, body, _ = get("/api/correct", {"id": entry, "line": 1, "before": "Takk.", "text": "Tusen takk."})
    data = json.loads(body)
    assert status == 200 and data["audio"] and "Tusen takk." in data["markdown"]
    assert [w["word"] for w in data["segments"][1]["words"]] == ["Tusen", "takk."]
    assert get("/api/correct", {"id": entry, "line": 1, "before": "Takk.", "text": "x"})[0] == 400
    assert get("/api/correct", {"id": entry, "line": "1", "before": "", "text": ""})[0] == 400
