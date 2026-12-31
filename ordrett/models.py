"""Whisper models: the two defaults, plus any Hugging Face Whisper model or local folder.

Original weights are downloaded and converted to MLX here, so any repo in the standard
Hugging Face Whisper format works without someone having published an MLX version.
"""

import json
import re
import shutil
import threading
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
FILES = ["config.json", "generation_config.json", "model*.safetensors", "model.safetensors.index.json"]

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


def convert(source: Path, target: Path) -> None:
    import mlx.core as mx

    cfg = json.loads((source / "config.json").read_text(encoding="utf-8"))
    if cfg.get("model_type") != "whisper":
        raise OrdrettError("This is not a Whisper model in Hugging Face format.")
    shards = sorted(source.glob("model*.safetensors"))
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


def catalog() -> list[dict[str, Any]]:
    items = {k: dict[str, Any](v) for k, v in DEFAULTS.items()}
    for meta in sorted(MODELS.glob("*/model.json")):
        items.setdefault(meta.parent.name, json.loads(meta.read_text(encoding="utf-8")))
    return [{"id": k, **v, "installed": (MODELS / k / "model.json").exists()} for k, v in items.items()]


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


def _fetch(repo: str, revision: str | None, folder: Path, progress: Progress) -> str | None:
    from huggingface_hub import HfApi, snapshot_download

    info = HfApi().model_info(repo, revision=revision, files_metadata=True)
    total = sum(
        s.size or 0 for s in info.siblings or [] if re.fullmatch(r"model.*\.safetensors", s.rfilename)
    )
    if not total:
        raise OrdrettError(f"{repo} has no safetensors weights, so it cannot be used.")
    done = threading.Event()

    def watch() -> None:
        while not done.wait(0.5):
            size = sum(f.stat().st_blocks * 512 for f in folder.rglob("*") if f.is_file())
            progress(min(size / total, 0.99))

    threading.Thread(target=watch, daemon=True).start()
    try:
        snapshot_download(repo, revision=info.sha, local_dir=folder, allow_patterns=FILES)
    finally:
        done.set()
    return info.sha


def download(model_id: str, progress: Progress = lambda f: None) -> None:
    if model_id not in DEFAULTS:
        raise OrdrettError(
            f"Unknown model: {model_id}. Use: ordrett models add <Hugging Face repo or folder>"
        )
    if (MODELS / model_id / "model.json").exists():
        return
    info = DEFAULTS[model_id]
    raw = MODELS / f".{model_id}.download"  # kept on failure so a retry resumes
    _fetch(info["repo"], info["revision"], raw, progress)
    _install(model_id, info, raw)
    shutil.rmtree(raw, ignore_errors=True)


def add(source: str, progress: Progress = lambda f: None) -> str:
    """Add a local model folder or a Hugging Face repo such as NbAiLab/nb-whisper-medium."""
    local = Path(source).expanduser()
    is_local = local.is_dir()
    model_id = re.sub(
        r"[^a-z0-9._-]+", "-", (local.resolve().name if is_local else source.split("/")[-1]).lower()
    ).strip("-.")
    if not model_id or model_id in DEFAULTS or (MODELS / model_id).exists():
        raise OrdrettError(f"A model called {model_id or source} already exists.")
    if is_local:
        _install(
            model_id,
            {"name": local.resolve().name, "repo": str(local.resolve()), "note": "Added from a folder"},
            local,
        )
        return model_id
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", source):
        raise OrdrettError("Give a folder, or a Hugging Face repo such as NbAiLab/nb-whisper-medium.")
    raw = MODELS / f".{model_id}.download"
    sha = _fetch(source, None, raw, progress)
    _install(
        model_id, {"name": model_id, "repo": source, "revision": sha, "note": "Added from Hugging Face"}, raw
    )
    shutil.rmtree(raw, ignore_errors=True)
    return model_id
