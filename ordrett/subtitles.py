"""Turns transcript segments into subtitle blocks, timed from the individual words."""
import json
import math
from dataclasses import asdict, dataclass

from .config import SUPPORT, OrdrettError

SETTINGS = SUPPORT / "subtitles.json"
PAUSE = 0.8  # seconds of silence between words that always starts a new block
BRIDGE = 0.3  # shorter pauses are closed, so blocks do not flicker


@dataclass(frozen=True)
class Options:
    words: int = 0  # maximum words per block, 0 for no limit
    chars: int = 42  # maximum characters per line
    lines: int = 2
    gap: int = 0  # empty frames between blocks

    def __post_init__(self):
        for name, low, high in (("words", 0, 20), ("chars", 5, 80), ("lines", 1, 2), ("gap", 0, 10)):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise OrdrettError(f"Subtitle setting {name} must be a whole number from {low} to {high}.")


def saved() -> Options:
    try:
        return Options(**json.loads(SETTINGS.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, OrdrettError):
        return Options()


def save(options: Options):
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(asdict(options)), encoding="utf-8")


def words(segment: dict) -> list[dict]:
    """The segment's words, split at spaces in its text.

    Whisper times "65" and "-åring" separately; the text says they are one word.
    """
    text, timed = segment["text"], segment.get("words") or []
    out, at = [], 0
    for w in timed:
        found = text.find(w["word"], at) if w["word"] else -1
        if found < 0 or text[at:found].strip():
            break  # the timings do not match the text
        spaced = found > at or not out
        at = found + len(w["word"])
        if spaced and any(c.isalnum() for c in w["word"]) or not out:
            out.append({"start": w["start"], "end": w["end"], "word": w["word"]})
        else:  # punctuation stays with the word before it
            out[-1]["word"] += (" " if spaced else "") + w["word"]
            if any(c.isalnum() for c in w["word"]):
                out[-1]["end"] = w["end"]
    else:
        if not text[at:].strip() and out:
            if len(out) > 1 and not any(c.isalnum() for c in out[0]["word"]):  # a leading dash
                out[1] = {**out[1], "start": out[0]["start"], "word": f"{out[0]['word']} {out[1]['word']}"}
                out.pop(0)
            return out
    parts = text.split()  # no usable timings: spread the words over the segment
    total, position, out = sum(map(len, parts)) or 1, 0, []
    span = segment["end"] - segment["start"]
    for part in parts:
        start = segment["start"] + span * position / total
        position += len(part)
        out.append({"start": start, "end": segment["start"] + span * position / total, "word": part})
    return out


def _text(group: list[dict]) -> str:
    return " ".join(w["word"] for w in group)


def _lines(group: list[dict], options: Options) -> str | None:
    """The block's text, with the most even line break, or None when it does not fit."""
    whole = _text(group)
    if len(whole) <= options.chars or len(group) == 1:
        return whole
    if options.lines == 2:
        parts = [(_text(group[:i]), _text(group[i:])) for i in range(1, len(group))]
        first, second = min(parts, key=lambda p: max(map(len, p)))
        if max(len(first), len(second)) <= options.chars:
            return f"{first}\n{second}"
    return None


def _cut(group: list[dict], options: Options) -> int:
    """How many words the next block takes."""
    limit = options.words or len(group)
    fit = max((i for i in range(1, min(limit, len(group)) + 1) if _lines(group[:i], options) is not None), default=1)
    sentence = [i for i in range(1, fit + 1) if group[i - 1]["word"][-1] in ".?!" and not group[i - 1]["word"].endswith("..")]
    if fit == len(group) and not options.words:
        return fit
    if options.words:
        return sentence[0] if sentence else fit
    # Without a word limit, aim for equal parts so no block is left with a single trailing word.
    size = options.chars * options.lines
    length = len(_text(group))
    target = length / math.ceil(length / size)

    def score(i):
        return abs(len(_text(group[:i])) - target) - (20 if group[i - 1]["word"][-1] in ",.?!:;" else 0)

    return min(range(1, fit + 1), key=score)


def build(segments: list[dict], options: Options, fps: float) -> list[dict]:
    """Blocks with start and end in whole frames. Every word is kept, and blocks never overlap."""
    groups = []
    for segment in segments:
        rest = words(segment)
        while rest:
            pause = next((i for i in range(1, len(rest)) if rest[i]["start"] - rest[i - 1]["end"] > PAUSE), len(rest))
            cut = _cut(rest[:pause], options)
            groups.append(rest[:cut])
            rest = rest[cut:]
    blocks, free = [], 0
    for group in groups:
        start = max(round(group[0]["start"] * fps), free)
        end = max(round(group[-1]["end"] * fps), start + 1)
        blocks.append({"start": start, "end": end, "text": _lines(group, options) or _text(group)})
        free = start + 1  # very short words may share a frame; the later one moves
    for block, following in zip(blocks, blocks[1:]):
        if following["start"] - block["end"] <= max(BRIDGE * fps, options.gap):
            block["end"] = max(following["start"] - options.gap, block["start"] + 1)
    return blocks


def srt(blocks: list[dict], fps: float) -> str:
    def stamp(frame):
        ms = math.ceil(frame * 1000 / fps - 1e-6)  # rounding down would land on the frame before
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"

    return "\n".join(f"{i}\n{stamp(b['start'])} --> {stamp(b['end'])}\n{b['text']}\n" for i, b in enumerate(blocks, 1))
