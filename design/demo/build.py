# /// script
# requires-python = ">=3.13"
# dependencies = ["resvg-py", "pillow"]
# ///
"""Makes a video that is safe to show in screenshots. Run on a Mac: uv run design/demo/build.py.

A drawn day by a fjord, read in Norwegian by the Mac's own voice. It shows no real people, places or customers.
"""

import io
import itertools
import math
import random
import subprocess
import sys
import tempfile
import wave
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import resvg_py
from PIL import Image

ROOT = Path(__file__).parent
W, H, FPS, SEA = 1920, 1080, 25, 700
RATE = 48000
GAP = 0.55  # seconds between the lines

# Each line starts at this time of day in the picture: 0 is before dawn, 1 is night.
LINES = [
    (0.00, "Klokken er fem om morgenen, og fjorden ligger helt stille."),
    (0.12, "Den første båten drar ut før sola når over fjellet."),
    (0.24, "Om bord er det kaffe på termos og brødskiver i matpakka."),
    (0.42, "Midt på dagen står sola høyt, og vannet blir nesten grønt."),
    (0.52, "Nå kommer også måkene, for de vet når garnene trekkes."),
    (0.64, "Om kvelden blir det kaldere, og båten drar hjem igjen."),
    (0.75, "Lyset blir oransje, og fjellene blir til mørke silhuetter."),
    (0.92, "Så blir det natt, og fjorden ligger stille igjen."),
]
# time of day: top of the sky, sky at the horizon, water close to us
SKY = [
    (0.00, "#1a2342", "#5f5876", "#1b2740"),
    (0.14, "#38507f", "#d99a86", "#33476a"),
    (0.28, "#4a86bd", "#f4d2a6", "#2f6580"),
    (0.45, "#3b87c8", "#c5e4ee", "#1f7a78"),
    (0.60, "#4d8cc0", "#f0dcb4", "#2a6f7c"),
    (0.75, "#5b4a7c", "#ff8a4a", "#4a3a5c"),
    (0.85, "#2c2549", "#c4513a", "#2a2342"),
    (0.94, "#0f1530", "#2b3258", "#10172e"),
    (1.00, "#0b1024", "#202a4c", "#0d1429"),
]


def mix(a: str, b: str, t: float) -> str:
    pairs = zip(bytes.fromhex(a[1:]), bytes.fromhex(b[1:]), strict=True)
    return "#" + bytes(round(x + (y - x) * t) for x, y in pairs).hex()


def between(low: float, high: float, value: float) -> float:
    """0 before low, 1 after high, and a soft way between."""
    t = min(max((value - low) / (high - low), 0), 1)
    return t * t * (3 - 2 * t)


def colours(day: float) -> list[str]:
    for (a, *first), (b, *second) in itertools.pairwise(SKY):
        if day <= b:
            return [mix(x, y, (day - a) / (b - a)) for x, y in zip(first, second, strict=True)]
    return list(SKY[-1][1:])


def ridge(seed: int, low: float, high: float, rough: float) -> list[tuple[float, float]]:
    """A mountain range, made by splitting a line again and again."""
    dice = random.Random(seed)
    heights = [dice.uniform(low, high) for _ in range(6)]
    while len(heights) < 160:
        heights = [
            h for a, b in itertools.pairwise(heights) for h in (a, (a + b) / 2 + dice.uniform(-rough, rough))
        ] + heights[-1:]
        rough *= 0.52
    step = W / (len(heights) - 1)
    return [(i * step, SEA - max(h, 6)) for i, h in enumerate(heights)]


RANGES = [(ridge(4, 190, 400, 90), 0.30), (ridge(11, 110, 290, 70), 0.55), (ridge(23, 20, 170, 50), 0.80)]
STARS = [
    (random.Random(i).uniform(0, W), random.Random(i + 900).uniform(0, 420), i % 3 + 1) for i in range(110)
]


def boat(x: float, y: float, flip: int, dark: str, lamp: float) -> str:
    return (
        f'<g transform="translate({x:.1f} {y:.1f}) scale({flip * 1.25} 1.25)">'
        f'<path fill="{dark}" d="M-92 -22H96L74 16H-76Z"/><path fill="#f6f3f0" d="M-88 -22H94L91 -15H-85Z"/>'
        f'<path fill="{dark}" d="M-52 -64H2V-22H-52Z"/><path fill="{dark}" d="M-28 -118H-23V-64H-28Z"/>'
        f'<path fill="#fd4b01" d="M-57 -70H7V-63H-57Z"/>'
        f'<rect x="-42" y="-54" width="15" height="14" fill="#ffd58a" opacity="{0.35 + 0.65 * lamp:.2f}"/>'
        f'<rect x="-20" y="-54" width="15" height="14" fill="#ffd58a" opacity="{0.35 + 0.65 * lamp:.2f}"/></g>'
    )


def frame(day: float, seconds: float) -> str:
    top, horizon, water = colours(day)
    night = between(0.84, 0.94, day) + 1 - between(0.0, 0.16, day)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><defs>'
        f'<linearGradient id="s" x2="0" y2="1"><stop stop-color="{top}"/><stop offset="1" stop-color="{horizon}"/></linearGradient>'
        f'<linearGradient id="w" x2="0" y2="1"><stop stop-color="{mix(horizon, water, 0.35)}"/><stop offset=".8" stop-color="{water}"/></linearGradient>'
        '<radialGradient id="g"><stop stop-color="#fff1cf" stop-opacity=".75"/><stop offset="1" stop-color="#ffc98a" stop-opacity="0"/></radialGradient>'
        f'</defs><rect width="{W}" height="{SEA}" fill="url(#s)"/>'
    ]
    for x, y, r in STARS:
        glow = night * (0.5 + 0.3 * math.sin(seconds * 1.7 + x))
        if glow > 0.02:
            out.append(
                f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r * 0.8:.1f}" fill="#fff" opacity="{glow:.2f}"/>'
            )

    way = (day - 0.08) / 0.76  # the sun's way across the sky
    sun_x, sun_y = 260 + way * 1420, SEA + 40 - 610 * math.sin(math.pi * min(max(way, 0), 1))
    if 0 < way < 1:
        colour = mix("#ff7a33", "#fff6dc", between(0.05, 0.6, math.sin(math.pi * way)))
        out.append(f'<circle cx="{sun_x:.1f}" cy="{sun_y:.1f}" r="300" fill="url(#g)"/>')
        out.append(f'<circle cx="{sun_x:.1f}" cy="{sun_y:.1f}" r="56" fill="{colour}"/>')

    land, mirror = [], []
    for points, depth in RANGES:
        shade = mix(horizon, mix("#22384a", "#0c1120", min(night, 1)), depth)
        line = "L".join(f"{x:.0f} {y:.1f}" for x, y in points)
        land.append(f'<path fill="{shade}" d="M0 {SEA}L{line}L{W} {SEA}Z"/>')
        back = "L".join(f"{x:.0f} {SEA + (SEA - y) * 0.62:.1f}" for x, y in points)
        mirror.append(f'<path fill="{shade}" opacity=".42" d="M0 {SEA}L{back}L{W} {SEA}Z"/>')
    out += land
    out.append(f'<rect y="{SEA}" width="{W}" height="{H - SEA}" fill="url(#w)"/>')
    out += mirror

    dice = random.Random(7)
    for _ in range(95):  # ripples, longer and further apart close to us
        near = dice.random() ** 1.4
        y = SEA + 8 + near * (H - SEA - 20)
        long = 40 + near * 260
        x = (dice.uniform(0, W) + seconds * (6 + near * 22)) % (W + 400) - 200
        light = 0.07 + 0.09 * math.sin(seconds * 1.1 + y)
        if 0 < way < 1 and abs(x - sun_x) < 90 + near * 190:
            light += 0.34
        out.append(
            f'<rect x="{x - long / 2:.1f}" y="{y:.1f}" width="{long:.0f}" height="{2 + near * 4:.1f}" rx="2" fill="{mix(horizon, "#ffffff", 0.35)}" opacity="{max(light, 0):.2f}"/>'
        )

    # The quay with a boathouse on the left
    dark = mix("#26323e", "#090d18", min(night, 1))
    out.append(
        f'<path fill="{dark}" d="M0 742H330V760H0ZM40 760H56V850H40ZM160 760H176V850H160ZM290 760H306V850H290Z"/>'
        f'<path fill="{mix("#a8402a", "#2a1420", min(night, 1))}" d="M30 742V640L112 580L194 640V742Z"/>'
        f'<path fill="{dark}" d="M16 648L112 574L208 648L200 660L112 594L24 660Z"/>'
        f'<rect x="92" y="664" width="40" height="36" fill="#ffd58a" opacity="{0.25 + 0.75 * min(night, 1):.2f}"/>'
    )
    out_way, home = between(0.12, 0.44, day), between(0.64, 0.92, day)
    x = 450 + 860 * (out_way - home)
    y = 800 + 5 * math.sin(seconds * 1.5)
    out.append(boat(x, y, -1 if day > 0.63 else 1, mix("#1d2b38", "#080c16", min(night, 1)), min(night, 1)))
    gulls = between(0.50, 0.54, day) - between(0.68, 0.73, day)
    if gulls > 0.01:
        for n in range(7):
            a = seconds * (0.5 + n * 0.04) + n * 1.9
            gx, gy = x + math.cos(a) * (150 + n * 34), 560 - n * 26 + math.sin(a * 1.3) * 46
            flap = 13 * math.sin(seconds * 7 + n * 2)
            out.append(
                f'<path d="M{gx - 25:.1f} {gy - flap:.1f}Q{gx - 11:.1f} {gy - 11:.1f} {gx:.1f} {gy:.1f}Q{gx + 11:.1f} {gy - 11:.1f} {gx + 25:.1f} {gy - flap:.1f}" fill="none" stroke="#f6f3f0" stroke-width="5" stroke-linecap="round" opacity="{gulls:.2f}"/>'
            )
    return "".join(out) + "</svg>"


def pixels(moment: tuple[float, float]) -> bytes:
    data = bytes(resvg_py.svg_to_bytes(svg_string=frame(*moment)))
    return Image.open(io.BytesIO(data)).convert("RGB").tobytes()


def ffmpeg(*args: str | Path) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def speech(folder: Path) -> tuple[bytes, list[float]]:
    """The lines read aloud as one track, and when each of them starts."""
    sound, starts = bytes(round(0.8 * RATE) * 2), []
    for n, (_, line) in enumerate(LINES):
        spoken, plain = folder / f"{n}.aiff", folder / f"{n}.wav"
        subprocess.run(["say", "-v", "Nora", "-r", "165", "-o", spoken, line], check=True)
        ffmpeg("-i", spoken, "-ac", 1, "-ar", RATE, "-c:a", "pcm_s16le", plain)
        starts.append(len(sound) / 2 / RATE)
        with wave.open(str(plain)) as file:
            sound += file.readframes(file.getnframes()) + bytes(round(GAP * RATE) * 2)
    return sound + bytes(round(1.2 * RATE) * 2), starts


def days(starts: list[float], length: float) -> list[tuple[float, float]]:
    """The time of day for every frame, so the picture follows what is said."""
    marks = [(0.0, 0.0), *zip(starts[1:], (day for day, _ in LINES[1:]), strict=True), (length, 1.0)]
    out = []
    for n in range(int(length * FPS)):
        t = n / FPS
        (a, x), (b, y) = next(pair for pair in itertools.pairwise(marks) if t < pair[1][0])
        out.append((x + (y - x) * (t - a) / (b - a), t))
    return out


def main() -> None:
    if sys.argv[1:]:  # single pictures, to look at while drawing
        for day in sys.argv[1:]:
            Image.frombytes("RGB", (W, H), pixels((float(day), float(day) * 40))).save(ROOT / f"{day}.png")
        return
    with tempfile.TemporaryDirectory() as tmp:
        sound, starts = speech(Path(tmp))
        length = len(sound) / 2 / RATE
        voice, sea, silent = ROOT / "tale.wav", ROOT / "bolger.wav", Path(tmp) / "silent.mp4"
        with wave.open(str(voice), "wb") as file:
            file.setparams((1, 2, RATE, 0, "NONE", ""))
            file.writeframes(sound)
        noise = f"anoisesrc=color=brown:sample_rate={RATE}:duration={length}:seed=3"
        ffmpeg(
            "-f",
            "lavfi",
            "-i",
            noise,
            "-af",
            "lowpass=900,highpass=120,tremolo=f=0.14:d=0.7,volume=0.35",
            sea,
        )
        command = f"ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s {W}x{H} -r {FPS} -i - -c:v libx264 -crf 17 -preset fast"
        command += " -pix_fmt yuv420p -colorspace bt709 -color_primaries bt709 -color_trc bt709 -vf scale=out_color_matrix=bt709"
        with (
            subprocess.Popen([*command.split(), str(silent)], stdin=subprocess.PIPE) as video,
            ProcessPoolExecutor(6) as pool,
        ):
            assert video.stdin
            for picture in pool.map(pixels, days(starts, length), chunksize=8):
                video.stdin.write(picture)
        both = "[1:a][2:a]amix=inputs=2:duration=first:normalize=0,aresample=48000[a]"
        # fmt: off
        ffmpeg("-i", silent, "-i", voice, "-i", sea, "-filter_complex", both, "-map", "0:v", "-map", "[a]",
               "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", ROOT / "fjorden.mp4")
        # fmt: on


if __name__ == "__main__":
    main()
