"""The TUI's player, against a real ffplay without sound."""

import shutil
import subprocess
import time

import pytest

from ordrett.config import OrdrettError
from ordrett.player import Player


@pytest.mark.skipif(not shutil.which("ffplay"), reason="needs ffplay")
def test_player_reports_position_and_stops(tmp_path, monkeypatch):
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    file = tmp_path / "a.flac"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=20", "-ar", "16000", str(file)],
        check=True,
    )
    player = Player()
    try:
        player.play(file, 8.0)
        limit = time.time() + 10
        while player.position <= 8.3 and time.time() < limit:
            time.sleep(0.05)
        assert 8.3 < player.position < 12 and player.playing()
        player.play(file, 3.0, until=3.5)
        while player.playing() and time.time() < limit:
            time.sleep(0.05)
        assert not player.playing() and 3.0 <= player.position < 4
        with pytest.raises(OrdrettError):
            player.play(tmp_path / "gone.flac", 0)
    finally:
        player.stop()
