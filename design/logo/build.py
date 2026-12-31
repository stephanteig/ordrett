# /// script
# requires-python = ">=3.13"
# dependencies = ["skia-pathops", "fonttools", "resvg-py", "pillow", "svglib", "reportlab"]
# ///
"""Builds every Ordrett logo file from one drawing. Run on a Mac: uv run design/logo/build.py.

Shapes are drawn as strokes on a 256 grid and expanded to filled outlines.
"""

import io
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import resvg_py
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib.path import parse_path
from pathops import LineCap, LineJoin
from pathops import Path as Shape
from PIL import Image
from reportlab import rl_config
from reportlab.graphics import renderPDF
from svglib.svglib import svg2rlg

rl_config.invariant = 1  # no timestamps, so unchanged files stay unchanged in Git
ROOT = Path(__file__).parent
ORANGE, INK, PAPER = "#fd4b01", "#1a1c22", "#f6f3f0"
CLEAR = 22  # one bar width of empty space around every logo


def outline(strokes: str, width: float) -> Shape:
    out = Shape()
    for part in re.findall(r"M[^M]+", strokes):
        shape = Shape()
        parse_path(part, shape.getPen(glyphSet=None))
        shape.stroke(width, LineCap.ROUND_CAP, LineJoin.ROUND_JOIN, 10)
        shape.convertConicsToQuads()
        shape.simplify()
        out.addPath(shape)
    out.simplify(fix_winding=True)
    return out


def ring(x, y, r) -> str:
    return f"M{x} {y - r}A{r} {r} 0 1 1 {x} {y + r}A{r} {r} 0 1 1 {x} {y - r}Z"


def commands(shape: Shape, k=1.0, x=0.0, y=0.0) -> str:
    pen = SVGPathPen(None, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    shape.draw(TransformPen(pen, (k, 0, 0, k, x, y)))
    return pen.getCommands()


E = math.radians(60)
WORD = outline(
    "M86 56A72 72 0 1 1 86 200A72 72 0 1 1 86 56ZM212 200V154C212 130 228 116 252 116M332 116A42 42 0 1 1 332 200"
    "A42 42 0 1 1 332 116ZM374 56V158M422 200V154C422 130 438 116 462 116"
    f"M492 158H576A42 42 0 1 0 {534 + 42 * math.cos(E):.3f} {158 + 42 * math.sin(E):.3f}"
    "M646 70V176A24 24 0 0 0 670 200H673M716 70V176A24 24 0 0 0 740 200H743M620 116H743",
    28,
)
# Each mark is (sound and text, the O), so the O can have its own colour.
SYMBOL = (
    outline("M19 102V154M55 56V200M91 84V172M219 90H237M219 128H237M129 176H237", 22),
    outline(ring(158, 109, 28.5), 23),
)
SUBMARK = outline("M32 98V158M84 46V210M150 192H226", 34), outline(ring(174, 102, 34), 32)

# name: (sound and text, the O, the name)
COLOURS = {
    "colour": (INK, ORANGE, INK),
    "reversed": (PAPER, ORANGE, PAPER),
    "black": ("#000000",) * 3,
    "white": ("#ffffff",) * 3,
}
ICONS = {
    "primary": (INK, PAPER, ORANGE),
    "orange-on-black": (INK, ORANGE, ORANGE),
    "black-on-orange": (ORANGE, INK, INK),
}


def svg(width, height, body, left=0.0, top=0.0) -> str:
    size = f"{left:g} {top:g} {width:g} {height:g}"
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:g}" height="{height:g}" viewBox="{size}"><title>Ordrett</title>{body}</svg>\n'


def path(shape, fill, *place) -> str:
    return f'<path fill="{fill}" d="{commands(shape, *place)}"/>'


def layout(name: str, colours) -> str:
    text, o, word = colours
    parts = {
        "symbol": [(SYMBOL[0], text), (SYMBOL[1], o)],
        "submark": [(SUBMARK[0], text), (SUBMARK[1], o)],
        "wordmark": [(WORD, word)],
        "horizontal": [(SYMBOL[0], text), (SYMBOL[1], o), (WORD, word, 1, 290, 0)],
        "stacked": [
            (SYMBOL[0], text, 1.6, 0, 0),
            (SYMBOL[1], o, 1.6, 0, 0),
            (WORD, word, 0.8, 128 * 1.6 - 385.5 * 0.8, 356),
        ],
    }[name]
    boxes = []
    for shape, _, *place in parts:
        k, x, y = place or (1, 0, 0)
        a, b, c, d = shape.bounds
        boxes.append((a * k + x, b * k + y, c * k + x, d * k + y))
    left, top = (math.floor(min(b[i] for b in boxes)) - CLEAR for i in (0, 1))
    right, bottom = (math.ceil(max(b[i] for b in boxes)) + CLEAR for i in (2, 3))
    return svg(right - left, bottom - top, "".join(path(s, f, *p) for s, f, *p in parts), left, top)


def icon(colours, mark=SYMBOL, share=0.6, shape="square", size=1024) -> str:
    """An app icon. share is the mark's part of the width; shape is square, mac (own rounding and margin) or clear."""
    ground, text, o = colours
    x0, y0 = min(m.bounds[0] for m in mark), min(m.bounds[1] for m in mark)
    x1, y1 = max(m.bounds[2] for m in mark), max(m.bounds[3] for m in mark)
    k = size * share / (x1 - x0)
    place = k, size / 2 - k * (x0 + x1) / 2, size / 2 - k * (y0 + y1) / 2
    unit = size / 1024
    tile = {
        "square": f'<rect width="{size}" height="{size}" fill="{ground}"/>',
        "clear": "",
        "mac": f'<rect x="{100 * unit:g}" y="{100 * unit:g}" width="{824 * unit:g}" height="{824 * unit:g}" rx="{185 * unit:g}" fill="{ground}"/>',
    }
    return svg(size, size, tile[shape] + path(mark[0], text, *place) + path(mark[1], o, *place))


def png(source: str, width: int) -> Image.Image:
    return Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=source, width=width)))).convert(
        "RGBA"
    )


def write(name: str, text: str):
    file = ROOT / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")


def picture(name: str, image: Image.Image, opaque=False):
    file = ROOT / name
    file.parent.mkdir(parents=True, exist_ok=True)
    (image.convert("RGB") if opaque else image).save(file, optimize=True)


def logos():
    for name, width in (
        ("symbol", 1024),
        ("submark", 1024),
        ("stacked", 2048),
        ("horizontal", 2048),
        ("wordmark", 2048),
    ):
        for colour, values in COLOURS.items():
            source = layout(name, values)
            write(f"svg/ordrett-{name}-{colour}.svg", source)
            picture(f"png/ordrett-{name}-{colour}.png", png(source, width))
            (ROOT / "pdf").mkdir(exist_ok=True)
            renderPDF.drawToFile(
                svg2rlg(str(ROOT / f"svg/ordrett-{name}-{colour}.svg")),
                str(ROOT / f"pdf/ordrett-{name}-{colour}.pdf"),
                msg="",
                autoCrop=0,
            )


def mac_image(colours, pixels: int) -> Image.Image:
    small = pixels <= 32  # the full mark closes up here
    return png(icon(colours, SUBMARK if small else SYMBOL, 0.66 if small else 0.52, "mac"), pixels)


def apple():
    images = []
    sets = "app-icon/apple/Assets.xcassets"
    info = {"author": "xcode", "version": 1}
    write(f"{sets}/Contents.json", json.dumps({"info": info}, indent=2))
    grey = ("#000000", "#ffffff", "#b0b0b0")
    for look, colours, shape in (
        ("", ICONS["primary"], "square"),
        ("dark", ICONS["primary"], "clear"),
        ("tinted", grey, "square"),
    ):
        file = f"ios-1024{'-' + look if look else ''}.png"
        picture(
            f"{sets}/AppIcon.appiconset/{file}",
            png(icon(colours, share=0.66, shape=shape), 1024),
            opaque=shape == "square",
        )
        images.append(
            {
                "filename": file,
                "idiom": "universal",
                "platform": "ios",
                "size": "1024x1024",
                **({"appearances": [{"appearance": "luminosity", "value": look}]} if look else {}),
            }
        )
    for name, colours in ICONS.items():
        write(f"app-icon/svg/{name}.svg", icon(colours, share=0.66))
        write(f"app-icon/svg/{name}-mac.svg", icon(colours, share=0.52, shape="mac"))
        picture(f"app-icon/apple/square-1024-{name}.png", png(icon(colours, share=0.66), 1024), opaque=True)
        with tempfile.TemporaryDirectory() as tmp:
            iconset = Path(tmp) / "Ordrett.iconset"
            iconset.mkdir()
            for points in (16, 32, 128, 256, 512):
                for scale in (1, 2):
                    image = mac_image(colours, points * scale)
                    image.save(iconset / f"icon_{points}x{points}{'@2x' if scale == 2 else ''}.png")
                    if name == "primary":
                        file = f"mac-{points}{'@2x' if scale == 2 else ''}.png"
                        picture(f"{sets}/AppIcon.appiconset/{file}", image)
                        images.append(
                            {
                                "filename": file,
                                "idiom": "mac",
                                "scale": f"{scale}x",
                                "size": f"{points}x{points}",
                            }
                        )
            subprocess.run(
                [
                    "iconutil",
                    "-c",
                    "icns",
                    str(iconset),
                    "-o",
                    str(ROOT / f"app-icon/apple/Ordrett-{name}.icns"),
                ],
                check=True,
            )
    write(f"{sets}/AppIcon.appiconset/Contents.json", json.dumps({"images": images, "info": info}, indent=2))


def android():
    res = "app-icon/android/res"
    x0, x1 = 8, 248
    k = 54 / (x1 - x0)  # keeps the whole mark inside the 66 dp circle that no launcher cuts
    place = k, 54 - k * 128, 54 - k * 128

    def vector(text, o):
        paths = "".join(
            f'    <path android:fillColor="{c}" android:pathData="{commands(s, *place)}"/>\n'
            for s, c in zip(SYMBOL, (text, o), strict=True)
        )
        return (
            '<?xml version="1.0" encoding="utf-8"?>\n<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            f'    android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">\n{paths}</vector>\n'
        )

    write(f"{res}/drawable/ic_launcher_foreground.xml", vector(PAPER, ORANGE))
    write(f"{res}/drawable/ic_launcher_monochrome.xml", vector("#ffffff", "#ffffff"))
    write(
        f"{res}/values/ic_launcher_background.xml",
        f'<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <color name="ic_launcher_background">{INK}</color>\n</resources>\n',
    )
    adaptive = (
        '<?xml version="1.0" encoding="utf-8"?>\n<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@color/ic_launcher_background"/>\n    <foreground android:drawable="@drawable/ic_launcher_foreground"/>\n'
        '    <monochrome android:drawable="@drawable/ic_launcher_monochrome"/>\n</adaptive-icon>\n'
    )
    write(f"{res}/mipmap-anydpi-v26/ic_launcher.xml", adaptive)
    write(f"{res}/mipmap-anydpi-v26/ic_launcher_round.xml", adaptive)
    for density, pixels in (("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)):
        picture(f"{res}/mipmap-{density}/ic_launcher.png", png(icon(ICONS["primary"], share=0.66), pixels))
    picture("app-icon/android/play-store-512.png", png(icon(ICONS["primary"], share=0.66), 512), opaque=True)


def web():
    primary = ICONS["primary"]
    # The favicon has its own rounding, because browsers show it as it is.
    small = icon(primary, SUBMARK, 0.74).replace('height="1024" fill', 'height="1024" rx="220" fill')
    write("app-icon/web/favicon.svg", small)
    sizes = [png(small, s) for s in (16, 32, 48)]
    sizes[-1].save(
        ROOT / "app-icon/web/favicon.ico", sizes=[(s, s) for s in (16, 32, 48)], append_images=sizes[:-1]
    )
    for s, image in zip((16, 32), sizes, strict=False):
        picture(f"app-icon/web/favicon-{s}.png", image)
    picture("app-icon/web/apple-touch-icon.png", png(icon(primary, share=0.66), 180), opaque=True)
    for s in (192, 512):
        picture(f"app-icon/web/icon-{s}.png", png(icon(primary, share=0.66), s), opaque=True)
    picture("app-icon/web/icon-maskable-512.png", png(icon(primary, share=0.6), 512), opaque=True)
    write(
        "app-icon/web/site.webmanifest",
        json.dumps(
            {
                "name": "Ordrett",
                "short_name": "Ordrett",
                "theme_color": INK,
                "background_color": INK,
                "icons": [
                    {"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
                    {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"},
                    {
                        "src": "icon-maskable-512.png",
                        "sizes": "512x512",
                        "type": "image/png",
                        "purpose": "maskable",
                    },
                ],
            },
            indent=2,
        )
        + "\n",
    )
    write(
        "app-icon/web/head.html",
        '<link rel="icon" href="favicon.ico" sizes="any">\n<link rel="icon" href="favicon.svg" type="image/svg+xml">\n'
        '<link rel="apple-touch-icon" href="apple-touch-icon.png">\n<link rel="manifest" href="site.webmanifest">\n',
    )


def ordrett():
    """The files the app itself uses."""
    target = ROOT.parents[1] / "ordrett/web"
    shutil.copy(ROOT / "svg/ordrett-horizontal-reversed.svg", target / "logo.svg")
    shutil.copy(ROOT / "app-icon/web/favicon.svg", target / "favicon.svg")
    mac_image(ICONS["primary"], 512).save(target / "icon.png", optimize=True)


if __name__ == "__main__":
    for old in ("svg", "pdf", "png", "app-icon"):  # everything in these is made here
        shutil.rmtree(ROOT / old, ignore_errors=True)
    logos()
    apple()
    android()
    web()
    ordrett()
