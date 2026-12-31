"""Timecode maths, including 29.97/59.94 drop frame."""


def _drop(fps: float) -> int:
    return round(fps * 0.066666)


def to_frames(tc: str, fps: float) -> int:
    drop_frame = ";" in tc
    h, m, s, f = (int(x) for x in tc.replace(";", ":").split(":"))
    base = round(fps)
    total = (h * 3600 + m * 60 + s) * base + f
    if drop_frame:
        minutes = h * 60 + m
        total -= _drop(fps) * (minutes - minutes // 10)
    return total


def from_frames(frames: int, fps: float, drop_frame: bool = False) -> str:
    base = round(fps)
    if drop_frame:
        drop = _drop(fps)
        per_min = base * 60 - drop
        per_10 = base * 600 - drop * 9
        tens, rest = divmod(frames, per_10)
        frames += drop * 9 * tens
        if rest >= base * 60:
            frames += drop * ((rest - base * 60) // per_min + 1)
    s, f = divmod(frames, base)
    return f"{s // 3600:02}:{s // 60 % 60:02}:{s % 60:02}{';' if drop_frame else ':'}{f:02}"


def true_fps(fps: float) -> float:
    """Resolve reports 23.976, 29.97 and 59.94; the exact rates are n*1000/1001."""
    base = round(fps)
    return base if abs(fps - base) < 0.001 else base * 1000 / 1001


def shift(tc: str, frames: int, fps: float) -> str:
    return from_frames(to_frames(tc, fps) + frames, fps, ";" in tc)
