# /// script
# requires-python = ">=3.13"
# dependencies = ["skia-pathops", "fonttools", "resvg-py", "pillow", "svglib", "reportlab", "uharfbuzz"]
# ///
"""Builds the README banner and GitHub's social preview. Run on a Mac: uv run design/banner/build.py.

Every word stands under its own sound. The text is drawn as outlines, because GitHub shows no fonts in SVG.
"""

import sys
from pathlib import Path

import uharfbuzz as hb

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT.parent / "logo"))
from build import INK, ORANGE, PAPER, SYMBOL, commands, layout, png  # noqa: E402, F401

FONT, DEMI, MEDIUM = "/System/Library/Fonts/Avenir Next.ttc", "Avenir Next Demi Bold", "Avenir Next Medium"
SOFT = "#b9b5b2"
WIDTH, MARGIN = 1280, 80
# The sentence read aloud by the Mac's own voice, measured by media.wave, and where Ordrett heard each word.
# fmt: off
PEAKS = [
    46, 65, 65, 68, 65, 63, 54, 36, 13, 6, 23, 45, 45, 47, 45, 29, 6, 7, 36, 51, 53, 48, 47, 46, 46, 45, 49, 49, 47,
    19, 6, 1, 3, 28, 50, 58, 60, 59, 56, 50, 53, 35, 16, 7, 3, 0, 2, 25, 46, 52, 52, 43, 28, 33, 53, 60, 65, 68, 69,
    67, 49, 43, 42, 36, 22, 10,
]
# fmt: on
WORDS = [("Ordrett", 0), ("means", 17), ("word", 33), ("for", 46), ("word.", 53)]
STEP = (WIDTH - 2 * MARGIN) / len(PEAKS)
BAR = 10  # with the round ends and tight gaps of the logo
PLAY, REST = 3.2, 2.8  # seconds for the sentence, then for the finished picture


def typeface(name: str) -> hb.Font:
    blob = hb.Blob.from_file_path(FONT)
    for index in range(blob_faces(blob)):
        face = hb.Face(blob, index)
        if face.get_name(hb.OTNameIdPredefined.FULL_NAME) == name:
            return hb.Font(face)
    raise SystemExit(f"{name} was not found in {FONT}")


def blob_faces(blob: hb.Blob) -> int:
    return int.from_bytes(blob.data[8:12], "big")  # the count in a font collection's header


def text(words: str, x: float, y: float, size: float, name: str) -> tuple[str, float]:
    """The outline of a line of text, and its width."""
    font = typeface(name)
    line = hb.Buffer()
    line.add_str(words)
    line.guess_segment_properties()
    hb.shape(font, line)
    k, start, out = size / font.face.upem, x, []
    for glyph, place in zip(line.glyph_infos, line.glyph_positions, strict=True):
        shape = outline(font, glyph.codepoint)
        out.append(f'<path transform="translate({x:.2f} {y:g}) scale({k:.5f} {-k:.5f})" d="{shape}"/>')
        x += place.x_advance * k
    return "".join(out), x - start


def outline(font: hb.Font, glyph: int) -> str:
    out: list[str] = []
    draw = hb.DrawFuncs()
    draw.set_move_to_func(lambda x, y, _: out.append(f"M{x:g} {y:g}"))
    draw.set_line_to_func(lambda x, y, _: out.append(f"L{x:g} {y:g}"))
    draw.set_quadratic_to_func(lambda a, b, x, y, _: out.append(f"Q{a:g} {b:g} {x:g} {y:g}"))
    draw.set_cubic_to_func(lambda a, b, c, d, x, y, _: out.append(f"C{a:g} {b:g} {c:g} {d:g} {x:g} {y:g}"))
    draw.set_close_path_func(lambda _: out.append("Z"))
    font.draw_glyph(glyph, draw, None)
    return "".join(out)


def sentence(middle: float, height: float, baseline: float, size: float, now: int | None = None) -> str:
    """The sound with its words. `now` is the word being heard, in orange as in the app."""
    out = []
    ends = [start for _, start in WORDS[1:]] + [len(PEAKS)]
    for i, ((word, start), end) in enumerate(zip(WORDS, ends, strict=True)):
        bars = ""
        for n in range(start, end):
            tall = max(BAR, PEAKS[n] / max(PEAKS) * height)
            x = MARGIN + n * STEP + (STEP - BAR) / 2
            bars += f'<rect x="{x:.1f}" y="{middle - tall / 2:.1f}" width="{BAR}" height="{tall:.1f}" rx="{BAR / 2:g}"/>'
        shape, wide = text(word, MARGIN + start * STEP, baseline, size, DEMI)
        room = (end - start) * STEP
        if wide > room:
            raise SystemExit(f"{word} is {wide:.0f} wide, its sound is {room:.0f}")
        fill = ORANGE if i == now else PAPER
        out.append(f'<g fill="{fill}"><g class="s s{i}">{bars}</g><g class="w w{i}">{shape}</g></g>')
    return "".join(out)


def logo(x: float, y: float, height: float) -> str:
    """The horizontal logo with its mark at x, so the clear space stays outside the margin."""
    source = layout("horizontal", (PAPER, ORANGE, PAPER))
    k = height / 217
    return source.replace("<svg ", f'<svg x="{x - 22 * k:.1f}" y="{y - 22 * k:.1f}" ', 1).replace(
        'width="1083" height="217"', f'width="{1083 * k:.1f}" height="{height:g}"', 1
    )


def motion() -> str:
    """Each word lights up when it is heard. It plays twice, and not at all for people who prefer less motion."""
    total = PLAY + REST
    ends = [start for _, start in WORDS[1:]] + [len(PEAKS)]
    rules = ""
    for i, ((_, start), end) in enumerate(zip(WORDS, ends, strict=True)):
        a, b = (n / len(PEAKS) * PLAY / total * 100 + 3 for n in (start, end))
        lit = f"{a:.1f}%,{b:.1f}%{{fill:{ORANGE};opacity:1}}{b + 1:.1f}%,100%{{fill:{PAPER};opacity:1}}"
        rules += f"@keyframes s{i}{{0%,{a - 0.1:.1f}%{{fill:{PAPER};opacity:.28}}{lit}}}"
        rules += f"@keyframes w{i}{{0%,{a - 0.1:.1f}%{{fill:{ORANGE};opacity:0}}{lit}}}"
        rules += f".s{i}{{animation-name:s{i}}}.w{i}{{animation-name:w{i}}}"
    timing = f".s,.w{{animation-duration:{total:g}s;animation-iteration-count:2}}"
    return f"<style>@media (prefers-reduced-motion:no-preference){{{timing}{rules}}}</style>"


def page(height: int, body: str, radius: int = 0) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}">'
        f'<title>Ordrett means word for word.</title><rect width="{WIDTH}" height="{height}" rx="{radius}" fill="{INK}"/>'
        f"{body}</svg>\n"
    )


if __name__ == "__main__":
    hero = motion() + logo(MARGIN, 64, 62) + sentence(middle=230, height=130, baseline=374, size=70)
    (ROOT / "hero.svg").write_text(page(438, hero, radius=24), encoding="utf-8")
    line, _ = text("Local transcription for DaVinci Resolve and your own files", MARGIN, 556, 34, MEDIUM)
    social = logo(MARGIN, 80, 84) + sentence(middle=290, height=170, baseline=460, size=72, now=2)
    preview = png(page(640, social + f'<g fill="{SOFT}">{line}</g>'), WIDTH)
    preview.convert("RGB").save(ROOT / "social-preview.png", optimize=True)
