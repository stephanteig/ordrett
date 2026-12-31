"""Runs a Whisper model on an audio file with MLX (Apple GPU)."""

import sys
from pathlib import Path


def _progress_bar(progress):
    """mlx-whisper reports progress only through tqdm, so give it something shaped like tqdm."""

    class Bar:
        def __init__(self, total=0, **_):
            self.total, self.n = total or 1, 0

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def update(self, n):
            self.n += n
            progress(min(self.n / self.total, 1.0))

    return type("tqdm", (), {"tqdm": Bar})


SILENCE = 10 ** (-60 / 20)  # -60 dBFS, well below quiet speech
RATE = 16000


def is_silent(samples, start: float, end: float) -> bool:
    """True when no 100 ms window of the span rises above SILENCE."""
    step = RATE // 10
    span = samples[int(start * RATE) : max(int(end * RATE), int(start * RATE) + step)]
    return not any((span[i : i + step] ** 2).mean() ** 0.5 > SILENCE for i in range(0, len(span), step))


GAP = 4.0  # seconds without text that are checked for missed speech
SOUND = 10 ** (-45 / 20)  # -45 dBFS, the level that counts as sound in such a gap


def missed(samples, segments: list[dict]) -> list[tuple[float, float]]:
    """Stretches without text that still hold at least two seconds of sound."""
    length, position, out = len(samples) / RATE, 0.0, []
    for start, end in [*((s["start"], s["end"]) for s in segments), (length, length)]:
        if start - position >= GAP:
            span = samples[int(position * RATE) : int(start * RATE)]
            step = RATE // 10
            loud = sum((span[i : i + step] ** 2).mean() ** 0.5 > SOUND for i in range(0, len(span), step))
            if loud >= 20:
                out.append((position, start))
        position = max(position, end)
    return out


def run(audio: Path, model: Path, language: str | None, progress=lambda f: None) -> dict:
    import mlx_whisper
    import numpy as np
    from mlx_whisper.audio import load_audio

    samples = np.array(load_audio(str(audio)), dtype=np.float32)
    # The package replaces this submodule's name with the function, hence sys.modules.
    module = sys.modules["mlx_whisper.transcribe"]

    def decode(part, offset, language, report):
        module.tqdm = _progress_bar(report)
        result = mlx_whisper.transcribe(
            part,
            path_or_hf_repo=str(model),
            language=language,
            word_timestamps=True,
            condition_on_previous_text=False,  # avoids repetition loops on long recordings
            hallucination_silence_threshold=2.0,
            verbose=False,
        )
        segments = [
            {
                "start": float(s["start"]) + offset,
                "end": float(s["end"]) + offset,
                "text": s["text"].strip(),
                "words": [
                    {
                        "start": float(w["start"]) + offset,
                        "end": float(w["end"]) + offset,
                        "word": w["word"].strip(),
                    }
                    for w in s.get("words", [])
                ],
            }
            for s in result["segments"]
            # Whisper invents text for silence, such as subtitle credits.
            if s["text"].strip() and not is_silent(part, s["start"], s["end"])
        ]
        return result["language"], segments

    language, segments = decode(samples, 0.0, language, progress)
    # A model can stop early in a 30 second window and skip the rest of it. NB-Whisper Large
    # does. Decoding the gap on its own moves the window, which recovers the speech.
    for start, end in missed(samples, segments):
        segments += decode(samples[int(start * RATE) : int(end * RATE)], start, language, lambda _: None)[1]
    segments.sort(key=lambda s: s["start"])
    return {"language": language, "segments": segments}
