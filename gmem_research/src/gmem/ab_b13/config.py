"""Strict configuration and the run's directory layout."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from gmem.ab_b13.util import Hold, git

ROLE_KEY = {"ar": "qwen", "illada": "illada"}


class ConfigError(Hold):
    def __init__(self, message: str):
        super().__init__("HOLD_CONFIG", message)


class _Unique(yaml.SafeLoader):
    pass


def _mapping(loader, node, deep=False):
    keys = [loader.construct_object(k, deep=deep) for k, _ in node.value]
    if len(keys) != len(set(keys)):
        raise ConfigError(f"duplicate key: {keys}")
    return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)


_Unique.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)

REGISTERED = {
    "protocol": "B13_FRESH_ONLY", "execution_profile": "SHARED_GPU_AUTO_V1", "run": "ab_maskfix_b13",
    "parent_run": "ab_maskfix_12", "base_commit": "2c95bb01a20c1577d9741aa9e0b492ce25a37bfe",
    "fresh_training": ["ar", "illada"], "prediction_arms": ["AR", "FIX-J", "FIX-S"],
    "score_pairs": [["FIX-J", "AR"], ["FIX-J", "FIX-S"]], "historical_predictions": False, "formal": False,
    "seed": 42, "device": "cuda:0",
    "scheduler": {
        "mode": "auto", "allow_shared_gpu": True, "max_workers": 2, "preferred_physical_index": {"illada": 0, "ar": 1},
        "single_gpu_order": {"train": ["illada", "ar"], "infer": ["FIX-J", "AR"]}, "resource_poll_seconds": 30,
    },
    "models": {"ar": "Qwen2.5-7B-Instruct", "illada": "iLLaDA-8B-Instruct"},
    "placements": {"train": "fit", "eval": "inner_dev"}, "input_review": False,
    "assumption": {"S_assumed": "YES_EXPLORATORY_ONLY", "S_cert": "NOT_REVIEWED"},
    "common_arms": ["ar_v3", "illada_v3"], "schema": "value_label_time_scope", "task": "T2", "view": "H",
    "canvas": {"context": 8192, "max_slots": 6, "full": 640, "plan": 96, "fill": 96},
    "noise": {"serial_p": 0.25, "full_mask_p": 0.25, "mask_floor": 0.05, "tail_weight": 0.05, "tail_cap": 0.20},
    "training": {
        "lora_r": 16, "lora_alpha": 32, "lora_dropout": 0.05,
        "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        "dtype": "bfloat16", "optimizer": "adamw", "lr": 0.00005, "betas": [0.9, 0.999], "eps": 1.0e-8,
        "weight_decay": 0.01, "grad_clip": 1.0, "epochs": 3, "micro_batch_size": 1, "grad_accum_single": 16,
        "warmup_ratio": 0.05, "gradient_checkpointing": True, "scheduler": "cosine",
    },
    "decode": {"steps": 64, "temperature": 0, "cfg_scale": 0, "batch_size": 1, "retry": 0},
    "review": {
        "protocol": "ab-output-ai-v11", "primary": "grok_cursor_ask", "secondary": "gemini_web", "arbiter": "chatgpt_web",
        "transport": "file", "allow_model_api": False, "human_signed": False, "max_format_repair": 1,
        "double_review_sources": 16, "challenge_sources": 2, "chunk_sources": 4, "max_input_qwen_tokens": 24000,
        "max_output_tokens_per_packet": 8192, "max_sessions_b": 64, "max_sessions_cal": 6,
    },
    "telemetry": {"field": "gpu_wall_seconds", "elapsed_field": "gpu_elapsed_seconds", "heartbeat_seconds": 10},
    "bootstrap": {"seed": 2701, "replicates": 10000},
}


def strict_equal(value, expected, where="config") -> None:
    if type(value) is not type(expected):
        raise ConfigError(f"{where}: type {type(value).__name__} != {type(expected).__name__}")
    if isinstance(expected, dict):
        if set(value) != set(expected):
            raise ConfigError(f"{where}: unknown {sorted(set(value) - set(expected))} missing {sorted(set(expected) - set(value))}")
        for key in expected:
            strict_equal(value[key], expected[key], f"{where}.{key}")
    elif isinstance(expected, list):
        if len(value) != len(expected):
            raise ConfigError(f"{where}: length differs")
        for i, (a, b) in enumerate(zip(value, expected)):
            strict_equal(a, b, f"{where}[{i}]")
    elif value != expected:
        raise ConfigError(f"{where}: {value!r} != registered {expected!r}")


def parse_config(text: str) -> dict:
    data = yaml.load(text, Loader=_Unique)
    strict_equal(data, REGISTERED)
    return data


@dataclass
class Context:
    """All paths of one run. Tests point every root at a temporary directory."""

    cfg: dict
    root: Path
    package: Path
    out: Path
    data: Path
    aout: Path
    adata: Path
    paths: dict = field(default_factory=dict)
    cfg_path: Path | None = None

    def model_dir(self, role: str) -> Path:
        return Path(self.paths[ROLE_KEY[role]])

    @property
    def vendor(self) -> Path:
        return Path(self.paths["vendor"])

    @property
    def split_lock(self) -> Path:
        return self.package / self.paths["split_lock"]

    def lock(self, name: str) -> Path:
        return self.out / "locks" / f"{name}.json"


def load_context(config_path, data_root) -> Context:
    config_path = Path(config_path).resolve()
    cfg = parse_config(config_path.read_text(encoding="utf-8"))
    package = config_path.parents[2]
    root = Path(git(package, "rev-parse", "--show-toplevel")).resolve()
    if package != root / "gmem_research":
        raise ConfigError("config must live under <root>/gmem_research/configs/ab")
    original = yaml.safe_load((package / "configs" / "v3" / "h_exploratory.yaml").read_text(encoding="utf-8"))["paths"]
    paths = {}
    for key in ("qwen", "illada", "vendor", "split_lock"):
        value = original[key]
        if key != "split_lock":
            # Relocate absolute paths from the original machine layout onto this checkout.
            value = str(root / Path(value).relative_to(original["project_root"]))
        paths[key] = value
    art = root / "experiment_artifacts"
    data = art / cfg["run"]
    if Path(data_root).resolve() != data or data.is_symlink():
        raise ConfigError(f"--data-root must resolve to {data}")
    return Context(
        cfg=cfg, root=root, package=package, out=package / "runs" / cfg["run"], data=data,
        aout=package / "runs" / cfg["parent_run"], adata=art / cfg["parent_run"], paths=paths, cfg_path=config_path,
    )
