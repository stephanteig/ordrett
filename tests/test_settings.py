"""What the app remembers between runs."""

import json

import pytest

from ordrett import server, settings
from ordrett.config import OrdrettError


@pytest.fixture(autouse=True)
def file(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "FILE", tmp_path / "deep" / "settings.json")
    return settings.FILE


def test_changes_are_kept_apart():
    assert settings.read() == {"audio": "flac", "model": None, "tabs": None, "tab": None}
    server._post("/api/settings", {"audio": "mp3"})
    server._post("/api/settings", {"tabs": ["Å/b/c"], "tab": "Å/b/c"})
    server._post("/api/settings", {"tabs": [], "tab": None})
    server._post("/api/settings", {"model": "kb-whisper-large"})
    assert settings.read() == {"audio": "mp3", "model": "kb-whisper-large", "tabs": [], "tab": None}


@pytest.mark.parametrize(
    "bad", [{"audio": "ogg"}, {"tabs": "a"}, {"tabs": [1]}, {"tab": 1}, {"model": 1}, {"other": 1}]
)
def test_wrong_values_are_refused(bad):
    with pytest.raises(OrdrettError):
        settings.update(bad)


@pytest.mark.parametrize("text", ["", "[]", json.dumps({"audio": 1, "tabs": {}, "tab": []})])
def test_a_damaged_file_is_ignored(file, text):
    file.parent.mkdir()
    file.write_text(text)
    assert settings.read() == settings.DEFAULTS
