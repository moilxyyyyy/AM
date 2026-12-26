"""Strict loader for the A/B protocol file. Unknown or duplicated keys are errors."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from gmem.ab.provenance import git
from gmem.experiment.private_root import ARTIFACTS_DIR, map_legacy_path

PROTOCOL = "gmem-ab-maskfix-ai-v12"
RUN = "ab_maskfix_12"
BASE_COMMIT = "093778fa565b99d3c44a0d8d14fcee567af55a5e"
HISTORIC_RUN = "v3_h_exploratory_01"
SOURCE_KEYS = ("dev_t2_input", "dev_t2_reference", "split_lock", "privileged_predictions")
EXPECTED_SOURCE_HASHES = {
    "dev_t2_input": "552373af949e6799143c35f8ed3720dbe640ef8da1d34a5d8104df3e80b89d5a",
    "dev_t2_reference": "7715db9e88b5e02291c142cb11a22b1f2d41ca72fad5d295b28abb5c2c5238c9",
    "split_lock": "edfd4d15b5316ec0275739dd36cb0ba5770180ecc030b78d784f813279b98c09",
    "privileged_predictions": "d97940a46122b8e8ed7591e0fbf9c241e136e9f077746ace8899c51248f1ddf6",
}
TRAIN_KEYS_FROM_ORIGINAL = (
    "lora_r", "lora_alpha", "lora_dropout", "target_modules", "dtype", "optimizer", "lr", "betas", "eps",
    "weight_decay", "grad_clip", "epochs", "micro_batch_size", "grad_accum_single", "warmup_ratio",
    "gradient_checkpointing", "scheduler",
)


FROZEN_BLOCKS = {
    "device": "cuda:0",
    "models": {"ar": "Qwen2.5-7B-Instruct", "illada": "iLLaDA-8B-Instruct"},
    "placements": {"train": "fit", "eval": "inner_dev"},
    "assumption": {"S_assumed": "YES_EXPLORATORY_ONLY", "S_cert": "NOT_REVIEWED"},
    "common_arms": ["ar_v3", "illada_v3"],
    "canvas": {"context": 8192, "max_slots": 6, "full": 640, "plan": 96, "fill": 96},
    "noise": {"serial_p": 0.25, "full_mask_p": 0.25, "mask_floor": 0.05, "tail_weight": 0.05, "tail_cap": 0.20},
    "decode": {"steps": 64, "temperature": 0, "cfg_scale": 0, "batch_size": 1, "retry": 0},
    "review": {
        "protocol": "ab-output-ai-v11", "primary": "grok_cursor_ask", "secondary": "gemini_web", "arbiter": "chatgpt_web",
        "transport": "file", "allow_model_api": False, "human_signed": False, "max_format_repair": 1,
        "double_review_sources": 16, "challenge_sources": 2, "chunk_sources": 4, "max_input_qwen_tokens": 24000,
        "max_output_tokens_per_packet": 8192, "max_sessions_per_phase": 64, "max_sessions_cal": 6,
    },
    "budget": {"gpu_wall_seconds": 14400, "exit_reserve": 120, "b0_max": 1200, "b1_max": 6600},
}


class ConfigError(ValueError):
    pass


class _UniqueLoader(yaml.SafeLoader):
    pass


def _unique_mapping(loader, node, deep=False):
    keys = [loader.construct_object(key, deep=deep) for key, _ in node.value]
    if len(keys) != len(set(keys)):
        raise ConfigError(f"duplicate key in mapping: {keys}")
    return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)


_UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)
# YAML 1.1 reads "1.0e-8" as float but "5e-5" as str; keep the stricter default resolver.


# Schema: nested dict of types. A tuple of types means any of them; [t] means list of t.
NUM = float
SCHEMA = {
    "protocol": str, "run": str, "base_commit": str, "historic_run": str,
    "source_hashes": {key: str for key in SOURCE_KEYS},
    "formal": bool, "seed": int, "device": str,
    "models": {"ar": str, "illada": str},
    "placements": {"train": str, "eval": str},
    "input_review": bool,
    "assumption": {"S_assumed": str, "S_cert": str},
    "common_arms": [str], "schema": str, "task": str, "view": str,
    "canvas": {"context": int, "max_slots": int, "full": int, "plan": int, "fill": int},
    "noise": {"serial_p": NUM, "full_mask_p": NUM, "mask_floor": NUM, "tail_weight": NUM, "tail_cap": NUM},
    "training": {
        "lora_r": int, "lora_alpha": int, "lora_dropout": NUM, "target_modules": [str], "dtype": str,
        "optimizer": str, "lr": NUM, "betas": [NUM], "eps": NUM, "weight_decay": NUM, "grad_clip": NUM,
        "epochs": int, "micro_batch_size": int, "grad_accum_single": int, "warmup_ratio": NUM,
        "gradient_checkpointing": bool, "scheduler": str,
    },
    "decode": {"steps": int, "temperature": int, "cfg_scale": int, "batch_size": int, "retry": int},
    "review": {
        "protocol": str, "primary": str, "secondary": str, "arbiter": str, "transport": str,
        "allow_model_api": bool, "human_signed": bool, "max_format_repair": int, "double_review_sources": int,
        "challenge_sources": int, "chunk_sources": int, "max_input_qwen_tokens": int,
        "max_output_tokens_per_packet": int, "max_sessions_per_phase": int, "max_sessions_cal": int,
    },
    "budget": {"gpu_wall_seconds": int, "exit_reserve": int, "b0_max": int, "b1_max": int},
}


def check_types(value, spec, where="config") -> None:
    if isinstance(spec, dict):
        if not isinstance(value, dict):
            raise ConfigError(f"{where} must be a mapping")
        extra, missing = set(value) - set(spec), set(spec) - set(value)
        if extra or missing:
            raise ConfigError(f"{where}: unknown keys {sorted(extra)}, missing keys {sorted(missing)}")
        for key, sub in spec.items():
            check_types(value[key], sub, f"{where}.{key}")
    elif isinstance(spec, list):
        if not isinstance(value, list):
            raise ConfigError(f"{where} must be a list")
        for index, item in enumerate(value):
            check_types(item, spec[0], f"{where}[{index}]")
    else:
        if type(value) is not spec:
            raise ConfigError(f"{where} must be {spec.__name__}, got {type(value).__name__}")


def parse_config(text: str) -> dict:
    data = yaml.load(text, Loader=_UniqueLoader)
    check_types(data, SCHEMA)
    hashes = data["source_hashes"]
    for key, digest in hashes.items():
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ConfigError(f"source_hashes.{key} is not a 64-digit lowercase hex digest")
    if hashes != EXPECTED_SOURCE_HASHES:
        raise ConfigError("source_hashes differ from the four registered roles and digests")
    fixed = {"protocol": PROTOCOL, "run": RUN, "base_commit": BASE_COMMIT, "historic_run": HISTORIC_RUN,
             "schema": "value_label_time_scope", "task": "T2", "view": "H", "seed": 42}
    for key, expected in fixed.items():
        if data[key] != expected:
            raise ConfigError(f"{key} must be {expected!r}")
    for key, expected in FROZEN_BLOCKS.items():
        if data[key] != expected:
            raise ConfigError(f"{key} differs from the registered protocol values")
    if data["formal"] or data["input_review"]:
        raise ConfigError("formal and input_review must stay false")
    return data


@dataclass
class Context:
    cfg: dict
    cfg_path: Path
    original: dict
    original_path: Path
    root: Path
    package: Path
    art: Path
    raw: Path
    data: Path
    out: Path
    old: Path

    @property
    def vendor(self) -> Path:
        return Path(self.original["paths"]["vendor"])

    def model_dir(self, key: str) -> Path:
        return Path(self.original["paths"][{"ar": "qwen", "illada": "illada"}[key]])


def load_context(config_path: str | Path, data_root: str | Path) -> Context:
    config_path = Path(config_path).resolve()
    cfg = parse_config(config_path.read_text(encoding="utf-8"))
    package = config_path.parents[2]
    root = Path(git(package, "rev-parse", "--show-toplevel")).resolve()
    if package != root / "gmem_research":
        raise ConfigError("config must live under <root>/gmem_research/configs/ab")
    original_path = package / "configs" / "v3" / "h_exploratory.yaml"
    original = yaml.safe_load(original_path.read_text(encoding="utf-8"))
    paths = original["paths"]
    # Old prefixes are mapped on directory boundaries; both keys must agree.
    art = root / ARTIFACTS_DIR
    for key in ("experiment_artifacts_root", "private_reviews_root"):
        if key in paths and map_legacy_path(Path(paths[key]), root) != art:
            raise ConfigError(f"paths.{key} does not resolve to {art}")
    if Path(paths["project_root"]).resolve() != root or Path(paths["package_root"]).resolve() != package:
        raise ConfigError("original config paths do not match this checkout")
    training = original["training"]
    for key in TRAIN_KEYS_FROM_ORIGINAL:
        if training[key] != cfg["training"][key] or type(training[key]) is not type(cfg["training"][key]):
            raise ConfigError(f"training.{key} differs from the original H-only config")
    for key, value in cfg["noise"].items():
        if training[key] != value:
            raise ConfigError(f"noise.{key} differs from the original training value")
    for key, digest_key in (("qwen", "ar"), ("illada", "illada")):
        if Path(paths[key]).name != cfg["models"][digest_key]:
            raise ConfigError(f"model directory for {digest_key} differs from the protocol")
    data = art / RUN
    if Path(data_root).resolve() != data:
        raise ConfigError(f"--data-root must resolve to {data}")
    return Context(
        cfg=cfg, cfg_path=config_path, original=original, original_path=original_path, root=root,
        package=package, art=art, raw=art / HISTORIC_RUN, data=data, out=package / "runs" / RUN,
        old=package / "runs" / HISTORIC_RUN,
    )
