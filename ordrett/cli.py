"""Command line. The app window and the TUI run these same commands, so all three behave alike.

Only results go to stdout. Progress and errors go to stderr, with exit code 1 for errors and
130 when cancelled. The hidden --events flag prints JSON lines instead, for the interfaces.
"""

import json as jsonlib
import signal
import sys
from collections.abc import Callable
from io import TextIOWrapper
from pathlib import Path
from typing import Annotated, Any, Never, cast

import typer

from . import config, library, settings, subtitles
from . import models as model_store

app = typer.Typer(
    help="Transcribe DaVinci Resolve timelines and your own files locally. "
    "Without a command, the app window opens.",
    pretty_exceptions_enable=False,
    add_completion=False,
)
models_app = typer.Typer(help="List, download or add models.")
app.add_typer(models_app, name="models")

Json = Annotated[bool, typer.Option("--json", help="Print JSON for piping.")]
Events = Annotated[bool, typer.Option("--events", hidden=True)]
DEFAULTS = subtitles.Options()
LABELS = {
    "export": "Exporting audio from Resolve",
    "file": "Reading the file",
    "transcribe": "Transcribing",
    "download": "Downloading model",
    "subtitles": "Adding subtitles to Resolve",
}


class Cancelled(BaseException):
    pass


SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)  # SIGHUP: the terminal window was closed


def _cancel(*_: object) -> Never:
    for s in SIGNALS:
        signal.signal(s, signal.SIG_IGN)  # let cleanup in Resolve finish
    raise Cancelled


def _emitter(as_events: bool) -> Callable[[str, float], None]:
    last: tuple[str, int] | None = None

    def emit(stage: str, progress: float) -> None:
        nonlocal last
        key = (stage, int(progress * 100))
        if key == last:
            return
        last = key
        if as_events:
            print(jsonlib.dumps({"stage": stage, "progress": round(progress, 3)}), flush=True)
        else:
            print(f"\r{LABELS[stage]}: {key[1]:3}%   ", end="", file=sys.stderr, flush=True)

    return emit


def _done(events: bool, text: str, **fields: Any) -> None:
    """The result: an event for the interfaces, or plain text on stdout."""
    if events:
        print(jsonlib.dumps({"stage": "done", **fields}), flush=True)
    else:
        print(file=sys.stderr)  # ends the progress line
        print(text)


@app.callback(invoke_without_command=True)
def start(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        window()
    elif ctx.invoked_subcommand not in ("app", "tui"):
        for s in SIGNALS:
            signal.signal(s, _cancel)


@app.command("app")
def window(
    no_window: Annotated[
        bool, typer.Option("--no-window", help="Only serve the page, for a browser.")
    ] = False,
    port: Annotated[int, typer.Option(help="Port for the page, 0 for any free one.")] = 0,
) -> None:
    """Open the app window (default)."""
    from . import server

    server.main(window=not no_window, port=port)


@app.command()
def tui() -> None:
    """Open Ordrett in the terminal."""
    from .tui import run_tui

    run_tui()


@app.command()
def timeline(
    json: Json = False,
    clips: Annotated[bool, typer.Option("--clips", help="Include the audio clips in the JSON.")] = False,
) -> None:
    """Show the timeline open in Resolve."""
    from . import resolve

    project, opened = resolve.current(resolve.connect())
    info = resolve.describe(project, opened)
    if clips:
        info["clips"] = resolve.clips(opened)
    if json:
        print(jsonlib.dumps(info, ensure_ascii=False))
        return
    on = [str(t["index"]) for t in info["tracks"] if t["enabled"]]
    print(f"{info['project']} / {info['timeline']}")
    print(f"{info['start_timecode']} to {info['end_timecode']}, {info['fps']:g} fps")
    if info["in_timecode"]:
        print(f"In and out: {info['in_timecode']} to {info['out_timecode']}")
    print(f"Audio tracks on: {', '.join(on) or 'none'} (of {len(info['tracks'])})")


@app.command()
def transcribe(
    file: Annotated[
        str | None, typer.Argument(help="A video or audio file. Leave it out for the open timeline.")
    ] = None,
    model: Annotated[str, typer.Option(help="Model id, see: ordrett models")] = model_store.DEFAULT_MODEL,
    language: Annotated[str, typer.Option(help="Language code such as no, nn or en, or auto.")] = "no",
    start: Annotated[
        str | None, typer.Option("--from", metavar="TC", help="Start timecode, HH:MM:SS:FF.")
    ] = None,
    end: Annotated[str | None, typer.Option("--to", metavar="TC", help="End timecode, HH:MM:SS:FF.")] = None,
    audio: Annotated[
        str | None, typer.Option(help="Save the audio as flac or mp3. Without it, the app's choice is used.")
    ] = None,
    events: Events = False,
) -> None:
    """Transcribe the open timeline, or a file, and print the transcript's path."""
    from . import pipeline

    audio = audio or settings.read()["audio"]
    if audio not in settings.AUDIO_FORMATS:
        raise config.OrdrettError(f"Choose one of these for --audio: {', '.join(settings.AUDIO_FORMATS)}.")
    spoken = None if language == "auto" else language
    if file:
        folder = pipeline.run_file(file, model, spoken, start, end, _emitter(events), audio)
    else:
        folder = pipeline.run(model, spoken, start, end, _emitter(events), audio)
    _done(events, str(folder / "transcript.md"), id=str(folder.relative_to(config.LIBRARY)))


@app.command("subtitles")
def add_subtitles(
    transcript: Annotated[str, typer.Argument(help="Path to the transcript.md or its folder.")],
    words: Annotated[int, typer.Option(help="Maximum words per subtitle, 0 for no limit.")] = DEFAULTS.words,
    chars: Annotated[int, typer.Option(help="Maximum characters per line.")] = DEFAULTS.chars,
    lines: Annotated[int, typer.Option(help="1 or 2 lines.")] = DEFAULTS.lines,
    gap: Annotated[int, typer.Option(help="Empty frames between subtitles.")] = DEFAULTS.gap,
    events: Events = False,
) -> None:
    """Add a saved transcript to its timeline as a subtitle track."""
    from . import pipeline

    options = subtitles.Options(words, chars, lines, gap)
    given = Path(transcript).expanduser()
    if given.is_absolute() or given.exists():
        given = given.resolve()
        folder = given if given.is_dir() else given.parent
        if not (folder / "transcript.json").exists():
            raise config.OrdrettError("That is not an Ordrett transcript.")
    else:
        folder = library.folder(transcript)
    _emitter(events)("subtitles", 0)
    message = pipeline.add_subtitles(folder, options)
    _done(events, message, message=message)


@app.command("list")
def list_transcripts(json: Json = False) -> None:
    """List saved transcripts, newest first."""
    items = library.entries()
    if json:
        print(jsonlib.dumps(items, ensure_ascii=False))
        return
    for e in items:
        print(f"{e['created']}  {e['model']:24} {e['path']}/transcript.md")


def _catalog_text() -> str:
    return "\n".join(
        f"{m['id']:26} {'ready' if m['installed'] else 'not downloaded':15} {m['repo']}"
        for m in model_store.catalog()
    )


@models_app.callback(invoke_without_command=True)
def models(ctx: typer.Context, json: Json = False) -> None:
    if ctx.invoked_subcommand is None:
        list_models(json)


@models_app.command("list")
def list_models(json: Json = False) -> None:
    """List the models (default)."""
    print(jsonlib.dumps(model_store.catalog(), ensure_ascii=False) if json else _catalog_text())


@models_app.command()
def download(
    model: Annotated[str, typer.Argument(help="Model id.")] = model_store.DEFAULT_MODEL,
    events: Events = False,
) -> None:
    """Download one of the default models, or continue a download."""
    emit = _emitter(events)
    model_store.download(model, lambda p: emit("download", p))
    _done(events, _catalog_text(), model=model)


@models_app.command()
def add(
    source: Annotated[
        str, typer.Argument(help="Hugging Face repo or link, or a folder with a Whisper model.")
    ],
    events: Events = False,
) -> None:
    """Add another Whisper model."""
    emit = _emitter(events)
    model = model_store.add(source, lambda p: emit("download", p))
    _done(events, _catalog_text(), model=model)


@models_app.command()
def remove(model: Annotated[str, typer.Argument(help="Model id.")]) -> None:
    """Delete a model you have added."""
    model_store.remove(model)
    print(_catalog_text())


def main() -> None:
    # The terminal's locale may be ASCII, which cannot carry æ, ø and å.
    cast(TextIOWrapper, sys.stdout).reconfigure(encoding="utf-8")
    cast(TextIOWrapper, sys.stderr).reconfigure(encoding="utf-8", errors="replace")
    events = "--events" in sys.argv

    def report(stage: str, text: str, **fields: Any) -> None:
        if events:
            print(jsonlib.dumps({"stage": stage, **fields}), flush=True)
        else:
            print(f"\n{text}", file=sys.stderr)

    try:
        app(prog_name="ordrett")
    except Cancelled:
        report("cancelled", "Cancelled.")
        sys.exit(130)
    except Exception as e:
        if not isinstance(e, config.OrdrettError):
            import traceback

            traceback.print_exc()
        message = str(e) or type(e).__name__
        report("error", message, message=message)
        sys.exit(1)


if __name__ == "__main__":
    main()
