"""Command line. The app window runs these same commands, so both behave alike."""
import argparse
import json
import signal
import sys
from pathlib import Path

from . import config, library, models, subtitles


class Cancelled(BaseException):
    pass


def _cancel(*_):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)  # let cleanup in Resolve finish
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    raise Cancelled


LABELS = {"export": "Exporting audio from Resolve", "transcribe": "Transcribing", "download": "Downloading model",
          "subtitles": "Adding subtitles to Resolve"}


def _emitter(as_events: bool):
    last = [None]

    def emit(stage, progress):
        key = (stage, int(progress * 100))
        if key == last[0]:
            return
        last[0] = key
        if as_events:
            print(json.dumps({"stage": stage, "progress": round(progress, 3)}), flush=True)
        else:
            print(f"\r{LABELS[stage]}: {key[1]:3}%   ", end="", file=sys.stderr, flush=True)

    return emit


def _timeline(args):
    from . import resolve
    info = resolve.describe(*resolve.current(resolve.connect()))
    if args.json:
        print(json.dumps(info, ensure_ascii=False))
        return
    on = [str(t["index"]) for t in info["tracks"] if t["enabled"]]
    print(f"{info['project']} / {info['timeline']}")
    print(f"{info['start_timecode']} to {info['end_timecode']}, {info['fps']:g} fps")
    print(f"Audio tracks on: {', '.join(on) or 'none'} (of {len(info['tracks'])})")


def _models(args):
    emit = _emitter(args.events)
    if args.action == "download":
        models.download(args.target or models.DEFAULT_MODEL, lambda p: emit("download", p))
    elif args.action == "add":
        if not args.target:
            raise config.OrdrettError("Give a folder or a Hugging Face repo to add.")
        models.add(args.target, lambda p: emit("download", p))
    if args.events:
        print(json.dumps({"stage": "done"}), flush=True)
    elif args.json:
        print(json.dumps(models.catalog(), ensure_ascii=False))
    else:
        if args.action != "list":
            print(file=sys.stderr)
        for m in models.catalog():
            print(f"{m['id']:26} {'ready' if m['installed'] else 'not downloaded':15} {m['repo']}")


def _transcribe(args):
    from . import pipeline
    language = None if args.language == "auto" else args.language
    folder = pipeline.run(args.model, language, args.start, args.end, _emitter(args.events))
    if args.events:
        print(json.dumps({"stage": "done", "id": str(folder.relative_to(config.LIBRARY))}), flush=True)
    else:
        print(file=sys.stderr)
        print(folder / "transcript.md")


def _subtitles(args):
    from . import pipeline
    options = subtitles.Options(args.words, args.chars, args.lines, args.gap)
    given = Path(args.transcript).expanduser()
    if given.is_absolute() or given.exists():
        given = given.resolve()
        folder = given if given.is_dir() else given.parent
        if not (folder / "transcript.json").exists():
            raise config.OrdrettError("That is not an Ordrett transcript.")
    else:
        folder = library.folder(args.transcript)
    _emitter(args.events)("subtitles", 0)
    message = pipeline.add_subtitles(folder, options)
    if args.events:
        print(json.dumps({"stage": "done", "message": message}), flush=True)
    else:
        print(file=sys.stderr)
        print(message)


def _list(args):
    items = library.entries()
    if args.json:
        print(json.dumps(items, ensure_ascii=False))
    for e in [] if args.json else items:
        print(f"{e['created']}  {e['model']:24} {e['path']}/transcript.md")


def _app(args):
    from . import server
    server.main(window=not args.no_window, port=args.port)


def parser():
    p = argparse.ArgumentParser(prog="ordrett", description="Transcribe DaVinci Resolve timelines locally.")
    sub = p.add_subparsers(dest="command")
    a = sub.add_parser("app", help="open the app window (default)")
    a.add_argument("--no-window", action="store_true", help="only serve the page, for a browser")
    a.add_argument("--port", type=int, default=0)
    a.set_defaults(run=_app)
    t = sub.add_parser("timeline", help="show the timeline open in Resolve")
    t.add_argument("--json", action="store_true")
    t.set_defaults(run=_timeline)
    m = sub.add_parser("models", help="list, download or add models")
    m.add_argument("action", nargs="?", choices=["list", "download", "add"], default="list")
    m.add_argument("target", nargs="?", help="model id, Hugging Face repo or folder")
    m.add_argument("--json", action="store_true")
    m.add_argument("--events", action="store_true", help=argparse.SUPPRESS)
    m.set_defaults(run=_models)
    r = sub.add_parser("transcribe", help="transcribe the open timeline; prints the transcript's path")
    r.add_argument("--model", default=models.DEFAULT_MODEL)
    r.add_argument("--language", default="no", help="language code such as no, nn or en, or auto (default: no)")
    r.add_argument("--from", dest="start", metavar="TC", help="start timecode, HH:MM:SS:FF")
    r.add_argument("--to", dest="end", metavar="TC", help="end timecode, HH:MM:SS:FF")
    r.add_argument("--events", action="store_true", help=argparse.SUPPRESS)
    r.set_defaults(run=_transcribe)
    s = sub.add_parser("subtitles", help="add a saved transcript to its timeline as a subtitle track")
    s.add_argument("transcript", help="path to the transcript.md or its folder")
    d = subtitles.Options()
    s.add_argument("--words", type=int, default=d.words, help="maximum words per subtitle, 0 for no limit (default)")
    s.add_argument("--chars", type=int, default=d.chars, help=f"maximum characters per line (default: {d.chars})")
    s.add_argument("--lines", type=int, default=d.lines, help=f"1 or 2 lines (default: {d.lines})")
    s.add_argument("--gap", type=int, default=d.gap, help=f"empty frames between subtitles (default: {d.gap})")
    s.add_argument("--events", action="store_true", help=argparse.SUPPRESS)
    s.set_defaults(run=_subtitles)
    ls = sub.add_parser("list", help="list saved transcripts")
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(run=_list)
    return p


def main():
    # The terminal's locale may be ASCII, which cannot carry æ, ø and å.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(sys.argv[1:] or ["app"])
    if args.command != "app":
        signal.signal(signal.SIGTERM, _cancel)
        signal.signal(signal.SIGINT, _cancel)
    events = getattr(args, "events", False)
    try:
        args.run(args)
    except Cancelled:
        print(json.dumps({"stage": "cancelled"}) if events else "\nCancelled.", file=sys.stdout if events else sys.stderr, flush=True)
        sys.exit(130)
    except Exception as e:
        if not isinstance(e, config.OrdrettError):
            import traceback
            traceback.print_exc()
        message = str(e) or type(e).__name__
        if events:
            print(json.dumps({"stage": "error", "message": message}), flush=True)
        else:
            print(f"\n{message}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
