"""Adding, continuing and removing models, with a stand-in for Hugging Face."""

import json
import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import huggingface_hub
import pytest
from huggingface_hub.errors import RepositoryNotFoundError

from ordrett import models, server
from ordrett.config import OrdrettError

CONFIG = {
    "model_type": "whisper",
    "architectures": ["WhisperForConditionalGeneration"],
    "num_mel_bins": 80,
    "max_source_positions": 4,
    "d_model": 2,
    "encoder_attention_heads": 1,
    "encoder_layers": 1,
    "vocab_size": 3,
    "max_target_positions": 4,
    "decoder_attention_heads": 1,
    "decoder_layers": 1,
}


def tiny(folder: Path, *names: str, config: dict[str, Any] = CONFIG) -> Path:
    import mlx.core as mx

    folder.mkdir(parents=True, exist_ok=True)
    (folder / "config.json").write_text(json.dumps(config), encoding="utf-8")
    for i, name in enumerate(names or ["model.safetensors"]):
        mx.save_safetensors(str(folder / name), {f"model.decoder.layers.{i}.fc1.bias": mx.ones((2,))})
    return folder


class Hub:
    """Repos are folders. `fail` stops the next download after its first file."""

    def __init__(self, root: Path) -> None:
        self.root, self.fail, self.sha = root, False, "one"
        self.models = root
        self.extra: dict[str, dict[str, Any]] = {}
        self.asked: list[Any] = []

    def model_info(self, repo: str, revision: str | None = None, **_: Any) -> Any:
        if repo == "no/network":
            raise OSError("offline")
        if not (self.root / repo).is_dir():
            raise RepositoryNotFoundError.__new__(RepositoryNotFoundError)  # its arguments need a response
        files = [
            SimpleNamespace(rfilename=f.name, size=f.stat().st_size) for f in (self.root / repo).iterdir()
        ]
        config = json.loads((self.root / repo / "config.json").read_text(encoding="utf-8"))
        info = {
            "id": repo,
            "sha": revision or self.sha,
            "gated": False,
            "library_name": "transformers",
            "config": config,
            "siblings": files,
            "safetensors": SimpleNamespace(total=1_000_000),
            "card_data": {"license": "apache-2.0"},
        }
        return SimpleNamespace(**{**info, **self.extra.get(repo, {})})

    def snapshot_download(self, repo: str, revision: str, local_dir: Path, allow_patterns: list[str]) -> None:
        self.asked.append((repo, revision, allow_patterns))
        for name in allow_patterns:
            if (self.root / repo / name).exists():
                shutil.copy(self.root / repo / name, local_dir / name)
            if self.fail:
                self.fail = False
                raise OSError("cut off")


@pytest.fixture
def hub(tmp_path, monkeypatch):
    fake = Hub(tmp_path / "hub")
    fake.models = tmp_path / "models"
    monkeypatch.setattr(models, "MODELS", fake.models)
    monkeypatch.setattr(huggingface_hub, "HfApi", lambda: fake)
    monkeypatch.setattr(huggingface_hub, "snapshot_download", fake.snapshot_download)
    return fake


def added() -> dict[str, dict[str, Any]]:
    return {m["id"]: m for m in models.catalog() if not m.get("default")}


@pytest.mark.parametrize(
    ("names", "wanted"),
    [
        (["model.safetensors", "model.fp32-00001-of-00002.safetensors"], ["model.safetensors"]),
        (
            ["model-00002-of-00002.safetensors", "model-00001-of-00002.safetensors"],
            ["model-00001-of-00002.safetensors", "model-00002-of-00002.safetensors"],
        ),
        (["model-00001-of-00002.safetensors"], []),  # half a model
        (["weights.safetensors", "model.fp32.safetensors"], []),
    ],
)
def test_only_one_copy_of_the_weights(names, wanted):
    assert models.weight_files(names) == wanted


@pytest.mark.parametrize(
    "text",
    [
        "a/B-c.1",
        " a/B-c.1 ",
        "https://huggingface.co/a/B-c.1",
        "huggingface.co/a/B-c.1/tree/main",
        "https://huggingface.co/a/B-c.1?library=transformers",
    ],
)
def test_names_and_links(text):
    assert models._repo(text) == "a/B-c.1"


@pytest.mark.parametrize("text", ["", "a", "a/b/c", "https://example.com/a/b", "a b/c", "../../x"])
def test_other_text_is_not_a_model(text):
    with pytest.raises(OrdrettError):
        models._repo(text)


def test_check_then_add(hub):
    tiny(hub.root / "a/Big", "model.safetensors", "model.fp32-00001-of-00001.safetensors")
    found = models.check("https://huggingface.co/a/Big")
    assert (found["source"], found["publisher"], found["license"]) == ("a/Big", "a", "Apache 2.0")
    assert found["disk_mb"] == 2
    assert found["fits"]
    assert not added()  # looking changes nothing
    assert models.add("a/Big") == "big"
    assert hub.asked[0][2] == ["config.json", "generation_config.json", "model.safetensors"]
    assert added()["big"]["installed"]
    assert added()["big"]["revision"] == "one"
    assert (models.path("big") / "weights.safetensors").exists()
    assert not list(hub.models.glob(".*"))
    with pytest.raises(OrdrettError, match="already in the list"):
        models.check("a/Big")


def test_the_same_name_from_two_publishers(hub):
    for owner in ("a", "b"):
        tiny(hub.root / owner / "whisper")
    assert [models.add("a/whisper"), models.add("b/whisper")] == ["whisper", "b-whisper"]


def test_recommended_models_have_their_own_names(hub):
    repo = "KBLab/kb-whisper-large"
    tiny(hub.root / repo)
    models.add(repo)
    assert added()["kb-whisper-large"]["name"] == "KB-Whisper Large"
    assert [m["repo"] for m in models.recommended() if m["added"]] == [repo]


def test_a_stopped_download_can_be_continued(hub):
    tiny(hub.root / "a/b")
    hub.fail = True
    with pytest.raises(OrdrettError, match="continue"):
        models.add("a/b")
    assert added()["b"]["unfinished"]
    assert not added()["b"]["installed"]
    hub.sha = "two"  # a new version came out; the half that is here belongs to the old one
    models.download("b")
    assert added()["b"]["installed"]
    assert added()["b"]["revision"] == "one"
    assert "unfinished" not in added()["b"]
    assert not list(hub.models.glob(".*"))


def test_adding_again_continues_too(hub):
    tiny(hub.root / "a/b")
    hub.fail = True
    with pytest.raises(OrdrettError):
        models.add("a/b")
    assert models.add("a/b") == "b"
    assert added()["b"]["installed"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"library_name": "ctranslate2", "config": {}}, "made for faster-whisper"),
        ({"library_name": "mlx"}, "made for MLX"),
        ({"gated": "manual"}, "account"),
        ({"config": {"model_type": "bert"}}, "not a Whisper model"),
        (
            {"config": {"model_type": "whisper", "architectures": ["WhisperForAudioClassification"]}},
            "not a Whisper",
        ),
        ({"siblings": []}, "no safetensors"),
    ],
)
def test_models_that_cannot_be_used(hub, change, message):
    tiny(hub.root / "a/b")
    hub.extra["a/b"] = change
    for action in (models.check, models.add):
        with pytest.raises(OrdrettError, match=message):
            action("a/b")
    assert not added()


@pytest.mark.parametrize(("repo", "message"), [("no/where", "not found"), ("no/network", "reached")])
def test_hugging_face_says_no(hub, repo, message):
    with pytest.raises(OrdrettError, match=message):
        models.check(repo)


def test_too_little_space(hub, monkeypatch):
    tiny(hub.root / "a/b")
    monkeypatch.setattr(models, "_free", lambda: 10)
    assert not models.check("a/b")["fits"]
    with pytest.raises(OrdrettError, match="free space"):
        models.add("a/b")
    assert not hub.asked


def test_removing_leaves_the_folder_it_came_from(hub, tmp_path):
    source = tiny(tmp_path / "Min modell å")
    assert models.check(str(source))["fits"]
    model_id = models.add(str(source))
    assert added()[model_id]["name"] == "Min modell å"
    models.remove(model_id)
    assert not added()
    assert not list(hub.models.iterdir())
    assert (source / "model.safetensors").exists()


@pytest.mark.parametrize("model_id", [models.DEFAULT_MODEL, "nope", "..", ""])
def test_only_added_models_are_removed(hub, model_id):
    hub.models.mkdir()
    with pytest.raises(OrdrettError):
        models.remove(model_id)
    assert hub.models.exists()


def test_the_window_adds_and_removes(hub, tmp_path, monkeypatch):
    source = tiny(tmp_path / "mine")
    started: list[Any] = []
    monkeypatch.setattr(server.jobs, "start", lambda kind, args: started.append((kind, args)))
    monkeypatch.setattr(server, "picker", lambda folder: str(source) if folder else None)
    found = server._post("/api/model-folder", {})
    assert found
    assert found == server._post("/api/check-model", {"source": str(source)})
    server._post("/api/add-model", {"source": found["source"]})
    assert started == [("download", ["models", "add", str(source)])]
    models.add(str(source))
    monkeypatch.setattr(server.jobs, "running", lambda: True)
    with pytest.raises(OrdrettError, match="running"):
        server._post("/api/remove-model", {"model": "mine"})
    monkeypatch.setattr(server.jobs, "running", lambda: False)
    server._post("/api/remove-model", {"model": "mine"})
    assert not added()
    for wrong in (None, 1, "--events"):
        with pytest.raises(OrdrettError):
            server._post("/api/add-model", {"source": wrong})
