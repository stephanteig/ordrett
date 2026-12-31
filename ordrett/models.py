"""Whisper models: the two defaults, plus any Hugging Face Whisper model or local folder.

Original weights are downloaded and converted to MLX here, so any repo in the standard
Hugging Face Whisper format works without someone having published an MLX version.
"""

import json
import re
import shutil
import threading
from collections.abc import Iterable
from pathlib import Path
from typing import Any, cast

from .config import MODELS, OrdrettError, Progress

DEFAULTS: dict[str, dict[str, Any]] = {
    "nb-whisper-large": {
        "name": "NB-Whisper Large",
        "repo": "NbAiLab/nb-whisper-large",
        "revision": "8c6249fdeeb4dcd05e5735a4c39640607eb6e4ac",
        "note": "Norwegian, from the National Library. Slower than Turbo.",
        "download_mb": 6174,
    },
    "whisper-large-v3-turbo": {
        "name": "Whisper Large v3 Turbo",
        "repo": "openai/whisper-large-v3-turbo",
        "revision": "41f01f3fe87f28c78e2fbf8b568835947dd65ed9",
        "note": "OpenAI, about 100 languages. Fast.",
        "download_mb": 1618,
    },
}
DEFAULT_MODEL = "nb-whisper-large"
# Suggested in the app. Unlike the defaults they have no fixed revision: the newest is downloaded.
RECOMMENDED: dict[str, dict[str, Any]] = {
    "NbAiLab/nb-whisper-medium": {
        "name": "NB-Whisper Medium",
        "note": "Norwegian. Smaller than Large.",
        "download_mb": 3056,
    },
    "NbAiLab/nb-whisper-small": {
        "name": "NB-Whisper Small",
        "note": "Norwegian. Takes the least space.",
        "download_mb": 967,
    },
    "NbAiLab/nb-whisper-large-verbatim": {
        "name": "NB-Whisper Large Verbatim",
        "note": "Norwegian, every word said. No punctuation, long lines.",
        "download_mb": 6174,
    },
    "KBLab/kb-whisper-large": {
        "name": "KB-Whisper Large",
        "note": "Swedish, from the National Library of Sweden.",
        "download_mb": 3220,
    },
}
UNFINISHED = "ordrett.json"  # in a download folder, says which model it is so it can be continued
MADE_FOR = {
    "ctranslate2": "faster-whisper",
    "whisperkit": "WhisperKit",
    "transformers.js": "ONNX",
    "onnx": "ONNX",
    "mlx": "MLX",
}

_RENAMES = [
    (r"^model\.", ""),
    (r"\.layers\.", ".blocks."),
    (r"\.self_attn_layer_norm\.", ".attn_ln."),
    (r"\.encoder_attn_layer_norm\.", ".cross_attn_ln."),
    (r"\.self_attn\.", ".attn."),
    (r"\.encoder_attn\.", ".cross_attn."),
    (r"\.q_proj\.", ".query."),
    (r"\.k_proj\.", ".key."),
    (r"\.v_proj\.", ".value."),
    (r"\.out_proj\.", ".out."),
    (r"\.fc1\.", ".mlp1."),
    (r"\.fc2\.", ".mlp2."),
    (r"\.final_layer_norm\.", ".mlp_ln."),
    (r"^encoder\.layer_norm\.", "encoder.ln_post."),
    (r"^decoder\.layer_norm\.", "decoder.ln."),
    (r"^decoder\.embed_tokens\.", "decoder.token_embedding."),
    (r"^decoder\.embed_positions\.weight$", "decoder.positional_embedding"),
]
# Encoder positions are fixed sinusoids and proj_out is tied to the token embedding.
_SKIP = {"model.encoder.embed_positions.weight", "proj_out.weight"}


def rename(key: str) -> str:
    for pattern, new in _RENAMES:
        key = re.sub(pattern, new, key)
    return key


def weight_files(names: Iterable[str]) -> list[str]:
    """The files with the model's weights.

    Some models lie beside a second copy in another precision, such as model.fp32-00001-of-00002.
    """
    names = set(names)
    if "model.safetensors" in names:
        return ["model.safetensors"]
    parts = sorted(n for n in names if re.fullmatch(r"model-\d+-of-\d+\.safetensors", n))
    return parts if parts and len(parts) == int(parts[0].split("-of-")[1].split(".")[0]) else []


def _config(folder: Path) -> dict[str, Any]:
    try:
        cfg = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    if not isinstance(cfg, dict) or not _is_whisper(cfg):
        raise OrdrettError("This is not a Whisper model in Hugging Face format.")
    return cfg


def _is_whisper(cfg: dict[str, Any]) -> bool:
    kinds = cfg.get("architectures") or ["WhisperForConditionalGeneration"]
    return cfg.get("model_type") == "whisper" and "WhisperForConditionalGeneration" in kinds


def convert(source: Path, target: Path) -> None:
    import mlx.core as mx

    cfg = _config(source)
    shards = [source / name for name in weight_files(f.name for f in source.iterdir())]
    if not shards:
        raise OrdrettError("No model.safetensors was found in the model.")
    weights: dict[str, mx.array] = {}
    for shard in shards:
        for key, value in cast(dict[str, mx.array], mx.load(str(shard))).items():
            if key in _SKIP:
                continue
            if re.search(r"conv[12]\.weight$", key):
                value = value.transpose(0, 2, 1)
            weights[rename(key)] = value.astype(mx.float16)
    gen = source / "generation_config.json"
    heads = (json.loads(gen.read_text(encoding="utf-8")) if gen.exists() else {}).get("alignment_heads")
    if heads:  # used for word timestamps
        weights["alignment_heads"] = mx.array(heads)
    target.mkdir(parents=True, exist_ok=True)
    mx.save_safetensors(str(target / "weights.safetensors"), weights)
    (target / "config.json").write_text(
        json.dumps(
            {
                "n_mels": cfg["num_mel_bins"],
                "n_audio_ctx": cfg["max_source_positions"],
                "n_audio_state": cfg["d_model"],
                "n_audio_head": cfg["encoder_attention_heads"],
                "n_audio_layer": cfg["encoder_layers"],
                "n_vocab": cfg["vocab_size"],
                "n_text_ctx": cfg["max_target_positions"],
                "n_text_state": cfg["d_model"],
                "n_text_head": cfg["decoder_attention_heads"],
                "n_text_layer": cfg["decoder_layers"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def _read(file: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(file.read_text(encoding="utf-8"))
    return data


def catalog() -> list[dict[str, Any]]:
    """The defaults, the models that were added, and downloads of others that were not finished."""
    items = {k: {**v, "default": True} for k, v in DEFAULTS.items()}
    for meta in sorted(MODELS.glob("[!.]*/model.json")):
        items.setdefault(meta.parent.name, _read(meta))
    for meta in sorted(MODELS.glob(f".*.download/{UNFINISHED}")):
        items.setdefault(meta.parent.name[1 : -len(".download")], {**_read(meta), "unfinished": True})
    return [{"id": k, **v, "installed": (MODELS / k / "model.json").exists()} for k, v in items.items()]


def recommended() -> list[dict[str, Any]]:
    have = {m["repo"] for m in catalog()}
    return [{"repo": repo, **info, "added": repo in have} for repo, info in RECOMMENDED.items()]


def path(model_id: str) -> Path:
    if model_id not in {m["id"] for m in catalog()}:
        raise OrdrettError(f"Unknown model: {model_id}. Run: ordrett models")
    folder = MODELS / model_id
    if not (folder / "model.json").exists():
        raise OrdrettError(f"{model_id} is not downloaded yet. Run: ordrett models download {model_id}")
    return folder


def _install(model_id: str, info: dict[str, Any], source: Path) -> None:
    """Convert into a side folder and swap in, so a model is either complete or absent."""
    partial = MODELS / f".{model_id}.partial"
    shutil.rmtree(partial, ignore_errors=True)
    try:
        convert(source, partial)
        (partial / "model.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        partial.rename(MODELS / model_id)
    finally:
        shutil.rmtree(partial, ignore_errors=True)


def _repo(source: str) -> str:
    """The Hugging Face name in a name or a link."""
    text = re.sub(r"^(https?://)?(www\.)?(huggingface\.co|hf\.co)/", "", source.strip())
    found = re.match(r"([\w.-]+/[\w.-]+)(?:[/?#].*)?$", text)
    linked = text != source.strip()
    if not found or (not linked and found[1] != text):
        raise OrdrettError("Give a folder, or a Hugging Face repo such as NbAiLab/nb-whisper-medium.")
    return found[1]


def _look_up(repo: str, revision: str | None = None) -> Any:
    """What Hugging Face says about a model, when it is one that can be used."""
    from huggingface_hub import HfApi
    from huggingface_hub.errors import GatedRepoError, RepositoryNotFoundError

    try:
        info = HfApi().model_info(repo, revision=revision, files_metadata=True, timeout=20)
    except GatedRepoError as e:
        raise OrdrettError(f"{repo} needs a Hugging Face account, so it cannot be used.") from e
    except RepositoryNotFoundError as e:
        raise OrdrettError(f"{repo} was not found on Hugging Face.") from e
    except Exception as e:  # the kinds depend on the network library underneath
        raise OrdrettError("Hugging Face could not be reached. Check the connection and try again.") from e
    if info.gated:
        raise OrdrettError(f"{repo} needs a Hugging Face account, so it cannot be used.")
    made_for = MADE_FOR.get(info.library_name or "")
    if made_for:
        raise OrdrettError(
            f"{repo} is made for {made_for}, so it cannot be used. Look for the original model."
        )
    if not _is_whisper(info.config or {}):
        raise OrdrettError(f"{repo} is not a Whisper model in Hugging Face format.")
    if not weight_files(s.rfilename for s in info.siblings or []):
        raise OrdrettError(f"{repo} has no safetensors weights, so it cannot be used.")
    return info


def _download_size(info: Any) -> int:
    wanted = weight_files(s.rfilename for s in info.siblings or [])
    return sum(s.size or 0 for s in info.siblings or [] if s.rfilename in wanted)


def _disk_size(info: Any) -> int:
    """The finished model, which is saved with 16 bits per number."""
    return info.safetensors.total * 2 if info.safetensors else _download_size(info)


def _free() -> int:
    folder = MODELS
    while not folder.exists():
        folder = folder.parent
    return shutil.disk_usage(folder).free


def _licence(card: Any) -> str:
    name = (card or {}).get("license") or ""
    if name == "other":
        name = (card or {}).get("license_name") or name
    return {"apache-2.0": "Apache 2.0", "mit": "MIT"}.get(name, name) if isinstance(name, str) else ""


def _name(source: str, owner: str) -> str:
    """A free id for a new model. Two publishers may use the same name."""
    taken = {m["id"]: m["repo"] for m in catalog()}
    if source in taken.values():
        raise OrdrettError(f"{source.split('/')[-1]} is already in the list.")
    last = Path(source).name
    for name in (last, f"{owner}-{last}"):
        model_id = re.sub(r"[^a-z0-9._-]+", "-", name.lower()).strip("-.")
        if model_id and model_id not in taken and not (MODELS / model_id).exists():
            return model_id
    raise OrdrettError(f"A model called {last} already exists.")


def check(source: str) -> dict[str, Any]:
    """Everything to know about a model before it is added. Refuses one that cannot be used."""
    local = Path(source).expanduser()
    if local.is_dir():
        local = local.resolve()
        _config(local)
        files = weight_files(f.name for f in local.iterdir())
        if not files:
            raise OrdrettError("No model.safetensors was found in the model.")
        _name(str(local), local.parent.name)
        disk = sum((local / name).stat().st_size for name in files)  # at most: weights are never made larger
        return {
            "source": str(local),
            "name": local.name,
            "download_mb": 0,
            "disk_mb": round(disk / 1e6),
            "fits": disk < _free(),
        }
    repo = _repo(source)
    info = _look_up(repo)
    repo = info.id  # with the capitals Hugging Face uses
    _name(repo, repo.split("/")[0])
    size, disk = _download_size(info), _disk_size(info)
    return {
        "source": repo,
        "name": RECOMMENDED.get(repo, {}).get("name") or repo.split("/")[1],
        "publisher": repo.split("/")[0],
        "license": _licence(info.card_data),
        "download_mb": round(size / 1e6),
        "disk_mb": round(disk / 1e6),
        "fits": size + disk < _free(),
    }


def _fetch(repo: str, info: Any, folder: Path, progress: Progress) -> None:
    from huggingface_hub import snapshot_download

    wanted, total = weight_files(s.rfilename for s in info.siblings or []), _download_size(info)
    done = threading.Event()

    def here() -> int:
        return sum(f.stat().st_blocks * 512 for f in folder.rglob("*") if f.is_file())

    if total + _disk_size(info) - here() > _free():
        raise OrdrettError(
            f"There is not enough free space. It takes {(total + _disk_size(info)) / 1e9:.1f} GB while it is "
            "downloaded and converted."
        )

    def watch() -> None:
        while not done.wait(0.5):
            try:
                progress(min(here() / total, 0.99))
            except FileNotFoundError:
                continue  # a file was renamed when it was complete

    threading.Thread(target=watch, daemon=True).start()
    try:
        snapshot_download(
            repo,
            revision=info.sha,
            local_dir=folder,
            allow_patterns=["config.json", "generation_config.json", *wanted],
        )
    except Exception as e:
        raise OrdrettError("The download stopped. Try again to continue where it was.") from e
    finally:
        done.set()


def _get(model_id: str, meta: dict[str, Any], progress: Progress) -> None:
    """Download and convert. The download is kept on failure, so a retry resumes."""
    raw = MODELS / f".{model_id}.download"
    info = _look_up(meta["repo"], meta.get("revision"))
    if model_id not in DEFAULTS:
        meta = {**meta, "revision": info.sha, "download_mb": round(_download_size(info) / 1e6)}
        raw.mkdir(parents=True, exist_ok=True)
        (raw / UNFINISHED).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    _fetch(meta["repo"], info, raw, progress)
    _install(model_id, meta, raw)
    shutil.rmtree(raw, ignore_errors=True)


def download(model_id: str, progress: Progress = lambda f: None) -> None:
    """Download a default model, or continue the download of an added one."""
    if (MODELS / model_id / "model.json").exists() and model_id in {m["id"] for m in catalog()}:
        return
    unfinished = {m["id"]: m for m in catalog() if m.get("unfinished")}
    if model_id in DEFAULTS:
        meta = DEFAULTS[model_id]
    elif model_id in unfinished:
        meta = _read(MODELS / f".{model_id}.download" / UNFINISHED)
    else:
        raise OrdrettError(
            f"Unknown model: {model_id}. Use: ordrett models add <Hugging Face repo or folder>"
        )
    _get(model_id, meta, progress)


def add(source: str, progress: Progress = lambda f: None) -> str:
    """Add a local model folder, or a Hugging Face repo by name or link."""
    local = Path(source).expanduser()
    if local.is_dir():
        local = local.resolve()
        model_id = _name(str(local), local.parent.name)
        _install(model_id, {"name": local.name, "repo": str(local), "note": "Added from a folder"}, local)
        return model_id
    repo = _look_up(_repo(source)).id
    for m in catalog():
        if m["repo"] == repo and m.get("unfinished"):
            download(m["id"], progress)
            return str(m["id"])
    model_id = _name(repo, repo.split("/")[0])
    known = RECOMMENDED.get(repo, {"name": repo.split("/")[1], "note": f"From {repo.split('/')[0]}"})
    _get(model_id, {**known, "repo": repo}, progress)
    return model_id


def remove(model_id: str) -> None:
    """Delete an added model, or an unfinished download. A folder it was added from is not touched."""
    if model_id in DEFAULTS or model_id not in {m["id"] for m in catalog()}:
        raise OrdrettError("Only models you have added can be removed.")
    folder = MODELS / model_id
    if folder.exists():
        gone = MODELS / f".{model_id}.removed"  # renamed first, so it is never listed half deleted
        shutil.rmtree(gone, ignore_errors=True)
        folder.rename(gone)
        shutil.rmtree(gone, ignore_errors=True)
    shutil.rmtree(MODELS / f".{model_id}.download", ignore_errors=True)
