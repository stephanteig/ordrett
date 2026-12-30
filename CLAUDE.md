# Ordrett

Local transcription for DaVinci Resolve timelines. See README.md for use.

## Layout
- `resolve.py` everything that touches Resolve. Rendering changes the page, render settings and in/out marks; `_preserved` must restore all of them.
- `models.py` downloads original Hugging Face Whisper weights and converts them to MLX.
- `transcribe.py`, `library.py`, `pipeline.py` run the model, write files, tie it together.
- `subtitles.py` builds subtitle blocks from word timings, in whole frames. It must never drop a word.
- `cli.py` is the only entry point. `server.py` runs it as child processes for the window (`web/index.html`).

## Rules
- Python 3.13 only. Tests: `uv run pytest`.
- Never save, close or switch the user's Resolve project. Leave other render jobs alone.
- One render or transcription at a time.
- `transcribe` prints only the transcript path on stdout; agents rely on it.
- No secrets in source. Once this is a Git repo: changes through pull requests, branches `feature/...` or `fix/...`.
- UI text: no em dashes. Dark theme, cyan/violet/pink accents, Avenir Next.

## Not built yet, in the order planned
1. Timeline view with in and out. Marks already set in Resolve are the default range. `pipeline.run` already takes start and end.
2. Transcribe video and audio files.
3. Add models from the window (the CLI has `models add`).
4. Load button inside Resolve through a Workspace > Scripts entry.
5. Packaged .app.
