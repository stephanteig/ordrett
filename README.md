<picture>
  <source media="(prefers-color-scheme: dark)" srcset="design/logo/svg/ordrett-horizontal-reversed.svg">
  <img src="design/logo/svg/ordrett-horizontal-colour.svg" alt="Ordrett" width="320">
</picture>

Transcribes the timeline that is open in DaVinci Resolve, or your own video and audio files, on your own Mac. Audio and text never leave the machine; only the model downloads use the internet.

## Setup

Needs an Apple Silicon Mac, `uv` and `ffmpeg`. Timelines also need DaVinci Resolve Studio. In Resolve, set Preferences > System > General > External scripting using to **Local**.

```bash
uv sync
```

## App

```bash
uv run ordrett
```

Click **Load timeline**, choose a model and a language, then **Transcribe**. Tracks that are muted in Resolve are left out, because the audio is Resolve's own mix.

If you have set in and out in Resolve, the app starts with that part. Change them in Resolve and press **Reload timeline** to use the new ones. The TUI and the command line always start with the whole timeline.

To transcribe only a part, drag over it in the timeline at the top. You see the audio tracks with their clips, or the shape of the sound for a file. Move the orange handles, or write the timecodes. With a handle selected, the arrow keys move it one frame, or one second with Shift. A drag sticks to the edges of clips; hold Cmd to avoid that. **Use all** goes back to all of it, and **In and out** to the marks from Resolve.

Transcripts open in tabs. Press **+** to open one of the five latest, or to search all of them, and **×** to close a tab. Closing never deletes anything, and the app remembers your tabs.

For your own file, click **File** and **Choose file**, or drop it anywhere in the window. Anything ffmpeg can read works. When the file is a video, you see it beside or above the text while you listen. The window plays what macOS can play, such as mov and mp4. For other videos, and videos with several audio tracks, you hear the sound only. The file is only read, and all its audio tracks are mixed together, except formats ffmpeg cannot read, such as the extra spatial audio in iPhone videos. Timecodes count from the start of the file. There is no timeline to add subtitles to, but you can import the transcript's `subtitles.srt` in Resolve.

### Listen and correct

Press **Play**, or click a word or a timecode to play from there. The line and the word being said are highlighted. Space plays and pauses, the arrow keys skip five seconds, and you can change the speed.

Point at a line and click **Edit** to fix it. Enter saves, Escape cancels, and an empty text removes the line. All the files are updated, and words you did not change keep their exact timing. The model's own text is kept in `transcript.original.json`. Subtitles already added to Resolve do not change; add them again.

## In the terminal

```bash
uv run ordrett tui
```

Saved transcripts are on the left and the chosen one on the right. `space` plays and highlights each word, `enter` on a line plays from it, `left` and `right` skip five seconds, and `e` edits the line. `t` transcribes the open timeline, `o` transcribes a file (drag it into the terminal to fill in the path), `s` adds the transcript as subtitles, `/` filters, `c` copies the text, `p` copies the file path, `f` shows it in Finder, `x` cancels, `?` shows every key and `q` quits. Quitting during a job cancels it and puts Resolve back first. If a job fails unexpectedly, details are in `~/Library/Application Support/Ordrett/tui.log`.

## Command line

```bash
uv run ordrett timeline
uv run ordrett models
uv run ordrett models download whisper-large-v3-turbo
uv run ordrett models add NbAiLab/nb-whisper-medium
uv run ordrett transcribe --model nb-whisper-large --language no
uv run ordrett transcribe "interview.mp4"
uv run ordrett subtitles "<path to transcript.md>"
uv run ordrett list
```

`uv run ordrett --help` lists everything, and every command has its own `--help`. Errors go to stderr with exit code 1.

`transcribe` prints the path of the finished `transcript.md` and nothing else on stdout, so an agent can run it and read the result. `timeline`, `models` and `list` take `--json`. `--from` and `--to` take timecodes from the timeline, or from the start of the file.

## Where things are saved

```
~/Documents/Ordrett/<project>/<timeline>/<date time model>/     your own files: Files/<file name>/...
  transcript.md     timecoded text with a short header; give this one to an AI agent
  transcript.txt    text only
  transcript.json   segments and word timings
  transcript.original.json   the model's own text, once you have corrected something
  subtitles.srt     times count from the start of the transcribed range
  audio.flac        the audio that was transcribed (16 kHz mono), or audio.mp3 if you choose that
```

**Save audio as** in the app chooses between FLAC and MP3, which is about 70% smaller. The model always hears the full quality, so the text is the same. The TUI and the command line use the app's choice, unless you give `--audio flac` or `--audio mp3`. Audio saved earlier is not changed.

Models are in `~/Library/Application Support/Ordrett/models`. Set `ORDRETT_LIBRARY` or `ORDRETT_MODELS` to use other folders.

## Subtitles in Resolve

**Add to DaVinci** (or `ordrett subtitles`) puts a transcript on a new subtitle track called Ordrett, in the timeline it came from. The project must be open. Existing subtitle tracks are not changed. To undo it, delete the track. Needs Resolve 21.2.

You choose the maximum words per subtitle (1 gives word for word), characters per line, one or two lines, and the gap. The app remembers your choice. On the command line these are `--words`, `--chars`, `--lines` and `--gap`. Every block is timed from its own first and last word, and a new block starts at a sentence end when there is a word limit, and at pauses over 0.8 seconds.

## What happens in Resolve

Audio goes through the Deliver queue, so Resolve switches to the Deliver page for a moment. Afterwards Ordrett puts back the page, the render settings and the timeline's in/out marks. Other jobs in the queue are left alone.

## Development

```bash
uv sync
uv run pre-commit install
uv run pytest
```

pre-commit then checks each commit with ruff, flake8, mypy, zizmor and actionlint. GitHub runs the same checks and the tests on every pull request. To hide the formatting commit from `git blame`, run `git config blame.ignoreRevsFile .git-blame-ignore-revs`.
