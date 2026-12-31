<div align="center">

<img src="design/banner/hero.svg" alt="Ordrett means word for word. Local transcription for DaVinci Resolve and your own files." width="100%">

**Transcribe, listen, correct and subtitle without sending your recordings to the cloud.**

Ordrett is a local transcription tool for video editors, podcast producers and anyone who needs timecoded text from a DaVinci Resolve timeline or their own audio and video files.

<a href="#setup"><img src="design/readme/button-start.svg" alt="Get started. Install from source." width="300"></a>
<a href="#demo"><img src="design/readme/button-demo.svg" alt="Watch the 58-second demonstration." width="300"></a>

<img src="design/readme/badges/version.svg" alt="Version 0.1.0" height="28">
<img src="design/readme/badges/macos.svg" alt="macOS Apple Silicon" height="28">
<img src="design/readme/badges/local.svg" alt="Local processing" height="28">
<img src="design/readme/badges/python.svg" alt="Python 3.13" height="28">
<img src="design/readme/badges/resolve.svg" alt="DaVinci Resolve" height="28">

<a href="#setup"><img src="design/readme/nav/setup.svg" alt="Setup" height="34"></a>
<a href="#app"><img src="design/readme/nav/app.svg" alt="App" height="34"></a>
<a href="#subtitles"><img src="design/readme/nav/subtitles.svg" alt="Subtitles" height="34"></a>
<a href="#terminal"><img src="design/readme/nav/terminal.svg" alt="Terminal" height="34"></a>
<a href="#command-line"><img src="design/readme/nav/command-line.svg" alt="Command line" height="34"></a>
<a href="#faq"><img src="design/readme/nav/faq.svg" alt="FAQ" height="34"></a>

</div>

<p align="center">
<img src="design/bilder/app.png" alt="Ordrett playing a finished transcript beside a video, with the spoken word highlighted in orange" width="100%">
</p>

> [!NOTE]
> **Requires an Apple Silicon Mac, uv and ffmpeg.** DaVinci Resolve Studio is only needed for timeline transcription and placing subtitles back into Resolve. Verified on macOS 26.6.2 with Resolve Studio 21.2.0.6. Ordrett is installed from source; there is no packaged app or GitHub release yet.

## Why Ordrett?

Getting speech into text should not interrupt your editing workflow. Ordrett connects to the timeline you are already working on, transcribes the mix locally, lets you listen and correct individual words, and exports timecoded text or puts subtitles back onto a new track. Use it with a project in Resolve or drop in an audio/video file without opening Resolve at all.

<img src="design/readme/workflow.svg" alt="Load a timeline or file, select a range, transcribe on your Mac, correct while listening, and add subtitles to DaVinci Resolve" width="100%">

## Features

| | Capability | What it means for your workflow |
|---|---|---|
| <img src="design/readme/icons/timeline.svg" width="40" alt=""> | **Resolve timeline** | Read the active timeline and transcribe its actual audio mix, excluding muted tracks. |
| <img src="design/readme/icons/file.svg" width="40" alt=""> | **Audio and video files** | Choose or drag in a file. Watch supported videos while reading their transcript. |
| <img src="design/readme/icons/part.svg" width="40" alt=""> | **Range selection** | Choose a section with frame-level handles or timecodes, or use the whole recording. |
| <img src="design/readme/icons/transcribe.svg" width="40" alt=""> | **Local speech recognition** | NB-Whisper for Norwegian or Whisper Large v3 Turbo for multilingual work. |
| <img src="design/readme/icons/listen.svg" width="40" alt=""> | **Word-synced playback** | Click a word or timecode to hear it, with the active word highlighted. |
| <img src="design/readme/icons/edit.svg" width="40" alt=""> | **Transcript editing** | Correct a line while listening and retain exact timing for words that did not change. |
| <img src="design/readme/icons/subtitles.svg" width="40" alt=""> | **Subtitles** | Create a new Resolve subtitle track or use the saved SRT in other tools. |
| <img src="design/readme/icons/terminal.svg" width="40" alt=""> | **App, TUI and CLI** | Work visually, in your terminal, or automate with scripts and coding agents. |
| <img src="design/readme/icons/local.svg" width="40" alt=""> | **Local files, local models** | Keep transcriptions, audio and models under your control on your own Mac. |

<img src="design/readme/divider.svg" alt="" width="100%">

## Demo

<p align="center"><img src="design/bilder/transcribe-timeline.gif" alt="Actual Ordrett app loads a Resolve timeline, selects a model and language, transcribes and opens the result" width="100%"></p>

**[Watch or download the complete 58-second demo (MP4)](design/bilder/ordrett-demo.mp4).** The demo uses a synthetic project, *Et døgn ved fjorden*, and shows real transcription, editing, adding a model and subtitle generation. Most of the wait for the model download is cut out. The video is silent; it is linked as a file because repository videos do not play inline in a standard GitHub README.

## Setup

### Requirements

| Requirement | Details |
|---|---|
| Mac | Apple Silicon only; Intel is not supported. |
| macOS | 15 or later is the minimum for the pinned MLX packages; only 26.6.2 was tested. |
| uv | Manages Python 3.13 and the project environment. |
| ffmpeg | Audio/video decoding. The Terminal UI also uses ffplay, included in the Homebrew ffmpeg package. |
| Resolve Studio | Required only for timeline work. Studio 21.2.0.6 verified; adding subtitles requires 21.2. Free edition is untested. |
| Storage | Approximately 0.7 GB for the program, plus the downloaded models (see below) and your transcript library. |
| Memory | No measured minimum. Development testing used an Apple M4 Max with 128 GB RAM. |

### Installation

With Homebrew installed:

```bash
brew install uv ffmpeg
git clone https://github.com/stephanteig/ordrett.git
cd ordrett
uv sync
uv run ordrett
```

The installation from a clean repository was verified with the tools already installed, not from a completely new Mac.

For Resolve timeline work, open **DaVinci Resolve Studio → Preferences → System → General → External scripting using → Local**.

No separate MLX model installation is necessary: the first transcription downloads the selected model and converts it to the local format.

### Quick start

1. Open your timeline in Resolve Studio, or choose an audio/video file.
2. Run `uv run ordrett`.
3. Click **Load timeline** or **File → Choose file**.
4. Select a model and language. Select a range if you only need part.
5. Click **Transcribe**. Listen to the result and correct anything that's wrong.
6. For Resolve timelines, click **Add to DaVinci** to create subtitles; otherwise use the transcript or SRT in the library.

<details>
<summary><strong>Update or uninstall</strong></summary>

From the checked-out repository:

```bash
git pull
uv sync
```

Your models, settings and transcript library are outside the repository and are unaffected by this update.

To remove Ordrett, close the app and delete the project checkout. Models and application settings are stored separately in `~/Library/Application Support/Ordrett`; remove that directory only if you want to erase those too. Your transcripts and extracted audio are stored separately in `~/Documents/Ordrett` by default. Keep or back up those files unless you want to delete them. Uninstallation was not tested live.

</details>

## Models and languages

| Model | Best use | Download | Converted size |
|---|---|---:|---:|
| **[NB-Whisper Large](https://huggingface.co/NbAiLab/nb-whisper-large)** (default) | Norwegian, including Bokmål and Nynorsk, and English | 6.2 GB | 2.9 GB |
| **[Whisper Large v3 Turbo](https://huggingface.co/openai/whisper-large-v3-turbo)** | Multilingual recognition, or a faster option | 1.6 GB | 1.5 GB |

Both run locally with MLX. Ordrett downloads weights from Hugging Face, converts them on the Mac and removes the temporary download afterwards. Interrupted downloads resume; make room for both original and converted weights during conversion.

The desktop language picker offers Norwegian (Bokmål), Norwegian (Nynorsk), English, Swedish and Detect automatically. The CLI accepts another language code if supported by the chosen model. The default NB-Whisper model is supplied by the National Library of Norway (Apache 2.0); Turbo is supplied by OpenAI (MIT). These model licenses are separate from Ordrett's own licensing. The weights are not bundled.

### Add a model

Click **Add model** in the app. You can choose a recommended model, paste a name or link from Hugging Face, or choose a folder with a model on your Mac. Before anything is downloaded, Ordrett shows the publisher, license, download size and disk space, and says so if the model cannot be used or does not fit.

<p align="center"><img src="design/bilder/modeller.png" alt="The Add a model window with four recommended models, a field for a Hugging Face name or link, and a button to choose a folder" width="100%"></p>

<p align="center"><img src="design/bilder/add-model.gif" alt="Ordrett shows the publisher, license and size of NB-Whisper Small, downloads it and selects it. Most of the download is cut out." width="100%"></p>

| Recommended model | Best use | Download | Converted size |
|---|---|---:|---:|
| **[NB-Whisper Medium](https://huggingface.co/NbAiLab/nb-whisper-medium)** | Norwegian, smaller than Large | 3.1 GB | 1.5 GB |
| **[NB-Whisper Small](https://huggingface.co/NbAiLab/nb-whisper-small)** | Norwegian, takes the least space | 1.0 GB | 0.5 GB |
| **[NB-Whisper Large Verbatim](https://huggingface.co/NbAiLab/nb-whisper-large-verbatim)** | Norwegian, every word said, without punctuation and in long lines | 6.2 GB | 3.1 GB |
| **[KB-Whisper Large](https://huggingface.co/KBLab/kb-whisper-large)** | Swedish | 3.2 GB | 3.2 GB |

Recommended models are downloaded in their newest version. A stopped download can be continued or removed. Press **×** beside a model you have added to delete it; your transcripts are kept, and a folder you added it from is not touched. The app remembers the model you used last.

Whisper models in Hugging Face format with safetensors weights work. Models made for faster-whisper, WhisperKit, ONNX or MLX, and models that need a Hugging Face account, do not. The Terminal UI can use the models you have added; adding and removing them is done in the app or on the command line.

<details>
<summary>Single-run performance observations (not a benchmark)</summary>

On the M4 Max development machine, 34 seconds of Norwegian speech took 5.7 seconds from Transcribe to result with NB-Whisper Large, including Resolve audio extraction. The Turbo CLI took 4.3 seconds on a file. A first run after inactivity was slower (21 seconds for 8 seconds of audio). Cold starts and hardware changes will affect performance. In the same sample, NB-Whisper correctly transcribed seven of eight lines, while Turbo made additional Norwegian errors. A single sample is not a general accuracy measurement. Both can omit or invent words; always review generated text.

</details>

<img src="design/readme/divider.svg" alt="" width="100%">

## App

```bash
uv run ordrett
```

### DaVinci Resolve timelines

Click **Load timeline** to read the active timeline, its name, frame rate, audio tracks, clips and in/out marks without changing it. Choose a model and language, then transcribe.

Muted tracks are excluded because Ordrett uses Resolve's own audio mix. If you have set in and out marks, the desktop app starts with that selection. Change the marks inside Resolve then click **Reload timeline** to read the new ones. The Terminal UI always transcribes the entire timeline. So does the CLI, unless you give it a range with `--from` and `--to`.

<details>
<summary>View the model and language selection</summary>
<img src="design/bilder/velg.png" alt="Ordrett with two Resolve audio tracks, NB-Whisper and Whisper Turbo models, and language selection" width="100%">
</details>

### Your own files

Click **File → Choose file**, or drop an audio or video file into the window. Any input ffmpeg can decode may be transcribed. Supported playback videos such as MOV or MP4 are shown beside or above the text, depending on the window size. Videos macOS cannot play and videos with multiple audio tracks play extracted audio only.

<p align="center"><img src="design/bilder/transcribe-file.gif" alt="Ordrett selects a video file, transcribes it and plays the result with the video visible" width="100%"></p>

All decodable audio tracks in a file are mixed together. Extra tracks not readable by ffmpeg, such as certain iPhone spatial audio tracks, are omitted. The input is only read. File timecodes count from its beginning, and the transcript's SRT can be imported into Resolve manually.

<details>
<summary>View file selection and waveform</summary>
<img src="design/bilder/fil.png" alt="Ordrett ready to transcribe a chosen file, with its waveform at the top" width="100%">
</details>

### Transcribe only a section

The range selector shows timeline audio clips or the waveform of a file. Drag across a region, move the orange handles, or enter exact timecodes. Selected handles can be adjusted with the keyboard. Dragging snaps to clip edges; hold **Cmd** to disable snapping. **Use all** resets the range, and **In and out** restores Resolve's marks.

<p align="center"><img src="design/bilder/del.png" alt="A selected range inside the audio waveform, bounded by two orange handles" width="100%"></p>

### Listen and correct

Press **Play** or click a word or timecode to play from that point. The active line and word are highlighted. You can play at 0.75×, 1×, 1.25×, 1.5× or 2× speed.

Hover a line and click **Edit**. Use **Play line** to listen to the line while correcting it, Enter to save and Escape to cancel. An empty edit removes that line. All transcript files update together; unchanged words keep their precise timing and the original model output is preserved in `transcript.original.json`.

<p align="center"><img src="design/bilder/listen-and-correct.gif" alt="Playback from a selected word, correction of a transcript line, and playback of the corrected text" width="100%"></p>

<details>
<summary>View the line editor and keyboard shortcuts</summary>
<img src="design/bilder/rediger.png" alt="A transcript line open for editing, with Save, Cancel and Play line controls" width="100%">

| Shortcut | Action |
|---|---|
| Space | Play/pause |
| Left / Right | Seek five seconds |
| Enter / Escape | Save / cancel edit |
| Left / Right on a range handle | Move one frame |
| Shift + Left / Right on a handle | Move one second |
| Home / End on a handle | Go to start / end |
| Cmd while dragging | Disable snap to clip edges |

</details>

Transcripts open as tabs. Press **+** to choose from the five most recent or search the library, and **×** to close a tab. Closing never deletes a transcript, and open tabs are remembered. Timeline transcripts play audio only.

## Subtitles

Choose **Add to DaVinci** in the app or use the `subtitles` command. Ordrett creates a new track named **Ordrett** in the original timeline. Its project must be open. Existing subtitle tracks are not changed; remove the new track to undo the operation. If you correct a transcript afterwards, add subtitles again and delete the old track as needed.

<p align="center"><img src="design/bilder/add-subtitles.gif" alt="Ordrett's subtitle formatting dialog followed by the added subtitle track in DaVinci Resolve" width="100%"></p>

<p align="center"><img src="design/bilder/davinci.png" alt="DaVinci Resolve showing the newly generated subtitle track and a subtitle on the preview image" width="100%"></p>

This integration requires Resolve 21.2; the verified Studio build is 21.2.0.6. If a project already has another subtitle track, Resolve may leave the newly created track disabled; turn it on if you cannot see the subtitles.

| Setting | CLI | Values | Default |
|---|---|---|---|
| Maximum words per subtitle | `--words` | 0–20; 0 no limit, 1 word by word | 0 |
| Maximum characters per line | `--chars` | 5–80 | 42 |
| Lines | `--lines` | 1 or 2 | 2 |
| Gap between subtitles | `--gap` | 0–10 frames | 0 |

Each block is timed using its own first and last word. With a word limit, sentence endings start a new block; pauses exceeding 0.8 seconds always start a new block. Pauses of 0.3 seconds or less are closed to reduce flicker. The app remembers the selected formatting.

<details>
<summary>View subtitle formatting controls and live preview</summary>
<img src="design/bilder/undertekstvalg.png" alt="Subtitle word, character, line and gap settings with preview" width="100%">
</details>

A transcript made from a standalone file has no associated Resolve timeline. Import its `subtitles.srt` into Resolve or another editor as needed. The saved SRT always uses the default formatting; the settings above apply to subtitles added directly to Resolve.

<img src="design/readme/divider.svg" alt="" width="100%">

## Terminal

The Terminal UI uses the same models, settings and saved transcripts as the desktop app.

```bash
uv run ordrett tui
```

<p align="center"><img src="design/bilder/tui.png" alt="Ordrett terminal UI showing a saved transcript on the left and timecoded text with the active word in orange on the right" width="100%"></p>

Listen to individual lines, correct text, filter saved transcriptions and add subtitles without leaving your terminal. Video playback is not available in the TUI. If a job fails unexpectedly, inspect `~/Library/Application Support/Ordrett/tui.log`.

<details>
<summary>Terminal UI keyboard shortcuts</summary>

| Key | Action |
|---|---|
| `t` / `o` | Transcribe timeline / file (drop the file into the terminal to fill the path) |
| Space / Enter on a line | Play/pause / play from that line |
| Left / Right | Seek five seconds |
| `e` / Ctrl+L while editing | Edit / play the line |
| `s` | Add subtitles |
| `/` / `j` / `k` | Filter / down / up |
| `c` / `p` / `f` | Copy text / copy path / reveal in Finder |
| `x` / Escape | Cancel job / back |
| `?` / `q` | Show all shortcuts / quit |

Quitting during a job cancels it and restores Resolve before exiting.

</details>

## Command line

Automate transcription in scripts and coding agents. Run commands with `uv run` from the project checkout:

```bash
uv run ordrett timeline
uv run ordrett models
uv run ordrett models download whisper-large-v3-turbo
uv run ordrett models add NbAiLab/nb-whisper-medium

# Transcribe an open Resolve timeline
uv run ordrett transcribe --model nb-whisper-large --language no

# Transcribe just a selected timecode range
uv run ordrett transcribe --from 01:00:10:00 --to 01:00:25:00

# Transcribe a video file
uv run ordrett transcribe "interview.mp4" --model whisper-large-v3-turbo --language auto
uv run ordrett transcribe "interview.mp4" --audio mp3

# Generate a new subtitle track
uv run ordrett subtitles "<path to transcript.md>" --words 3 --lines 1

uv run ordrett list
```

<details>
<summary>Complete command reference</summary>

| Command after `uv run` | Options |
|---|---|
| `ordrett` / `ordrett app` | `--no-window`, `--port` |
| `ordrett tui` | Open terminal interface |
| `ordrett timeline` | `--json`, `--clips` |
| `ordrett transcribe [file]` | `--model`, `--language`, `--from`, `--to`, `--audio` |
| `ordrett subtitles <transcript>` | `--words`, `--chars`, `--lines`, `--gap` |
| `ordrett list` | `--json` |
| `ordrett models` | `--json` |
| `ordrett models download [model]` | Download a built-in model, or continue a stopped download |
| `ordrett models add <repo, link or folder>` | Add another compatible Whisper model |
| `ordrett models remove <model>` | Delete a model you have added |

`uv run ordrett --help` lists all commands. Each subcommand has its own `--help`.

</details>

### Designed for automation

`transcribe` prints only the finished `transcript.md` file path on stdout. Messages and errors are written to stderr, with exit code 1 on errors. Commands `timeline`, `models` and `list` have a `--json` option.

```bash
transcript="$(uv run ordrett transcribe --language no)"
printf '%s\n' "$transcript"
```

This allows an agent or script to locate and read a timecoded transcript directly without receiving the recording. The `--from` and `--to` options accept timeline timecodes or timecodes relative to the start of a file.

## Output and storage

Ordrett writes each transcript to a separate library folder:

```text
~/Documents/Ordrett/
├── <project>/<timeline>/<date time model>/
│   ├── transcript.md
│   ├── transcript.txt
│   ├── transcript.json
│   ├── transcript.original.json
│   ├── subtitles.srt
│   └── audio.flac (or audio.mp3)
└── Files/<file name>/<date time model>/
```

| File | Purpose |
|---|---|
| `transcript.md` | Timecoded text with a short header; well suited to an AI agent or editor. |
| `transcript.txt` | Plain transcript. |
| `transcript.json` | Segments and word-level timings. |
| `transcript.original.json` | Original model output, saved after the first correction. |
| `subtitles.srt` | Subtitle timings relative to the transcribed range's start. |
| `audio.flac` / `audio.mp3` | The transcribed 16 kHz mono audio. |

**Save audio as** offers FLAC or MP3. MP3 took about 70% less storage in a test; the model always receives full-quality extracted audio, so changing the saved format does not change what it processes. The TUI and CLI use the saved app setting unless `--audio flac` or `--audio mp3` is explicitly passed. Previously stored audio is not changed.

| Location | Contents |
|---|---|
| `~/Library/Application Support/Ordrett/models` | Converted model files |
| `~/Library/Application Support/Ordrett/settings.json` | App preferences |
| `~/Library/Application Support/Ordrett/subtitles.json` | Subtitle preferences |
| `~/Library/Application Support/Ordrett/tui.log` | TUI diagnostics |

Set `ORDRETT_LIBRARY` or `ORDRETT_MODELS` to override the corresponding folder.

### Local processing and privacy

Audio, video and text stay on your Mac. Ordrett does not have an account system, cloud storage or telemetry. Network access is used to install dependencies and download models. MLX processes the audio locally.

The GUI serves a locally hosted page on `127.0.0.1`, protected by a new session key on every launch. Source media is read-only. Saved transcripts and extracted audio are **not encrypted by Ordrett**; use normal disk protection and take care when sharing the library.

### How Ordrett works with Resolve

Ordrett reads timeline metadata, creates its own audio-render job in Resolve's Deliver queue, then removes that job and restores the previous page, render configuration and in/out marks. Other render jobs are left alone. It uses the rendered mix at 16 kHz mono for inference, writes outputs to the library and opens the result. Subtitles are created on a separate track; they never modify existing subtitle tracks.

<img src="design/readme/divider.svg" alt="" width="100%">

## FAQ

**Do I need DaVinci Resolve?** Only for timeline transcription and adding subtitles back to a timeline. Own files work without Resolve.

**Does it work with Resolve Free?** Only Resolve Studio 21.2.0.6 has been verified.

**Which model should I choose?** NB-Whisper Large is the default for Norwegian. Turbo is a multilingual and potentially faster alternative.

**Can I work offline?** Yes, once dependencies and the selected model are downloaded. No recordings are sent to a model service.

**Does Ordrett distinguish different speakers or translate speech?** No. Current transcription supports neither speaker diarization nor translation.

**Can I correct subtitles after adding them to Resolve?** Correct the transcript in Ordrett, add it again, and remove the old subtitle track. Existing tracks are not updated automatically.

**Can I use a transcript elsewhere?** Yes. The library includes Markdown, TXT, JSON, SRT and extracted audio.

**Can I install a packaged app or use PyPI/Homebrew to install Ordrett itself?** Not yet. Run from the repository using uv.

## Troubleshooting

| Issue | Solution |
|---|---|
| Could not reach DaVinci Resolve | Start Resolve Studio; set external scripting to Local in Preferences. |
| No timeline is open | Open a timeline before loading it in Ordrett. |
| Resolve is already rendering | Wait for the existing render to finish. |
| ffmpeg was not found | Install ffmpeg with `brew install ffmpeg`. |
| Open the project … in DaVinci Resolve first | Open the project that the transcript came from. |
| Subtitle track not visible | Enable the track named Ordrett in Resolve. |
| This line has been changed somewhere else | Reopen the transcript; another window changed it. |
| Render Path Inaccessible in your own exports | Choose a valid render destination on the Deliver page. |

### Known limitations and issues

- One transcription can run at a time.
- Apple Silicon only, with no packaged installer yet.
- No speaker separation or translation. Machine-generated transcription must be reviewed.
- Timeline playback is audio-only.
- **Resolve projects without a render destination:** Resolve cannot restore an empty destination, so choose one on the Deliver page before your next own export.
- An in-Resolve launch button and packaged desktop app are only ideas at this point.

## Development

Ordrett uses Python 3.13, MLX 0.33.0, mlx-whisper 0.4.3, Hugging Face Hub, pywebview 6.2.1, Typer 0.32.0, Textual 8.2.8 and ffmpeg.

```bash
uv sync
uv run pre-commit install
uv run pytest
```

Pre-commit checks ruff, flake8, mypy, zizmor and actionlint. GitHub Actions runs checks and tests on pull requests. To omit the formatting-only commit from blame:

```bash
git config blame.ignoreRevsFile .git-blame-ignore-revs
```

### Verification

As recorded on 31 December 2026, all **169 automated tests** passed on the last run, with **82% coverage** against a 70% threshold. All listed code checks passed.

On the Apple M4 Max (128 GB, macOS 26.6.2, Studio 21.2.0.6), the following was verified:

- Clean source checkout installation with existing dependencies.
- Actual Resolve timeline transcription (34 seconds of speech, two audio tracks, 25 fps) and restoration of page, queue and in/out marks.
- Transcription twice in a row in a new Resolve project without a render destination.
- Eight of eight generated subtitles at the measured expected frames.
- Standalone file transcription (whole file and selected range), automatic language detection, Turbo and MP3 output.
- Download, conversion and transcription with all four recommended models, and adding, continuing and removing a model in the app.
- Missing-file and unsupported subtitle-operation errors, exit code 1.
- Desktop and terminal playback with word highlighting.

Other machines, other macOS versions, different Resolve builds/free edition, long timelines, fresh downloads of the two built-in models and uninstall have not been verified. This README does not claim support beyond the measured environments.

### Project status

Version **0.1.0**. There is no release or distributable installer yet. Ordrett is available under the [MIT License](LICENSE). Model licenses are separate.

<img src="design/readme/divider.svg" alt="" width="100%">

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="design/logo/svg/ordrett-horizontal-reversed.svg">
  <img src="design/logo/svg/ordrett-horizontal-colour.svg" alt="Ordrett" width="240">
</picture>

**Word for word. On your own Mac.**

[Repository](https://github.com/stephanteig/ordrett) · [Getting started](#setup)

</div>
