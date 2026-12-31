"""Ordrett in the terminal: saved transcripts on the left, the open one on the right.

Work runs through jobs.Jobs, the same way as in the app window, so nothing here talks to
DaVinci Resolve or loads a model directly.
"""

import os
import shlex
import subprocess
from bisect import bisect_right
from dataclasses import asdict
from pathlib import Path
from typing import Any, ClassVar, cast

from rich.text import Text
from textual import events, work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.theme import Theme
from textual.widgets import Button, Footer, Input, Label, OptionList, ProgressBar, Select, Static, TextArea
from textual.widgets.option_list import Option

from . import library, media, models, subtitles
from .config import LANGUAGES, LOG, OrdrettError
from .jobs import FINAL, Jobs, read_timeline
from .player import Player
from .timecode import true_fps

HELP = """j/k move   / filter   enter read, then play from the line   esc back to the list
space play or pause   left/right 5 seconds   e edit the line
t transcribe the open timeline   o transcribe a file   s add as subtitles in DaVinci
c copy text   p copy file path   f show in Finder   x cancel   q quit"""
STAGES = {
    "starting": "Starting",
    "export": "Getting audio from Resolve",
    "file": "Reading the file",
    "transcribe": "Transcribing",
    "download": "Downloading model",
    "subtitles": "Adding subtitles to DaVinci",
}
ORANGE, AMBER, INK = "#fd4b01", "#ffa27a", "#1a1c22"  # the logo's colours, and a light orange for small text
THEME = Theme(
    name="ordrett",
    dark=True,
    primary=ORANGE,
    secondary="#8b8890",
    accent=AMBER,
    warning="#ffd28a",
    error="#ff8f8f",
    success=AMBER,
    foreground="#f6f3f0",
    background="#111216",
    surface=INK,
    panel="#262931",
)


def minutes(seconds: float) -> str:
    return f"{seconds:.0f} s" if seconds < 60 else f"{seconds // 60:.0f} min {seconds % 60:.0f} s"


def row(entry: dict[str, Any]) -> Option:
    when = entry["created"][:16].replace("T", " ")
    return Option(
        Text.assemble((entry["timeline"], "bold"), "\n", (f"{when}  {entry['model']}", "dim")), id=entry["id"]
    )


def line(segment: dict[str, Any], playing: int | None = None) -> Text:
    """One line of the transcript. playing is the index of the word being said."""
    text = Text.assemble((segment["timecode"], AMBER), "  ")
    for i, w in enumerate(segment["shown"]):
        text.append(w["word"], f"bold {INK} on {ORANGE}" if i == playing else "")
        text.append(" ")
    if not segment["shown"]:
        text.append("Removed line", "dim")
    return text


def started(items: list[dict[str, Any]], at: float) -> int:
    """Index of the last item that has started, or -1."""
    return bisect_right(items, at + 0.02, key=lambda item: item["start"]) - 1


class Reader(OptionList):
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("left", "app.skip(-5)", show=False),
        Binding("right", "app.skip(5)", show=False),
    ]


class Dialog(ModalScreen[Any]):
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "dismiss(None)", "Close")]

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "close":
            self.dismiss(None)
        else:
            self.submit()

    def on_input_submitted(self) -> None:
        self.submit()

    def submit(self) -> None:
        raise NotImplementedError


Choice = tuple[str, str, str | None]  # model, language and the file, or None for the timeline


class TranscribeDialog(Dialog):
    """Reads the open timeline, so what is shown is what will be transcribed."""

    TITLE_TEXT = "Transcribe the open timeline"
    WAITING = "Connecting to DaVinci Resolve"

    def __init__(self, model: str, language: str) -> None:
        super().__init__()
        self.model, self.language, self.ready = model, language, False
        self.catalog = {m["id"]: m for m in models.catalog()}

    def compose(self) -> ComposeResult:
        choices = [
            (m["name"] + ("" if m["installed"] else " (not downloaded)"), key)
            for key, m in self.catalog.items()
        ]
        with Vertical(classes="dialog"):
            yield Label(self.TITLE_TEXT, classes="title")
            yield from self.source()
            yield Label("Model")
            yield Select(
                choices,
                value=self.model if self.model in self.catalog else choices[0][1],
                allow_blank=False,
                id="model",
            )
            yield Label("Spoken language")
            yield Select(
                [(name, key) for key, name in LANGUAGES.items()],
                value=self.language,
                allow_blank=False,
                id="language",
            )
            with Horizontal(classes="buttons"):
                yield Button("Cancel", id="close")
                yield Button("Transcribe", variant="primary", id="go", disabled=True)

    def source(self) -> ComposeResult:
        yield Static(self.WAITING, id="timeline", markup=False)

    def on_mount(self) -> None:
        self.begin()

    def begin(self) -> None:
        self.load()

    @work(thread=True)
    def load(self) -> None:
        try:
            t = read_timeline()
            on = sum(track["enabled"] for track in t["tracks"])
            text = (
                f"{t['timeline']}\n{t['project']}, {minutes(t['duration'])}, {t['fps']:g} fps\n"
                f"{on} of {len(t['tracks'])} audio tracks are on. Muted tracks are left out."
            )
            ready = t["duration"] > 0
        except OrdrettError as e:
            text, ready = str(e), False
        self.app.call_from_thread(self.loaded, text, ready)

    def loaded(self, text: str, ready: bool) -> None:
        if self.is_attached:
            self.ready = ready
            self.query_one("#timeline", Static).update(text)
            self.refresh_button()

    def on_select_changed(self) -> None:
        self.refresh_button()

    def refresh_button(self) -> None:
        installed = self.catalog[self.query_one("#model", Select).value]["installed"]
        button = self.query_one("#go", Button)
        button.label = "Transcribe" if installed else "Download model"
        button.disabled = installed and not self.ready

    def submit(self) -> None:
        if not self.query_one("#go", Button).disabled:  # enter in the path field also gets here
            self.dismiss(self.choice())

    def choice(self) -> Choice:
        model, language = (cast(str, self.query_one(name, Select).value) for name in ("#model", "#language"))
        return model, language, None


def typed_path(text: str) -> str:
    """The path in a text. A file dragged into a terminal arrives quoted or with backslashes."""
    text = text.strip()
    if text and not Path(text).expanduser().is_file():
        try:
            parts = shlex.split(text)
        except ValueError:
            return text
        if len(parts) == 1:
            return parts[0]
    return text


class FileDialog(TranscribeDialog):
    """The same choices, for a video or audio file."""

    TITLE_TEXT = "Transcribe a file"
    WAITING = "Drag a video or audio file here, or type its path."

    def __init__(self, model: str, language: str, file: str) -> None:
        super().__init__(model, language)
        self.file = file

    def source(self) -> ComposeResult:
        yield Input(self.file, placeholder="Path to the file", id="file")
        yield from super().source()

    def begin(self) -> None:  # not on_mount, because Textual also runs the one it replaces
        self.query_one("#file", Input).focus()

    def on_input_changed(self) -> None:
        self.file = typed_path(self.query_one("#file", Input).value)
        self.loaded(self.WAITING, False)
        if self.file:
            self.read_file(self.file)

    @work(thread=True)
    def read_file(self, path: str) -> None:
        try:
            f = media.describe(path)
            kind = f"Video, {f['fps']:g} fps" if f["video"] else "Audio"
            text = f"{f['name']}\n{kind}" + (f", {minutes(f['duration'])}" if f["duration"] else "")
            if len(f["tracks"]) > 1:
                text += f"\nThe {len(f['tracks'])} audio tracks are mixed together."
            ready = True
        except OrdrettError as e:
            text, ready = str(e), False
        self.app.call_from_thread(self.show_file, path, text, ready)

    def show_file(self, path: str, text: str, ready: bool) -> None:
        if path == self.file:  # not when the path has been changed since
            self.loaded(text, ready)

    def choice(self) -> Choice:
        model, language, _ = super().choice()
        return model, language, str(Path(self.file).expanduser().resolve()) if self.ready else self.file


class SubtitleDialog(Dialog):
    FIELDS = (
        ("words", "Maximum words per subtitle (empty for no limit)"),
        ("chars", "Maximum characters per line"),
        ("lines", "Lines (1 or 2)"),
        ("gap", "Gap between subtitles (frames)"),
    )

    def __init__(self, data: dict[str, Any]) -> None:
        super().__init__()
        self.data = data
        self.options: subtitles.Options | None = None

    def compose(self) -> ComposeResult:
        saved = asdict(subtitles.saved())
        with Vertical(classes="dialog"):
            yield Label("Add subtitles to DaVinci", classes="title")
            for name, label in self.FIELDS:
                with Horizontal(classes="field"):
                    yield Label(label)
                    yield Input(
                        str(saved[name] or "") if name == "words" else str(saved[name]),
                        type="integer",
                        id=name,
                    )
            yield Label("", id="count", markup=False)
            yield VerticalScroll(Static("", id="preview", markup=False))
            with Horizontal(classes="buttons"):
                yield Button("Cancel", id="close")
                yield Button("Add", variant="primary", id="go")

    def on_mount(self) -> None:
        self.preview()

    def on_input_changed(self) -> None:
        self.preview()

    def preview(self) -> None:
        try:
            values = {name: self.query_one(f"#{name}", Input).value for name, _ in self.FIELDS}
            options = self.options = subtitles.Options(**{k: int(v or 0) for k, v in values.items()})
            fps = true_fps(self.data["fps"])
            blocks = subtitles.build(self.data["segments"], options, fps)
            text = Text("\n").join(
                Text.assemble((f"{b['start'] / fps:7.2f} s  ", AMBER), b["text"].replace("\n", " / "))
                for b in blocks[:40]
            )
            count = f"{len(blocks)} subtitles"
        except (OrdrettError, ValueError) as e:
            self.options, text = None, Text()
            count = str(e) if isinstance(e, OrdrettError) else "Use whole numbers."
        self.query_one("#count", Label).update(count)
        self.query_one("#preview", Static).update(text)
        self.query_one("#go", Button).disabled = self.options is None

    def submit(self) -> None:
        if self.options:
            self.dismiss(self.options)


class LineEditor(TextArea):
    """Enter saves, because a line of a transcript has no line breaks."""

    async def _on_key(self, event: events.Key) -> None:
        if event.key == "enter":
            event.stop()
            event.prevent_default()
            cast(Dialog, self.screen).submit()
        else:
            await super()._on_key(event)


class EditDialog(Dialog):
    BINDINGS: ClassVar[list[BindingType]] = [Binding("ctrl+l", "listen", "Play line")]

    def __init__(self, segment: dict[str, Any]) -> None:
        super().__init__()
        self.segment = segment

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(f"Edit the line at {self.segment['timecode']}", classes="title")
            yield LineEditor(self.segment["text"], id="editor")
            yield Label("Enter saves. Leave it empty to remove the line. ctrl+l plays it.", classes="hint")
            with Horizontal(classes="buttons"):
                yield Button("Play line", id="listen")
                yield Button("Cancel", id="close")
                yield Button("Save", variant="primary", id="go")

    def on_mount(self) -> None:
        editor = self.query_one("#editor", LineEditor)
        editor.focus()
        editor.move_cursor(editor.document.end)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "listen":
            event.stop()
            self.action_listen()
        else:
            super().on_button_pressed(event)

    def action_listen(self) -> None:
        cast(OrdrettTUI, self.app).play(self.segment["start"], self.segment["end"])

    def submit(self) -> None:
        self.dismiss(self.query_one("#editor", LineEditor).text)


class OrdrettTUI(App[None]):
    TITLE = "Ordrett"
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    #side { width: 40%; max-width: 44; border: round $secondary; border-title-color: $secondary; }
    #filter { border: none; height: 1; margin: 0 1 1 1; padding: 0; }
    #list { height: 1fr; border: none; background: transparent; }
    #right { border: round $primary; border-title-color: $primary; padding: 0 1; }
    #right:focus-within { border: round $accent; }
    #reader { height: 1fr; border: none; background: transparent; }
    #reader > .option-list--option-highlighted { background: $panel; color: $foreground; text-style: none; }
    #empty { padding: 0 1; }
    #editor { height: 6; }
    .hint { color: $text-muted; }
    #job { height: 1; padding: 0 1; display: none; }
    #job.active { display: block; }
    #stage { width: auto; margin-right: 2; }
    Dialog { align: center middle; }
    .dialog { width: 72; height: auto; max-height: 100%; overflow-y: auto; }
    .dialog { padding: 0 2; border: round $primary; background: $surface; }
    .title { text-style: bold; margin-bottom: 1; }
    #timeline { margin-bottom: 1; }
    #file { margin-bottom: 1; }
    .field { height: 1; margin-bottom: 1; }
    .field Label { width: 1fr; }
    .field Input { width: 10; height: 1; border: none; padding: 0 1; background: $panel; }
    .field Input:focus { background: $primary 30%; }
    .dialog VerticalScroll { height: 5; background: $background; }
    .buttons { height: 3; align-horizontal: right; margin-top: 1; }
    .buttons Button { margin-left: 2; }
    Button.-primary, Button.-primary:hover, Button.-primary:focus { color: $surface; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("t", "transcribe", "Transcribe"),
        Binding("o", "open_file", "File"),
        Binding("space", "play", "Play"),
        Binding("e", "edit", "Edit"),
        Binding("s", "subtitles", "Subtitles"),
        Binding("c", "copy_text", "Copy", show=False),
        Binding("p", "copy_path", "Copy path", show=False),
        Binding("f", "reveal", "Finder", show=False),
        Binding("slash", "focus_filter", "Filter", show=False),
        Binding("x", "cancel", "Cancel", show=False),  # shown beside the progress instead
        Binding("question_mark", "help", "Help", key_display="?"),
        Binding("q", "quit", "Quit"),
        Binding("j", "cursor(1)", "Down", show=False),
        Binding("k", "cursor(-1)", "Up", show=False),
        Binding("escape", "focus_list", "List", show=False),
    ]

    def __init__(self, jobs: Jobs | None = None, player: Player | None = None) -> None:
        super().__init__()
        self.jobs = jobs or Jobs(log=LOG)
        self.player = player or Player()
        self.marked = (-1, -1)  # the line and word being said
        self.entries: list[dict[str, Any]] = []
        self.data: dict[str, Any] | None = None  # the transcript being shown
        self.active = False
        self.model, self.language = models.DEFAULT_MODEL, "no"
        self.file = ""  # kept while a model is downloaded

    def compose(self) -> ComposeResult:
        with Horizontal():
            with Vertical(id="side"):
                yield Input(placeholder="/ to filter", id="filter")
                yield OptionList(id="list")
            with Vertical(id="right"):
                yield Static(id="empty", markup=False)
                yield Reader(id="reader")
        with Horizontal(id="job"):
            yield Label("", id="stage", markup=False)
            yield ProgressBar(total=100, show_eta=False, id="bar")
            yield Label("x cancels", classes="hint")
        yield Footer()

    def on_mount(self) -> None:
        self.register_theme(THEME)
        self.theme = "ordrett"
        self.query_one("#side").border_title = "Transcripts"
        self.query_one("#list").focus()
        self.reload()
        self.set_interval(0.3, self.follow)
        self.set_interval(0.1, self.mark)

    # The list and the transcript

    def reload(self, select: str | None = None) -> None:
        self.entries = library.entries()
        self.show_entries(select)

    def show_entries(self, select: str | None = None) -> None:
        words = self.query_one("#filter", Input).value.lower().split()
        shown = [
            e
            for e in self.entries
            if all(w in f"{e['project']} {e['timeline']} {e['model']} {e['created']}".lower() for w in words)
        ]
        listing = self.query_one("#list", OptionList)
        listing.clear_options()
        listing.add_options(row(e) for e in shown)
        if shown:
            ids = [e["id"] for e in shown]
            listing.highlighted = ids.index(select) if select in ids else 0
        else:
            self.show(None)

    def on_input_changed(self, event: Input.Changed) -> None:
        self.show_entries()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.action_focus_list()

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option_list.id == "list" and event.option_id:
            self.show(event.option_id)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id == "reader":
            self.play_from_line()
        else:
            self.query_one("#reader").focus()

    def show(self, entry_id: str | None, at: int = 0) -> None:
        """Open a transcript, with the cursor on the given line."""
        if self.data and self.data["id"] != entry_id:
            self.player.stop()
            self.player.position = 0.0
        right, reader, empty = (
            self.query_one("#right"),
            self.query_one("#reader", Reader),
            self.query_one("#empty", Static),
        )
        self.data, self.marked = None, (-1, -1)
        right.border_title = ""
        reader.clear_options()
        reader.display, empty.display = False, True
        if entry_id is None:
            empty.update(
                "No matches."
                if self.entries
                else "No transcripts yet. Open a timeline in DaVinci Resolve and press t, "
                "or press o for a file."
            )
            return
        try:
            folder = library.folder(entry_id)
            data = library.read(folder)
        except (OrdrettError, OSError, ValueError) as e:
            empty.update(f"Could not read the transcript. {e}")
            return
        for s in data["segments"]:
            s["shown"] = subtitles.words(s)
        self.data = {**data, "folder": folder, "id": entry_id}
        place = "File" if data.get("source") else data["project"]
        right.border_title = Text(f"{place} / {data['timeline']}, {minutes(data['duration'])}")
        if not data["segments"]:
            empty.update("No speech was found.")
            return
        reader.display, empty.display = True, False
        reader.add_options(line(s) for s in data["segments"])
        reader.highlighted = at

    def action_cursor(self, step: int) -> None:
        reader = self.query_one("#reader", Reader)
        listing = reader if self.focused is reader else self.query_one("#list", OptionList)
        listing.action_cursor_down() if step > 0 else listing.action_cursor_up()

    def action_focus_filter(self) -> None:
        self.query_one("#filter").focus()

    def action_focus_list(self) -> None:
        self.query_one("#list").focus()

    def action_help(self) -> None:
        self.notify(HELP, title="Keys", timeout=10)

    # The open transcript

    def current(self) -> dict[str, Any] | None:
        if not self.data:
            self.notify("Choose a transcript first.", severity="warning")
        return self.data

    def copy(self, text: str, what: str) -> None:
        # The terminal's own clipboard codes do not work in Terminal.app.
        subprocess.run(
            ["pbcopy"], input=text, encoding="utf-8", env={**os.environ, "LC_ALL": "en_US.UTF-8"}, check=False
        )
        self.notify(f"Copied the {what}.")

    def action_copy_text(self) -> None:
        if data := self.current():
            self.copy((data["folder"] / "transcript.md").read_text(encoding="utf-8"), "text")

    def action_copy_path(self) -> None:
        if data := self.current():
            self.copy(str(data["folder"] / "transcript.md"), "file path")

    def action_reveal(self) -> None:
        if data := self.current():
            subprocess.run(["open", "-R", str(data["folder"] / "transcript.md")], check=False)

    # Listening and correcting

    def play(self, at: float, until: float | None = None) -> None:
        if not self.data:
            return
        try:
            self.player.play(library.audio(self.data["folder"]), at, until)
        except OrdrettError as e:
            self.notify(str(e), severity="error")
        self.mark()

    def play_from_line(self) -> None:
        index = self.query_one("#reader", Reader).highlighted
        if self.data and index is not None:
            self.play(self.data["segments"][index]["start"])

    def action_play(self) -> None:
        if self.player.playing():
            self.player.stop()
        elif data := self.current():
            index = self.query_one("#reader", Reader).highlighted
            if index is None:
                self.play(0)
            elif index == started(data["segments"], self.player.position):
                self.play(self.player.position)  # continue after a pause
            else:
                self.play_from_line()

    def action_skip(self, seconds: int) -> None:
        if self.data and self.player.playing():
            self.play(min(max(self.player.position + seconds, 0), self.data["duration"]))

    def mark(self) -> None:
        """Follow the audio: show the word being said, and keep the cursor on its line."""
        if not self.data or not self.player.playing():
            return
        segments, at = self.data["segments"], self.player.position
        index = started(segments, at)
        now = (index, started(segments[index]["shown"], at) if index >= 0 else -1)
        if now == self.marked:
            return
        reader, before = self.query_one("#reader", Reader), self.marked[0]
        if before >= 0 and before != index:
            reader.replace_option_prompt_at_index(before, line(segments[before]))
        if index >= 0:
            reader.replace_option_prompt_at_index(index, line(segments[index], now[1]))
            if before != index and (before < 0 or reader.highlighted == before):  # unless the user moved away
                reader.highlighted = index
        self.marked = now

    def action_edit(self) -> None:
        index = self.query_one("#reader", Reader).highlighted
        if (data := self.current()) and index is not None:
            self.player.stop()
            self.push_screen(
                EditDialog(data["segments"][index]), lambda text: self.correct(data, index, text)
            )

    def correct(self, data: dict[str, Any], index: int, text: str | None) -> None:
        self.player.stop()
        before = data["segments"][index]["text"]
        if text is None or " ".join(text.split()) == before:
            return
        try:
            library.correct(data["folder"], index, before, text)
        except (OrdrettError, OSError) as e:
            self.notify(str(e), severity="error")
        else:
            self.notify("Saved.")
        self.show(data["id"], index)

    # Jobs

    def start_job(self, kind: str, args: list[str]) -> bool:
        try:
            self.jobs.start(kind, args)
        except OrdrettError as e:
            self.notify(str(e), severity="error")
            return False
        self.active = True
        self.follow()
        return True

    def follow(self) -> None:
        """Show the running job, and act once when it ends."""
        if not self.active or not self.is_running:  # the timer can tick once more while the app closes
            return
        state = self.jobs.state
        self.query_one("#job").set_class(state["stage"] not in FINAL, "active")
        if state["stage"] not in FINAL:
            self.query_one("#stage", Label).update(STAGES[state["stage"]])
            progress = state.get("progress") or 0
            self.query_one("#bar", ProgressBar).update(
                total=100 if progress else None, progress=progress * 100
            )
            return
        self.active = False
        if state["stage"] == "error":
            self.notify(state["message"], severity="error", timeout=12)
        elif state["stage"] == "cancelled":
            self.notify("Cancelled.")
        elif state["kind"] == "transcribe":
            self.query_one("#filter", Input).value = ""
            self.reload(state["id"])
            self.notify("The transcript is ready.")
        else:
            ready = "The model is ready. Press t for the timeline or o for a file."
            self.notify(state.get("message") or ready, timeout=12)

    def busy(self) -> bool:
        if self.jobs.running():
            self.notify("Something is already running. Press x to cancel it.", severity="warning")
        return self.jobs.running()

    def action_transcribe(self) -> None:
        if not self.busy():
            self.push_screen(TranscribeDialog(self.model, self.language), self.transcribe)

    def action_open_file(self) -> None:
        if not self.busy():
            self.push_screen(FileDialog(self.model, self.language, self.file), self.transcribe)

    def transcribe(self, choice: Choice | None) -> None:
        if not choice:
            return
        self.model, self.language, file = choice
        self.file = file or ""
        if next(m["installed"] for m in models.catalog() if m["id"] == self.model):
            given = [file] if file else []
            self.start_job(
                "transcribe", ["transcribe", *given, "--model", self.model, "--language", self.language]
            )
            self.file = ""
        else:
            self.start_job("download", ["models", "download", self.model])

    def action_subtitles(self) -> None:
        if not self.busy() and (data := self.current()):
            if data.get("source"):
                self.notify(library.NO_TIMELINE, severity="warning", timeout=8)
            elif any(s["text"] for s in data["segments"]):
                self.push_screen(SubtitleDialog(data), lambda options: self.add_subtitles(data, options))
            else:
                self.notify("This transcript has no text to add.", severity="warning")

    def add_subtitles(self, data: dict[str, Any], options: subtitles.Options | None) -> None:
        if options:
            flags = [part for key, value in asdict(options).items() for part in (f"--{key}", str(value))]
            if self.start_job("subtitles", ["subtitles", str(data["folder"]), *flags]):
                subtitles.save(options)

    def action_cancel(self) -> None:
        if self.jobs.running():
            self.query_one("#stage", Label).update("Cancelling")
            self.jobs.cancel()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool:
        # Keys for the main screen must not act behind a dialog.
        return not (
            isinstance(self.screen, ModalScreen)
            and action
            in {
                "transcribe",
                "open_file",
                "subtitles",
                "copy_text",
                "copy_path",
                "reveal",
                "focus_filter",
                "cursor",
                "focus_list",
                "quit",
                "play",
                "edit",
            }
        )


def run_tui() -> None:
    tui = OrdrettTUI()
    try:
        tui.run()
    finally:
        tui.player.stop()
        tui.jobs.cancel(wait=True)  # lets a running job put things back in Resolve
