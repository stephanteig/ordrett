"""Transcribing the user's own video and audio files."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ordrett import config, library, media, models, pipeline, server, settings, subtitles, transcribe, tui
from ordrett.config import OrdrettError

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
SOUND = ("-f", "lavfi", "-i", "sine=duration=4")
PICTURE = ("-f", "lavfi", "-i", "color=size=64x64:rate=24000/1001:duration=4")


def make(file: Path, *args: str) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", *args, str(file)], check=True, stdin=subprocess.DEVNULL)
    return file


def level(file: Path, start: float, length: float) -> float:
    """The loudest sample in a part of a file, in dB."""
    done = subprocess.run(
        ["ffmpeg", "-ss", str(start), "-t", str(length), "-i", str(file),
         "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        encoding="utf-8",
    )  # fmt: skip
    found = re.search(r"max_volume: ([-\d.]+) dB", done.stderr)
    assert found, done.stderr
    return float(found[1])


@pytest.fixture
def place(tmp_path, monkeypatch):
    """A library, and a model that hears one line."""
    monkeypatch.setattr(library, "LIBRARY", tmp_path / "library")
    monkeypatch.setattr(pipeline, "TMP", tmp_path / "tmp")
    monkeypatch.setattr(models, "path", lambda model: tmp_path / model)

    def hear(audio, model, language, progress):
        words = [{"start": 1.0, "end": 1.4, "word": "Hei"}]
        return {"language": "no", "segments": [{"start": 1.0, "end": 1.4, "text": "Hei", "words": words}]}

    monkeypatch.setattr(transcribe, "run", hear)
    return tmp_path


def test_a_video_is_saved_with_times_from_its_start(place):
    video = make(place / "Åpning (1).mp4", *PICTURE, *SOUND, "-shortest")
    before = video.read_bytes()
    stages = []
    folder = pipeline.run_file(video, "m", "no", emit=lambda stage, _: stages.append(stage))
    data = library.read(folder)
    assert (data["project"], data["timeline"], data["fps"]) == ("Files", video.name, 23.976)
    assert data["source"] == str(video.resolve())
    assert data["segments"][0]["timecode"] == "00:00:01:00"
    assert data["duration"] == pytest.approx(4, abs=0.1)
    text = (folder / "transcript.md").read_text()
    assert f"- File: {video.name}" in text
    assert "from the start of the file" in text
    assert "may contain errors" in text
    assert stages == ["file", "transcribe"]
    assert video.read_bytes() == before
    assert not list((place / "tmp").iterdir())
    assert library.entries()[0]["timeline"] == video.name


def test_a_part_of_a_file(place):
    sound = make(place / "a.wav", *SOUND)
    folder = pipeline.run_file(sound, "m", None, "00:00:01:00", "00:00:03:00")
    data = library.read(folder)
    assert (data["range_start_timecode"], data["range_end_timecode"]) == ("00:00:01:00", "00:00:03:00")
    assert data["segments"][0]["timecode"] == "00:00:02:00"
    assert media.as_timeline(media.describe(sound), folder / "audio.flac")["end_frame"] == 50
    with pytest.raises(OrdrettError, match="range"):
        pipeline.run_file(sound, "m", None, "00:00:09:00")
    folder = pipeline.run_file(sound, "late", None, "00:00:03:00", "00:00:09:00")
    assert library.read(folder)["range_end_timecode"] == "00:00:04:00"  # where the sound ends


def test_a_failed_run_leaves_nothing(place, monkeypatch):
    def fail(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr(transcribe, "run", fail)
    with pytest.raises(KeyboardInterrupt):
        pipeline.run_file(make(place / "a.wav", *SOUND), "m", None)
    assert not library.entries()
    assert not list((place / "library").glob("*/*/*"))


def test_late_sound_keeps_its_place(tmp_path):
    video = make(tmp_path / "a.mp4", *PICTURE, "-itsoffset", "2", "-f", "lavfi", "-i", "sine=duration=2")
    media.extract(media.describe(video), tmp_path / "a.flac")
    assert level(tmp_path / "a.flac", 0, 1.8) < -60
    assert level(tmp_path / "a.flac", 2.2, 1) > -30


def test_every_audio_track_is_heard(tmp_path):
    quiet = ("-f", "lavfi", "-i", "anullsrc=duration=4")
    video = make(tmp_path / "a.mov", *PICTURE, *quiet, *SOUND, "-map", "0", "-map", "1", "-map", "2")
    info = media.describe(video)
    assert info["tracks"] == [0, 1]
    media.extract(info, tmp_path / "a.flac")
    assert level(tmp_path / "a.flac", 1, 1) > -30


def test_spatial_audio_from_a_phone_is_left_out(tmp_path):
    video = make(
        tmp_path / "a.mov", *PICTURE, *SOUND, *SOUND, "-map", "0", "-map", "1", "-map", "2", "-c:a", "aac"
    )
    data = video.read_bytes()
    first, second = (m.end() - 4 for m in re.finditer(rb"(?s)stsd.{12}mp4a", data))

    def spatial(*places):  # the name Apple's format has in the file
        changed = bytearray(data)
        for place in places:
            changed[place : place + 4] = b"apac"
            details = data.index(b"esds", place)  # says AAC, and would win over the name
            changed[details : details + 4] = b"skip"
        video.write_bytes(changed)

    for place, left in ((second, [0]), (first, [1])):
        spatial(place)
        info = media.describe(video)
        assert info["tracks"] == left
        media.extract(info, tmp_path / f"{place}.flac")
        assert level(tmp_path / f"{place}.flac", 1, 1) > -30
    spatial(first, second)
    with pytest.raises(OrdrettError, match="format that ffmpeg cannot read"):
        media.describe(video)


def test_a_cover_is_not_a_video(tmp_path):
    cover = make(tmp_path / "c.png", "-f", "lavfi", "-i", "color=size=64x64", "-frames:v", "1")
    song = make(tmp_path / "a.mp3", *SOUND, "-i", str(cover), "-map", "0", "-map", "1",
                "-disposition:v", "attached_pic")  # fmt: skip
    info = media.describe(song)
    assert (info["video"], info["fps"]) == (False, 25)


def test_files_that_cannot_be_used(tmp_path):
    (tmp_path / "a.txt").write_text("Hei")
    (tmp_path / "far.m3u8").write_text("#EXTM3U\n#EXTINF:4,\nhttp://127.0.0.1:9/a.ts\n#EXT-X-ENDLIST\n")
    silent = make(tmp_path / "a.mp4", *PICTURE)
    for file, message in (
        (tmp_path / "gone.mp4", "not found"),
        (tmp_path, "not found"),
        (tmp_path / "a.txt", "could not be read"),
        (tmp_path / "far.m3u8", "could not be read"),
        (silent, "has no sound"),
    ):
        with pytest.raises(OrdrettError, match=message):
            media.describe(file)


@pytest.mark.parametrize(
    ("rate", "fps"),
    [("30000/1001", 29.97), ("25/1", 25), ("2997/100", 29.97), ("1000/37", 25), ("0/0", 25), ("60/1", 60)],
)
def test_frame_rates(rate, fps):
    assert media._fps({"avg_frame_rate": rate}) == fps


def test_a_file_has_no_timeline_to_add_subtitles_to(place):
    folder = pipeline.run_file(make(place / "a.wav", *SOUND), "m", None)
    with pytest.raises(OrdrettError, match=r"subtitles\.srt"):
        pipeline.add_subtitles(folder, subtitles.Options())


def test_the_window_starts_a_file(place, monkeypatch):
    sound = make(place / "å.wav", *SOUND)
    started: list[Any] = []
    monkeypatch.setattr(server.jobs, "start", lambda kind, args: started.append(args))
    monkeypatch.setattr(models, "catalog", lambda: [{"id": "m"}])
    info = server._post("/api/file", {"path": str(sound)})
    assert info
    assert info["name"] == sound.name
    server._post("/api/transcribe", {"model": "m", "language": "no", "file": info["path"]})
    server._post("/api/transcribe", {"model": "m", "language": "no"})
    assert started[0][:2] == ["transcribe", info["path"]]
    assert started[1][:2] == ["transcribe", "--model"]
    for path in ("a.wav", "-i", None, str(place / "gone.wav")):
        with pytest.raises(OrdrettError):
            server._post("/api/file", {"path": path})
    with pytest.raises(OrdrettError, match="app window"):
        server._post("/api/choose", {})
    monkeypatch.setattr(server, "picker", lambda folder: str(sound))
    assert server._post("/api/choose", {}) == info
    monkeypatch.setattr(server, "picker", lambda folder: None)
    assert server._post("/api/choose", {}) == {}


def test_dropped_names_match_in_both_spellings_of_å():
    assert server._path_of("\u00e5.wav", [("x", "/x"), ("a\u030a.wav", "/a\u030a.wav")]) == "/a\u030a.wav"
    assert server._path_of("b", []) == ""


def test_paths_dragged_into_a_terminal(tmp_path):
    file = tmp_path / "Min film (1).mp4"
    file.touch()
    quoted = str(file).replace(" ", "\\ ").replace("(", "\\(").replace(")", "\\)")
    for text in (str(file), f"{quoted} ", f"'{file}'"):
        assert tui.typed_path(text) == str(file)
    assert tui.typed_path("Eivind's") == "Eivind's"


def test_the_command_line_takes_a_file(place, monkeypatch, capsys):
    from ordrett import cli

    monkeypatch.setattr(config, "LIBRARY", place / "library")
    monkeypatch.setattr(settings, "FILE", place / "settings.json")
    sound = make(place / "a.wav", *SOUND)
    cli.transcribe(file=str(sound), events=True)
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [line["stage"] for line in lines] == ["file", "transcribe", "done"]
    assert (place / "library" / lines[-1]["id"] / "transcript.md").exists()
    folder = place / "library" / lines[-1]["id"]
    assert library.audio(folder).name == "audio.flac"
    settings.update({"audio": "mp3"})  # chosen in the app
    cli.transcribe(file=str(sound), model="other", events=True)
    folder = place / "library" / json.loads(capsys.readouterr().out.splitlines()[-1])["id"]
    assert library.audio(folder).name == "audio.mp3"
    with pytest.raises(OrdrettError, match="flac, mp3"):
        cli.transcribe(file=str(sound), audio="ogg")


def test_mp3_is_made_after_the_model_has_listened(place, monkeypatch):
    sound = make(place / "a.wav", "-f", "lavfi", "-i", "anoisesrc=duration=8:amplitude=0.2")
    heard: list[str] = []
    hear = transcribe.run

    def listen(audio, *rest):
        heard.append(audio.name)
        return hear(audio, *rest)

    monkeypatch.setattr(transcribe, "run", listen)
    full = pipeline.run_file(sound, "a", "no", audio_format="flac")
    small = pipeline.run_file(sound, "b", "no", audio_format="mp3")
    assert heard == ["audio.flac", "audio.flac"]
    assert not (small / "audio.flac").exists()
    assert library.audio(small).stat().st_size < library.audio(full).stat().st_size / 2
    assert level(library.audio(small), 1, 5) > -30


def test_the_flac_stays_when_mp3_fails(tmp_path):
    audio = tmp_path / "audio.flac"
    audio.write_bytes(b"not audio")
    media.compress(audio)
    assert [f.name for f in tmp_path.iterdir()] == ["audio.flac"]


def test_the_shape_of_the_sound(tmp_path):
    late = make(tmp_path / "a.mp4", *PICTURE, "-itsoffset", "2", "-f", "lavfi", "-i", "sine=duration=2")
    wave = media.wave(media.describe(late), 40)
    assert len(wave["peaks"]) * wave["seconds"] == pytest.approx(4, abs=0.3)
    quiet = round(1.8 / wave["seconds"])
    assert max(wave["peaks"][:quiet]) == 0
    assert min(wave["peaks"][quiet + 6 : -3]) > 5


def test_the_window_asks_for_a_part(monkeypatch):
    started: list[Any] = []
    monkeypatch.setattr(server.jobs, "start", lambda kind, args: started.append(args))
    monkeypatch.setattr(models, "catalog", lambda: [{"id": "m"}])
    body = {"model": "m", "language": "no"}
    server._post("/api/transcribe", {**body, "from": "01:00:02:00", "to": "01:00:04;10"})
    server._post("/api/transcribe", {**body, "to": "01:00:04:00"})
    assert started[0][-4:] == ["--from", "01:00:02:00", "--to", "01:00:04;10"]
    assert started[1][-3:] == ["no", "--to", "01:00:04:00"]
    for bad in ("--model", "1", 5, "01:00:02:00 "):
        with pytest.raises(OrdrettError):
            server._post("/api/transcribe", {**body, "from": bad})


def test_a_detected_language_is_not_printed(monkeypatch, capsys):
    import mlx_whisper
    import mlx_whisper.audio

    module: Any = sys.modules["mlx_whisper.transcribe"]

    def speech(*_: Any, **__: Any) -> dict[str, Any]:
        module.print("Detected language: Swedish")
        return {"language": "sv", "segments": []}

    monkeypatch.setattr(module, "print", print, raising=False)
    monkeypatch.setattr(module, "tqdm", module.tqdm)
    monkeypatch.setattr(mlx_whisper, "transcribe", speech)
    monkeypatch.setattr(mlx_whisper.audio, "load_audio", lambda _: [0.0] * 16000)
    assert transcribe.run(Path("a.wav"), Path("m"), None)["language"] == "sv"
    assert capsys.readouterr().out == ""
