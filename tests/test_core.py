import html
import json
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from ordrett import library, models, pipeline, resolve, timecode
from ordrett.config import OrdrettError
from ordrett.subtitles import Options, build
from ordrett.subtitles import words as split_words


@pytest.mark.parametrize(
    ("fps", "df", "tc", "frame"),
    [
        (25, False, "01:00:00:00", 90000),
        (29.97, True, "00:01:00;02", 1800),
        (29.97, True, "00:10:00;00", 17982),
        (59.94, True, "00:01:00;04", 3600),
        (23.976, False, "00:00:01:00", 24),
    ],
)
def test_timecode(fps, df, tc, frame):
    assert timecode.to_frames(tc, fps) == frame
    assert timecode.from_frames(frame, fps, df) == tc


def test_drop_frame_round_trip():
    for n in range(0, 200_000, 7):
        assert timecode.to_frames(timecode.from_frames(n, 29.97, True), 29.97) == n


INFO = {
    "start_timecode": "01:00:00:00",
    "start_frame": 90000,
    "end_frame": 91500,
    "fps": 25.0,
    "end_timecode": "01:01:00:00",
}


def test_range():
    assert pipeline.frame_range(INFO, None, None) == (90000, 91499)
    assert pipeline.frame_range(INFO, "01:00:10:00", "01:00:20:00") == (90250, 90499)
    for bad in [("00:59:00:00", None), ("01:00:20:00", "01:00:10:00"), (None, "01:02:00:00"), ("abc", None)]:
        with pytest.raises(OrdrettError):
            pipeline.frame_range(INFO, *bad)


def test_rename_covers_the_model():
    assert (
        models.rename("model.decoder.layers.3.encoder_attn.out_proj.bias")
        == "decoder.blocks.3.cross_attn.out.bias"
    )
    assert (
        models.rename("model.decoder.layers.3.encoder_attn_layer_norm.weight")
        == "decoder.blocks.3.cross_attn_ln.weight"
    )
    assert models.rename("model.encoder.layers.0.final_layer_norm.weight") == "encoder.blocks.0.mlp_ln.weight"
    assert models.rename("model.encoder.layer_norm.weight") == "encoder.ln_post.weight"
    assert models.rename("model.decoder.embed_positions.weight") == "decoder.positional_embedding"


def test_library(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "LIBRARY", tmp_path)
    folder = library.new_folder("A/B", "Klipp: æøå", "m", datetime(2026, 1, 2, 3, 4, 5))
    assert folder.relative_to(tmp_path).parts[:2] == ("A-B", "Klipp- æøå")
    meta = {
        "project": "A/B",
        "timeline": "Klipp: æøå",
        "fps": 25.0,
        "range_start_timecode": "01:00:00:00",
        "range_end_timecode": "01:01:00:00",
        "duration": 60.0,
        "model": "m",
        "language": "no",
        "created": "2026-01-02T03:04:05",
    }
    library.write(folder, meta, [{"start": 1.48, "end": 3.0, "text": "Hei på deg", "words": []}])
    assert "[01:00:01:12] Hei på deg" in (folder / "transcript.md").read_text(encoding="utf-8")
    assert "00:00:01,480 --> 00:00:03,000" in (folder / "subtitles.srt").read_text(encoding="utf-8")
    assert (
        json.loads((folder / "transcript.json").read_text(encoding="utf-8"))["segments"][0]["timecode"]
        == "01:00:01:12"
    )
    entry = library.entries()[0]
    assert library.folder(entry["id"]) == folder
    with pytest.raises(OrdrettError):
        library.folder("../..")


class FakeResolve:
    """Resolve, project and timeline in one, with the side effects seen in Resolve 21.2."""

    def __init__(self, outcome="Complete"):
        self.queued = "T"
        self.outcome, self.page, self.mode, self.settings = (
            outcome,
            "edit",
            0,
            {"fmt": "mov", "TargetDir": "/user"},
        )
        self.marks = {"video": {"in": 5, "out": 9}, "audio": {}}
        self.jobs: list[dict[str, Any]] = [{"JobId": "user"}]
        self.presets: dict[str, Any] = {"Audio Only": {}}
        self.folders: dict[str, str] = {}
        self.n = 0

    def state(self):
        return (
            self.page,
            self.mode,
            dict(self.settings),
            {k: v for k, v in self.marks.items() if v},
            len(self.jobs),
            set(self.presets),
        )

    def GetCurrentPage(self):
        return self.page

    def OpenPage(self, p):
        self.page = p
        return True

    def GetCurrentRenderMode(self):
        return self.mode

    def SetCurrentRenderMode(self, m):
        self.mode = m
        return True

    def GetMarkInOut(self):
        return dict(self.marks)

    def ClearMarkInOut(self, _):
        self.marks = {}
        return True

    def SetMarkInOut(self, a, b, kind):
        self.marks[kind] = {"in": a} if self.page == "deliver" else {"in": a, "out": b}
        return True

    def GetName(self):
        return "T"

    def GetStartFrame(self):
        return 0

    def GetEndFrame(self):
        return 100

    def SaveAsNewRenderPreset(self, n):
        self.presets[n] = {k: v for k, v in self.settings.items() if k != "TargetDir"}
        self.folders[n] = self.settings["TargetDir"]
        return True

    def ExportRenderPreset(self, n, path):
        folder = html.escape(self.folders[n])
        tag = f"<RecordTargetDir>{folder}</RecordTargetDir>" if folder else "<RecordTargetDir/>"
        Path(path).mkdir()
        (Path(path) / f"{n}.xml").write_text(f"<Preset>{tag}</Preset>", encoding="utf-8")
        return True

    def LoadRenderPreset(self, n):
        self.settings = dict(self.presets[n])
        self.page = "deliver"
        return True

    def DeleteRenderPreset(self, n):
        del self.presets[n]
        return True

    def SetRenderSettings(self, s):
        if s.get("TargetDir") == "":
            return False
        self.settings.update(s)
        if "MarkIn" in s:
            self.marks = {k: {"in": s["MarkIn"], "out": s["MarkOut"]} for k in ("video", "audio")}
        return True

    def AddRenderJob(self):
        assert self.settings.get("TargetDir"), "Resolve opens a dialog here, and hangs"
        self.n += 1
        self.jobs.append(
            {"JobId": str(self.n), "TargetDir": self.settings.get("TargetDir"), "TimelineName": self.queued}
        )
        return str(self.n)

    def GetRenderJobList(self):
        return self.jobs

    def DeleteRenderJob(self, i):
        self.jobs = [j for j in self.jobs if j["JobId"] != i]
        return True

    def IsRenderingInProgress(self):
        return False

    def StopRendering(self):
        pass

    def GetRenderJobStatus(self, _):
        return {"JobStatus": self.outcome}

    def StartRendering(self, *_):
        if self.outcome == "Complete":
            (__import__("pathlib").Path(self.settings["TargetDir"]) / "timeline.wav").write_bytes(b"x")
        return True


@pytest.mark.parametrize("outcome", ["Complete", "Failed"])
def test_export_leaves_resolve_as_it_was(tmp_path, outcome):
    fake = FakeResolve(outcome)
    before = fake.state()
    if outcome == "Complete":
        assert resolve.export_audio(fake, fake, fake, tmp_path, 10, 20).exists()
    else:
        with pytest.raises(OrdrettError):
            resolve.export_audio(fake, fake, fake, tmp_path, 10, 20)
    assert fake.state() == before


def test_export_restores_a_folder_with_special_characters(tmp_path):
    fake = FakeResolve()
    fake.settings["TargetDir"] = "/Volumes/Å & B"
    before = fake.state()
    assert resolve.export_audio(fake, fake, fake, tmp_path, 10, 20).exists()
    assert fake.state() == before


def test_export_without_an_output_folder(tmp_path, capsys):
    fake = FakeResolve()
    fake.settings["TargetDir"] = ""
    assert resolve.export_audio(fake, fake, fake, tmp_path, 10, 20).exists()
    assert not capsys.readouterr().err


def test_export_from_the_deliver_page_keeps_the_marks(tmp_path):
    fake = FakeResolve()
    fake.page = "deliver"
    before = fake.state()
    assert resolve.export_audio(fake, fake, fake, tmp_path, 10, 20).exists()
    assert fake.state() == before


def test_export_says_when_the_output_folder_is_unknown(tmp_path, capsys, monkeypatch):
    fake = FakeResolve()
    monkeypatch.setattr(fake, "ExportRenderPreset", lambda *_: False)
    assert resolve.export_audio(fake, fake, fake, tmp_path, 10, 20).exists()
    assert "output folder" in capsys.readouterr().err


def test_export_stops_if_the_timeline_was_switched(tmp_path):
    fake = FakeResolve()
    fake.queued = "Another"
    before = fake.state()
    with pytest.raises(OrdrettError, match="changed"):
        resolve.export_audio(fake, fake, fake, tmp_path, 10, 20)
    assert fake.state() == before


def test_silent_spans_are_recognised():
    import numpy as np

    from ordrett.transcribe import is_silent

    audio = np.zeros(16000 * 10, dtype=np.float32)
    audio[16000 * 5 : 16000 * 6] = 0.01 * np.sin(np.arange(16000) / 10)  # quiet, about -43 dBFS
    assert is_silent(audio, 0, 4)
    assert is_silent(audio, 9.99, 10)
    assert not is_silent(audio, 4, 6)


def test_norwegian_text_in_an_ascii_terminal(tmp_path):
    """Terminals can report an ASCII locale; saving and listing must still work."""
    import os
    import subprocess
    import sys

    code = """
import sys
from datetime import datetime
from ordrett import cli, library
f = library.new_folder("Prosjekt \u00c5", "Spot \u00f8", "m", datetime(2026, 1, 1))
library.write(f, {"project": "Prosjekt \u00c5", "timeline": "Spot \u00f8", "fps": 25.0,
    "range_start_timecode": "00:00:00:00", "range_end_timecode": "00:00:10:00", "duration": 10.0,
    "model": "m", "language": "no", "created": "2026"},
    [{"start": 0.0, "end": 1.0, "text": "\u00c5 v\u00e6re", "words": []}])
sys.argv = ["ordrett", "list"]
cli.main()
"""
    env = {**os.environ, "LC_ALL": "en_US.US-ASCII", "ORDRETT_LIBRARY": str(tmp_path)}
    env.pop("PYTHONUTF8", None)
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    assert "Spot ø" in done.stdout
    assert "Å være" in next(tmp_path.rglob("transcript.md")).read_text(encoding="utf-8")


def timed(text, start=0.0, step=0.5, length=0.4):
    ws = [
        {"start": start + i * step, "end": start + i * step + length, "word": w}
        for i, w in enumerate(text.split())
    ]
    return {"start": ws[0]["start"], "end": ws[-1]["end"], "text": text, "words": ws}


LONG = (
    "Det er slik at når toget har stått på stasjonen i en time, "
    "så sier konduktøren at vi snart skal kjøre videre."
)


@pytest.mark.parametrize("fps", [23.976, 25, 30000 / 1001, 50])
@pytest.mark.parametrize(
    "options",
    [
        Options(),
        Options(words=1),
        Options(words=1, gap=3),
        Options(words=3, chars=18, lines=1),
        Options(chars=18, lines=1),
        Options(words=20, chars=5, lines=2),
    ],
)
def test_blocks_keep_every_word_and_never_overlap(options, fps):
    crammed = timed(
        "en to tre fire fem", start=60, step=0.0, length=0.0
    )  # Whisper does return zero-length words
    segments = [timed(LONG), timed("Så vi må snu. Nei. Jo da.", start=55), crammed]
    blocks = build(segments, options, fps)
    assert " ".join(b["text"] for b in blocks).split() == " ".join(s["text"] for s in segments).split()
    assert all(b["end"] > b["start"] for b in blocks)
    assert all(a["end"] <= b["start"] for a, b in pairwise(blocks))
    for b in blocks:
        lines = b["text"].split("\n")
        assert len(lines) <= options.lines
        assert all(len(line) <= options.chars or " " not in line for line in lines)
        assert not options.words or len(b["text"].split()) <= options.words


def test_word_for_word_uses_each_words_own_time():
    blocks = build([timed("Hei på deg", start=2)], Options(words=1, gap=0), 25)
    assert [(b["text"], b["start"]) for b in blocks] == [("Hei", 50), ("på", 62), ("deg", 75)]


def test_word_limit_ends_at_a_sentence():
    texts = [b["text"] for b in build([timed("Så vi må snu. Nei. Jo da.")], Options(words=3), 25)]
    assert texts == ["Så vi må", "snu.", "Nei.", "Jo da."]


def test_words_follow_the_text():
    segment: dict[str, Any] = {
        "start": 0,
        "end": 4,
        "text": "- En 65-åring sa ...",
        "words": [
            {"start": i, "end": i + 0.5, "word": w}
            for i, w in enumerate(["-", "En", "65", "-åring", "sa", "..."])
        ],
    }
    assert [w["word"] for w in split_words(segment)] == ["- En", "65-åring", "sa ..."]
    broken = {**segment, "words": segment["words"][2:]}
    assert " ".join(w["word"] for w in split_words(broken)) == segment["text"]


def test_bad_subtitle_settings_are_refused():
    for bad in ({"words": -1}, {"chars": 0}, {"lines": 3}, {"gap": "1"}, {"words": True}):
        with pytest.raises(OrdrettError):
            Options(**bad)


def test_gaps_with_sound_are_found():
    import numpy as np

    from ordrett.transcribe import missed

    audio = np.zeros(16000 * 60, dtype=np.float32)
    audio[: 16000 * 40] = 0.1 * np.sin(np.arange(16000 * 40) / 10)  # sound for 40 s, then silence
    segments = [{"start": 0.5, "end": 10.0}, {"start": 12.0, "end": 20.0}, {"start": 32.0, "end": 39.0}]
    assert missed(audio, segments) == [(20.0, 32.0)]
    assert missed(audio, []) == [(0.0, 60.0)]


def test_clips_count_from_the_start_of_the_timeline():
    class Clip:
        def GetStart(self):
            return 90010

        def GetDuration(self):
            return 25

        def GetName(self):
            return "Å"

    class Timeline:
        def GetStartFrame(self):
            return 90000

        def GetTrackCount(self, kind):
            return 2

        def GetItemListInTrack(self, kind, i):
            return [Clip()] if i == 1 else None

    assert resolve.clips(Timeline()) == [[{"start": 10, "length": 25, "name": "Å"}], []]


class MarkedTimeline:
    """10 seconds from 01:00:00:00, with marks as Resolve gives them: from the start, out included."""

    def __init__(self, marks):
        self.marks = marks

    def GetSetting(self, _):
        return "25"

    def GetStartFrame(self):
        return 90000

    def GetEndFrame(self):
        return 90250

    def GetStartTimecode(self):
        return "01:00:00:00"

    def GetTrackCount(self, _):
        return 0

    def GetName(self):
        return "T"

    def GetMarkInOut(self):
        return self.marks

    def ClearMarkInOut(self, _):
        self.marks = {}

    def SetMarkInOut(self, first, last, kind):
        self.marks[kind] = {"in": first, "out": last}


@pytest.mark.parametrize(
    ("marks", "expected"),
    [
        ({"video": {"in": 50, "out": 99}, "audio": {"in": 50, "out": 99}}, ("01:00:02:00", "01:00:04:00")),
        ({"video": {"in": 0, "out": 9}, "audio": {"in": 50, "out": 99}}, ("01:00:02:00", "01:00:04:00")),
        ({"video": {"in": 50}, "audio": {}}, ("01:00:02:00", "01:00:10:00")),
        ({"audio": {"out": 99}}, ("01:00:00:00", "01:00:04:00")),
        ({"video": {}, "audio": {}}, (None, None)),
        (None, (None, None)),
        ({"audio": {"in": 400, "out": 500}}, (None, None)),  # left behind when the timeline was shortened
    ],
)
def test_in_and_out_from_resolve(marks, expected):
    timeline = MarkedTimeline(marks)
    info = resolve.describe(timeline, timeline)
    assert (info["in_timecode"], info["out_timecode"]) == expected
    if expected[0]:
        first, last = pipeline.frame_range(info, *expected)
        assert first == 90000 + (50 if expected[0] == "01:00:02:00" else 0)
        assert last == (90249 if expected[1] == "01:00:10:00" else 90099)


def test_a_single_mark_goes_back_where_it_was():
    timeline = MarkedTimeline({})
    resolve._restore_marks(timeline, {"video": {"in": 50}, "audio": {"out": 99}})
    assert timeline.marks == {"video": {"in": 50, "out": 249}, "audio": {"in": 0, "out": 99}}
