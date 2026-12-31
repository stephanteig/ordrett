# /// script
# requires-python = ">=3.13"
# dependencies = ["skia-pathops", "fonttools", "resvg-py", "pillow", "svglib", "reportlab", "uharfbuzz"]
# ///
"""Builds the README's workflow picture, icons, dividers, badges and buttons.

Run on a Mac: uv run design/readme/build.py. Everything has its own dark ground or a colour that works on
both light and dark pages. The bars and the ring come from the logo, and only one thing in each is orange.
"""

import importlib.util
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent
_spec = importlib.util.spec_from_file_location("banner", ROOT.parent / "banner/build.py")
assert _spec and _spec.loader
banner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(banner)
INK, ORANGE, PAPER, SOFT = banner.INK, banner.ORANGE, banner.PAPER, banner.SOFT
DEMI, MEDIUM, text = banner.DEMI, banner.MEDIUM, banner.text

# Drawn on a 64 grid: the paper lines, then the orange ones.
ICONS = {
    "timeline": ("M14 21H27M36 21H50M14 43H20M29 43H50", "M14 32H41"),
    "file": ("M19 11H37L47 21V53H19Z", "M27 34V41M33 29V46M39 33V42"),
    "part": ("M12 28V36M52 28V36M20 12V52M44 12V52", "M28 25V39M36 21V43"),
    "listen": ("M35 20H51M35 44H46M14 21V43L28 32Z", "M35 32H51"),
    "edit": ("M15 45L18 35L38 15L45 22L25 42Z", "M34 50H51"),
    "subtitles": ("M14 14H50A4 4 0 0 1 54 18V46A4 4 0 0 1 50 50H14A4 4 0 0 1 10 46V18A4 4 0 0 1 14 14Z", "M21 41H43"),
    "local": ("M18 15H46A3 3 0 0 1 49 18V40H15V18A3 3 0 0 1 18 15ZM9 49H55", "M32 22A5.5 5.5 0 1 1 32 33A5.5 5.5 0 1 1 32 22Z"),
    "terminal": ("M14 13H50A4 4 0 0 1 54 17V47A4 4 0 0 1 50 51H14A4 4 0 0 1 10 47V17A4 4 0 0 1 14 13ZM19 25L27 32L19 39", "M33 40H44"),
}  # fmt: skip
STEPS = [
    ("timeline", "Load", "a timeline or a file"),
    ("part", "Choose", "all of it, or a part"),
    ("transcribe", "Transcribe", "on your own Mac"),
    ("edit", "Correct", "while you listen"),
    ("subtitles", "Add to DaVinci", "as a subtitle track"),
]
# The two large buttons: words, colours, and the icon on a 32 grid.
LARGE = {
    "start": ("Get started", "Install from source", ORANGE, INK, INK, "M8 5H24V27H8ZM12 11H20M12 16H20M12 21H17"),
    "demo": ("Watch the demo", "58 seconds, the real app", INK, PAPER, SOFT, "M16 4A12 12 0 1 1 16 28A12 12 0 1 1 16 4ZM13 11L21 16L13 21Z"),
}  # fmt: skip
SECTIONS = ["Setup", "App", "Subtitles", "Terminal", "Command line", "FAQ"]


def svg(width: float, height: float, title: str, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:g}" height="{height:g}" viewBox="0 0 {width:g} {height:g}">'
        f"<title>{title}</title>{body}</svg>\n"
    )


def drawing(name: str) -> str:
    if name == "transcribe":  # the logo's own mark says this best
        k = 44 / 240
        parts = zip(banner.SYMBOL, (PAPER, ORANGE), strict=True)
        return "".join(
            f'<path fill="{c}" d="{banner.commands(s, k, 32 - 128 * k, 32 - 128 * k)}"/>' for s, c in parts
        )
    lines, accent = ICONS[name]
    return (
        '<g fill="none" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round">'
        f'<path stroke="{PAPER}" d="{lines}"/><path stroke="{ORANGE}" d="{accent}"/></g>'
    )


def centred(words: str, x: float, y: float, size: float, face: str, colour: str) -> str:
    _, wide = text(words, 0, 0, size, face)
    return f'<g fill="{colour}">{text(words, x - wide / 2, y, size, face)[0]}</g>'


def workflow() -> str:
    width, height, tile = 1280, 330, 112
    step = (width - 2 * 130) / (len(STEPS) - 1)
    out = [f'<rect width="{width}" height="{height}" rx="24" fill="{INK}"/>']
    for n, (name, title, detail) in enumerate(STEPS):
        x = 130 + n * step
        if n:  # sound on its way to becoming text
            for i, tall in enumerate((10, 22, 34, 20, 10)):
                bar = x - step / 2 + (i - 2) * 14
                out.append(
                    f'<rect x="{bar - 3:.1f}" y="{118 - tall / 2:g}" width="6" height="{tall}" rx="3" fill="#565963"/>'
                )
        out.append(
            f'<rect x="{x - tile / 2:g}" y="{118 - tile / 2:g}" width="{tile}" height="{tile}" rx="26" fill="#262931"/>'
        )
        out.append(f'<g transform="translate({x - 40:g} 78) scale(1.25)">{drawing(name)}</g>')
        out.append(centred(title, x, 228, 27, DEMI, PAPER))
        out.append(centred(detail, x, 262, 20, MEDIUM, SOFT))
    return svg(width, height, "Load, choose, transcribe, correct, add to DaVinci", "".join(out))


def divider() -> str:
    """A quiet stretch of sound with the logo's ring in the middle."""
    width, heights = 1280, [4, 6, 10, 16, 9, 5, 12, 20, 13, 7, 4, 9, 15, 8, 5]
    out = []
    for side in (-1, 1):
        for i, tall in enumerate(heights):
            x = width / 2 + side * (34 + i * 13)
            out.append(f'<rect x="{x - 2:g}" y="{16 - tall / 2:g}" width="4" height="{tall}" rx="2"/>')
        a, b = sorted((width / 2 + side * 236, width / 2 + side * 640))
        out.append(f'<rect x="{a:g}" y="15" width="{b - a:g}" height="2" rx="1"/>')
    ring = f'<circle cx="{width / 2:g}" cy="16" r="9" fill="none" stroke="{ORANGE}" stroke-width="7"/>'
    return svg(width, 32, "", f'<g fill="#8b8890">{"".join(out)}</g>{ring}')


def badge(label: str, value: str) -> str:
    _, first = text(label, 0, 0, 14, MEDIUM)
    _, second = text(value, 0, 0, 14, DEMI)
    width = round(first + second + 44)
    body = f'<rect width="{width}" height="30" rx="8" fill="{INK}"/><rect x="12" y="10" width="4" height="10" rx="2" fill="{ORANGE}"/>'
    body += f'<g fill="{SOFT}">{text(label, 24, 20, 14, MEDIUM)[0]}</g><g fill="{PAPER}">{text(value, 24 + first + 7, 20, 14, DEMI)[0]}</g>'
    return svg(width, 30, f"{label} {value}", body)


def button(label: str) -> str:
    _, wide = text(label, 0, 0, 17, DEMI)
    width = round(wide + 40)
    ground = f'<rect x="1" y="1" width="{width - 2}" height="38" rx="10" fill="{INK}" stroke="#565963" stroke-width="1.5"/>'
    return svg(width, 40, label, ground + centred(label, width / 2, 26, 17, DEMI, PAPER))


def large_button(title: str, detail: str, ground: str, ink: str, small: str, icon: str) -> str:
    edge = ground if ground == ORANGE else "#565963"
    body = f'<rect x="1" y="1" width="350" height="74" rx="14" fill="{ground}" stroke="{edge}" stroke-width="1.5"/>'
    body += (
        f'<path transform="translate(20 22)" d="{icon}" fill="none" stroke="{ink}" stroke-width="2.4" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )
    body += f'<g fill="{ink}">{text(title, 70, 35, 23, DEMI)[0]}</g>'
    body += f'<g fill="{small}">{text(detail, 70, 57, 15, DEMI if ground == ORANGE else MEDIUM)[0]}</g>'
    return svg(352, 76, f"{title}. {detail}", body)


def write(name: str, source: str) -> None:
    file = ROOT / name
    file.parent.mkdir(exist_ok=True)
    file.write_text(source, encoding="utf-8")


if __name__ == "__main__":
    write("workflow.svg", workflow())
    write("divider.svg", divider())
    for icon in [*ICONS, "transcribe"]:
        write(
            f"icons/{icon}.svg",
            svg(64, 64, icon, f'<rect width="64" height="64" rx="15" fill="{INK}"/>{drawing(icon)}'),
        )
    version = tomllib.loads((ROOT.parents[1] / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    for key, label, value in (
        ("version", "Version", version),
        ("macos", "macOS", "Apple Silicon"),
        ("resolve", "DaVinci Resolve", "Studio"),
        ("python", "Python", "3.13"),
        ("local", "Runs", "on your Mac"),
        ("license", "License", "MIT"),
    ):
        write(f"badges/{key}.svg", badge(label, value))
    for name, parts in LARGE.items():
        write(f"button-{name}.svg", large_button(*parts))
    for section in SECTIONS:
        write(f"nav/{section.lower().replace(' ', '-')}.svg", button(section))
