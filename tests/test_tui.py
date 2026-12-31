"""The TUI, driven headless. No test here reaches Resolve or a model."""

from datetime import datetime
from typing import Any, cast

import pytest
from textual.widgets import Button, Input, Label, OptionList, Select, Static

from ordrett import library, media, models, subtitles, tui
from ordrett.config import OrdrettError

TIMELINE = {
    "project": "P",
    "timeline": "Åpen",
    "fps": 25.0,
    "duration": 90.0,
    "tracks": [{"enabled": True}, {"enabled": False}],
}


class FakeJobs:
    def __init__(self):
        self.started, self.state, self.on, self.cancelled = [], {"stage": "idle"}, False, 0

    def start(self, kind, args):
        self.started.append((kind, args))
        self.state, self.on = {"stage": "starting", "kind": kind}, True

    def finish(self, **state):
        self.state, self.on = {**self.state, **state}, False

    def running(self):
        return self.on

    def cancel(self, wait=False):
        self.cancelled += 1
        self.finish(stage="cancelled")


class FakePlayer:
    def __init__(self):
        self.position, self.on, self.calls = 0.0, False, []

    def play(self, file, at, until=None):
        self.position, self.on = at, True
        self.calls.append((round(at, 2), until))

    def playing(self):
        return self.on

    def stop(self):
        self.on = False


def save(timeline, day, text="Hei på deg"):
    folder = library.new_folder("P", timeline, "m", datetime(2026, 1, day))
    library.write(
        folder,
        {
            "project": "P",
            "timeline": timeline,
            "fps": 25.0,
            "range_start_timecode": "01:00:00:00",
            "range_end_timecode": "01:01:00:00",
            "duration": 60.0,
            "model": "m",
            "language": "no",
            "created": f"2026-01-0{day}T10:00:00",
        },
        [
            {
                "start": 1.0,
                "end": 2.0,
                "text": text,
                "words": [
                    {"start": 1 + i * 0.3, "end": 1.2 + i * 0.3, "word": w}
                    for i, w in enumerate(text.split())
                ],
            }
        ],
    )
    return folder


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "LIBRARY", tmp_path / "library")
    monkeypatch.setattr(subtitles, "SETTINGS", tmp_path / "subtitles.json")
    monkeypatch.setattr(models, "MODELS", tmp_path / "models")
    monkeypatch.setattr(tui, "read_timeline", lambda: TIMELINE)
    (tmp_path / "models" / models.DEFAULT_MODEL).mkdir(parents=True)
    (tmp_path / "models" / models.DEFAULT_MODEL / "model.json").write_text("{}")
    app: Any = tui.OrdrettTUI(cast(Any, FakeJobs()), cast(Any, FakePlayer()))
    app.copied = []
    monkeypatch.setattr(app, "copy", lambda text, what: app.copied.append(text))
    return app


def shown(app):
    reader = app.query_one("#reader", OptionList)
    return (
        "\n".join(str(o.prompt) for o in reader.options)
        if reader.display
        else str(app.query_one("#empty", Static).content)
    )


async def settle(app, pilot):
    await app.workers.wait_for_complete()
    await pilot.pause()


async def test_empty_library_says_what_to_do(app):
    async with app.run_test() as pilot:
        await pilot.pause()
        assert "press t" in shown(app)
        await pilot.press("s", "c", "p")
        assert not app.copied and len(app.screen_stack) == 1


async def test_browse_filter_and_copy(app):
    save("Eldst", 1, "Første å")
    new = save("Nyest", 2, "Andre [b]tekst")
    async with app.run_test() as pilot:
        await pilot.pause()
        assert "01:00:01:00" in shown(app) and "Andre [b]tekst" in shown(app)
        await pilot.press("c", "p")
        assert "Andre [b]tekst" in app.copied[0] and app.copied[1] == str(new / "transcript.md")
        await pilot.press("j")
        await pilot.pause()
        assert "Første å" in shown(app)
        await pilot.press("slash", *"nyest")
        await pilot.pause()
        assert app.query_one("#list", OptionList).option_count == 1 and "Andre" in shown(app)
        await pilot.press(*"zz")
        await pilot.pause()
        assert shown(app) == "No matches." and app.data is None
        await pilot.press("escape")
        assert app.focused is app.query_one("#list")


async def test_transcribe(app):
    async with app.run_test() as pilot:
        await pilot.press("t")
        await settle(app, pilot)
        assert "Åpen" in str(app.screen.query_one("#timeline", Static).content)
        app.screen.query_one("#language", Select).value = "en"
        app.screen.query_one("#go", Button).press()
        await pilot.pause()
        assert app.jobs.started == [
            ("transcribe", ["transcribe", "--model", models.DEFAULT_MODEL, "--language", "en"])
        ]
        app.jobs.state = {"kind": "transcribe", "stage": "transcribe", "progress": 0.4}
        app.follow()
        assert (
            app.query_one("#job").has_class("active")
            and str(app.query_one("#stage", Label).content) == "Transcribing"
        )
        await pilot.press("t")
        assert len(app.screen_stack) == 1  # one job at a time
        save("Eldre", 1)
        folder = save("Ferdig", 2)
        app.jobs.finish(stage="done", id=str(folder.relative_to(library.LIBRARY)))
        app.follow()
        await pilot.pause()
        assert app.data["timeline"] == "Ferdig" and not app.query_one("#job").has_class("active")


async def test_missing_model_is_downloaded_first(app):
    async with app.run_test() as pilot:
        await pilot.press("t")
        await settle(app, pilot)
        app.screen.query_one("#model", Select).value = "whisper-large-v3-turbo"
        await pilot.pause()
        button = app.screen.query_one("#go", Button)
        assert str(button.label) == "Download model"
        button.press()
        await pilot.pause()
        assert app.jobs.started == [("download", ["models", "download", "whisper-large-v3-turbo"])]


async def test_closing_during_a_job(app):
    async with app.run_test() as pilot:
        await pilot.pause()
        app.start_job("transcribe", ["transcribe"])
    app.follow()  # a last tick, after the widgets are gone


async def test_no_timeline_blocks_transcribing(app, monkeypatch):
    def fail():
        raise OrdrettError("No timeline is open in DaVinci Resolve.")

    monkeypatch.setattr(tui, "read_timeline", fail)
    async with app.run_test() as pilot:
        await pilot.press("t")
        await settle(app, pilot)
        assert "No timeline" in str(app.screen.query_one("#timeline", Static).content)
        assert app.screen.query_one("#go", Button).disabled
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1 and not app.jobs.started


async def test_subtitles_with_preview(app):
    folder = save("Klipp", 1, "Så vi må snu nå")
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()
        screen = app.screen
        assert "1 subtitles" in str(screen.query_one("#count", Label).content)
        screen.query_one("#words", Input).value = "1"
        await pilot.pause()
        assert "5 subtitles" in str(screen.query_one("#count", Label).content)
        screen.query_one("#chars", Input).value = "500"
        await pilot.pause()
        assert screen.query_one("#go", Button).disabled and "chars" in str(
            screen.query_one("#count", Label).content
        )
        screen.query_one("#chars", Input).value = "18"
        await pilot.pause()
        screen.query_one("#go", Button).press()
        await pilot.pause()
        assert app.jobs.started == [
            (
                "subtitles",
                ["subtitles", str(folder), "--words", "1", "--chars", "18", "--lines", "2", "--gap", "0"],
            )
        ]
        assert subtitles.saved() == subtitles.Options(1, 18, 2, 0)
        await pilot.press("x")
        assert app.jobs.cancelled == 1


@pytest.mark.parametrize("key", ["t", "s"])
async def test_dialogs_fit_a_standard_terminal(app, key):
    save("Klipp", 1)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await pilot.press(key)
        await settle(app, pilot)
        button = app.screen.query_one("#go", Button).region
        assert app.screen.region.contains_region(button) and button.height == 3
        await pilot.click("#close")
        await pilot.pause()
        assert len(app.screen_stack) == 1


async def test_help_and_quit_are_visible_in_a_standard_terminal(app):
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        keys = {k.key: k.region for k in app.query("FooterKey")}
        assert all(keys[k].right <= 80 for k in ("question_mark", "q"))


def marked(app):
    """The highlighted words, by the style only the playing word has."""
    return [
        o.prompt.plain[span.start : span.end]
        for o in app.query_one("#reader", OptionList).options
        for span in o.prompt.spans
        if f"on {tui.ORANGE}" in str(span.style)
    ]


def two_lines():
    folder = save("Klipp", 1, "Vi drar til Bergen")
    data = library.read(folder)
    second = {
        **data["segments"][0],
        "start": 5.0,
        "end": 6.0,
        "text": "Takk",
        "words": [{"start": 5.0, "end": 5.5, "word": "Takk"}],
    }
    segments = [data.pop("segments")[0], second]
    library.write(folder, data, segments)
    return folder


async def test_playing_marks_the_word_and_moves_the_cursor(app):
    two_lines()
    async with app.run_test() as pilot:
        await pilot.pause()
        reader = app.query_one("#reader", OptionList)
        await pilot.press("space")
        assert app.player.calls == [(1.0, None)] and marked(app) == ["Vi"]
        app.player.position = 1.65
        app.mark()
        assert marked(app) == ["til"]
        app.player.position = 5.1
        app.mark()
        assert marked(app) == ["Takk"] and reader.highlighted == 1
        await pilot.press("space")
        assert not app.player.on
        await pilot.press("space")  # continues where it stopped
        assert app.player.calls[-1] == (5.1, None)
        await pilot.press("enter", "left")
        assert app.focused is reader and app.player.calls[-1] == (0.1, None)
        app.player.position = 1.1
        app.mark()
        await pilot.press("j", "enter")
        assert app.player.calls[-1] == (5.0, None)


async def test_moving_away_while_playing_is_respected(app):
    two_lines()
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("enter", "enter", "j")
        app.player.position = 1.65
        app.mark()
        assert app.query_one("#reader", OptionList).highlighted == 1 and marked(app) == ["til"]


async def test_editing_a_line(app):
    folder = two_lines()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await pilot.press("e")
        await pilot.pause()
        await pilot.press("ctrl+l")
        assert app.player.calls == [(1.0, 2.0)]
        assert app.screen.region.contains_region(app.screen.query_one("#go", Button).region)
        await pilot.press(*["backspace"] * 6, *"Voss", "space", "q", "e", "enter")
        await pilot.pause()
        assert len(app.screen_stack) == 1 and "Vi drar til Voss qe" in shown(app) and not app.player.on
        assert "Vi drar til Voss qe" in (folder / "transcript.md").read_text()
        await pilot.press("e")
        await pilot.pause()
        await pilot.press("x", "escape")
        await pilot.pause()
        assert (
            len(app.screen_stack) == 1
            and library.read(folder)["segments"][0]["text"] == "Vi drar til Voss qe"
        )


async def test_an_edit_does_not_overwrite_the_window(app):
    folder = two_lines()
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("e")
        await pilot.pause()
        library.correct(folder, 0, "Vi drar til Bergen", "Fra vinduet")
        await pilot.press("x", "enter")
        await pilot.pause()
        assert "Fra vinduet" in shown(app)


async def test_transcribe_a_file(app, tmp_path, monkeypatch):
    file = tmp_path / "Min film.mov"
    file.touch()
    seen = {"name": file.name, "video": True, "fps": 25.0, "tracks": [0, 1], "duration": 65.0}
    monkeypatch.setattr(media, "describe", lambda path: seen)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press("o")
        await settle(app, pilot)
        info, button = app.screen.query_one("#timeline", Static), app.screen.query_one("#go", Button)
        assert "Drag a video" in str(info.content)
        assert button.disabled
        await pilot.press("enter")  # nothing to transcribe yet
        assert len(app.screen_stack) == 2
        app.screen.query_one("#file").value = str(file).replace(" ", "\\ ")
        await pilot.pause()
        await settle(app, pilot)
        assert "1 min 5 s" in str(info.content)
        assert "The 2 audio tracks" in str(info.content)
        await pilot.press("enter")
        await pilot.pause()
        kind, args = app.jobs.started[0]
        assert (kind, args[:2]) == ("transcribe", ["transcribe", str(file.resolve())])


async def test_a_file_transcript_is_not_added_to_a_timeline(app):
    folder = save("film.mov", 1)
    data = library.read(folder)
    library.write(folder, {**data, "source": "/film.mov"}, data.pop("segments"))
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()
        assert len(app.screen_stack) == 1
        assert "File / film.mov" in str(app.query_one("#right").border_title)
