# Ordrett

Local transcription for DaVinci Resolve timelines and the user's own files. See README.md for use.

## Layout
- `resolve.py` everything that touches Resolve. Rendering changes the page, render settings and in/out marks; `_preserved` must restore all of them.
- `models.py` downloads original Hugging Face Whisper weights and converts them to MLX. The two defaults have a fixed revision; recommended and other added models get the newest. An unfinished download stays in `.<id>.download` and can be continued.
- `transcribe.py`, `library.py`, `pipeline.py` run the model, write files, tie it together.
- `media.py` reads the user's own files with ffmpeg and describes them like a timeline that starts at zero. Those transcripts have `source` in their data and no timeline to add subtitles to. The user's file is never changed.
- A web page cannot see a file's path, so `server._connect_files` gets it from the window, for both the file dialog and dropped files.
- `subtitles.py` builds subtitle blocks from word timings, in whole frames. It must never drop a word.
- `library.correct` saves a corrected line. It keeps the original, and `subtitles.retime` moves the word timings along.
- Listening: the window plays WAV unpacked by `server.py`, because WebKit seeks inaccurately in FLAC. `player.py` plays with ffplay for the TUI.
- The user's own video plays its own sound in the window; everything else plays the audio file. `media` in `index.html` is the one in use and the only clock. Do not run a video beside a separate sound: WebKit cannot keep them in step. Stephan does not need video for Resolve timelines.
- The part to transcribe is chosen in the timeline at the top of the window. The page counts in frames from the start, with the same timecode maths as `timecode.py`; change both together. `ordrett timeline --json --clips` gives the clips.
- `settings.py` remembers the audio format and the open tabs. The CLI uses that format when `--audio` is not given. Find a transcript's audio with `library.audio`, never by file name.
- `cli.py` (Typer) is the only entry point. `jobs.py` runs it as child processes for both interfaces: `server.py` with `web/index.html` for the window, and `tui.py` (Textual). Neither interface talks to Resolve or loads a model itself.
- `design/logo/` holds the logo. `build.py` there makes every file, including those in `ordrett/web`; do not edit them by hand.
- `design/banner/` holds the README banner and GitHub's social preview, made by its `build.py`.
- `design/demo/build.py` makes the demo film for screenshots. The film is not in Git.
- `design/bilder/` holds screenshots and GIFs of the real app. `ordrett-demo.mp4` is the silent demo. The README plays a copy uploaded to GitHub, because GitHub does not play the file itself; upload it again when the demo changes. The other recordings there are not in Git.
- `design/readme/build.py` makes the README's workflow picture, icons, divider, badges and buttons. Run it after a version change.
- The CLI and TUI follow the style of https://github.com/eivl/xkcdkit.

## Rules
- Python 3.13 only. Tests: `uv run pytest`.
- Checks: `uv run pre-commit run --all-files` (ruff, flake8, strict mypy, zizmor, actionlint). GitHub runs the same checks and the tests on every pull request. The setup follows xkcdkit and setcraft.
- GitHub Actions are pinned to a commit, with the version in a comment.
- Never save, close or switch the user's Resolve project. Leave other render jobs alone.
- Resolve's in/out marks count from the start of the timeline, whatever its start timecode, and out is included. Render settings use absolute frames.
- Never add a render job before an output folder is set: Resolve opens a dialog and stops answering. Set in/out marks only outside the Deliver page, where the out mark is lost.
- Results go to stdout, everything else to stderr. The window and TUI read the hidden `--events` JSON lines.
- One render or transcription at a time.
- `transcribe` prints only the transcript path on stdout; agents rely on it.
- No secrets in source. Changes go through pull requests, from branches `feature/...` or `fix/...`. GitHub deletes the branch after the merge.
- UI text: no em dashes. Dark theme in the logo's black, white and orange, with light orange for small text. Avenir Next.

## Not built yet. Start on one only when Stephan asks
The repository has been public since 31 December 2026. Everything in it, and every issue and pull request, can be read by anyone.

No client information in screenshots or recordings.

Later for models, agreed with Eivind (eivl) in issue 20: search in Hugging Face, ready-made MLX models, models that need an account, and adding models in the TUI.

Ideas without a decision: a start button inside Resolve, a packaged .app.
