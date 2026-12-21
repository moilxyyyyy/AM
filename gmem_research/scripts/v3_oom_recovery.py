"""8K LoRA training-load diagnosis and ordered OOM recovery. Not formal training."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import torch
import yaml

from gmem.experiment.align_oracle_v3 import model_source_sha
from gmem.experiment.e1_real_v3 import (
    W,
    fixed_plan,
    load_fit_sources,
    measure_fit_requests,
    training_canvas_ids,
)
from gmem.experiment.private_root import require_private_root
from gmem.experiment.train_load_v3 import (
    CHUNK_SIZE,
    build_supervision,
    disable_cache,
    dtype_report,
    enable_checkpointing,
    enable_sdpa,
    model_fingerprint,
    run_training_step,
    tokenizer_sha,
    wrap_lora,
)
from gmem.models.adapters import Backend
from gmem.state.wire import dumps

STEPS = [
    "baseline_full_base",
    "micro_batch",
    "use_cache_false",
    "bf16",
    "gradient_checkpointing",
    "sdpa",
    "chunked_ce",
    "release_memory",
]


def resolve_run_dir(raw: str) -> Path:
    path = Path(raw)
    if path.is_absolute() or str(path).startswith("runs/"):
        return path
    return Path("runs") / raw


def ordinary(backend: Backend, token_id: int) -> bool:
    special = set(backend.tokenizer.all_special_ids or [])
    if backend.mask_id is not None:
        special.add(backend.mask_id)
    special.add(backend.eos_id)
    pad = backend.tokenizer.pad_token_id
    if isinstance(pad, int):
        special.add(pad)
    return token_id not in special


def placeholder_id(backend: Backend) -> int:
    for token in range(100, 500):
        if ordinary(backend, token):
            return token
    raise RuntimeError("no ordinary placeholder token")


def pick_8k(backend: Backend, config: dict) -> dict:
    sources, gold = load_fit_sources(config)
    measured = measure_fit_requests(backend.tokenizer, sources, gold, backend.mask_id)
    fill_id = placeholder_id(backend)
    by_uid = {row["uid"]: row for row in sources}
    candidates = []
    for row in measured:
        source = by_uid[row["uid"]]
        plan = fixed_plan(source, gold[source["uid"]])
        n_slots = min(6, max(1, plan["n"]))
        built = training_canvas_ids(backend.tokenizer, source, plan, n_slots, backend.mask_id, fill_id)
        if built["token_count"] <= 8192:
            candidates.append((abs(built["token_count"] - 8192), built["token_count"], source, plan, built, n_slots))
    if not candidates:
        raise RuntimeError("no real fit training canvas fits within 8192")
    candidates.sort(key=lambda item: (item[0], -item[1], item[2]["uid"]))
    _delta, _count, source, plan, built, n_slots = candidates[0]
    return {
        "uid": source["uid"],
        "group_key": source["group_key"],
        "plan": plan,
        "n_slots": n_slots,
        "ids": built["ids"],
        "slots": built["slots"],
        "token_count": built["token_count"],
        "input_sha256": built["input_sha256"],
        "filled_with_eos_or_pad": False,
        "view": built["view"],
    }


def gpu_info(device: str) -> dict:
    index = int(str(device).split(":")[-1]) if ":" in str(device) else 0
    props = torch.cuda.get_device_properties(index)
    return {
        "device": str(device),
        "name": props.name,
        "total_memory_mb": props.total_memory / 1024 / 1024,
        "allocated_mb": torch.cuda.memory_allocated(index) / 1024 / 1024,
        "reserved_mb": torch.cuda.memory_reserved(index) / 1024 / 1024,
    }


def baseline_full_base(backend: Backend, ids: list[int]) -> dict:
    tensor = torch.tensor(ids, dtype=torch.long, device=backend.device).unsqueeze(0)
    torch.cuda.reset_peak_memory_stats(backend.device)
    torch.cuda.synchronize(backend.device)
    started = time.perf_counter()
    oom = False
    finite = False
    loss_finite = False
    backwards = 0
    try:
        backend.model.train()
        for parameter in backend.model.parameters():
            parameter.requires_grad = True
        if backend.role == "dream":
            output = backend.model(input_ids=tensor, attention_mask=None)
        else:
            output = backend.model(input_ids=tensor, use_cache=False)
        logits = output.logits if hasattr(output, "logits") else output[0]
        loss = logits.float().pow(2).mean()
        loss.backward()
        backwards = 1
        finite = bool(torch.isfinite(logits.float()).all().item())
        loss_finite = bool(torch.isfinite(loss).item())
        backend.model.zero_grad(set_to_none=True)
    except torch.cuda.OutOfMemoryError:
        oom = True
        torch.cuda.empty_cache()
    torch.cuda.synchronize(backend.device)
    return {
        "scheme": "baseline_full_base",
        "oom": oom,
        "forward_ok": not oom and finite,
        "backward_ok": not oom and backwards == 1 and loss_finite,
        "finite_logits": finite,
        "loss_finite": loss_finite,
        "forwards": 0 if oom else 1,
        "backwards": backwards,
        "optimizer_steps": 0,
        "peak_allocated_mb": torch.cuda.max_memory_allocated(backend.device) / 1024 / 1024,
        "peak_reserved_mb": torch.cuda.max_memory_reserved(backend.device) / 1024 / 1024,
        "seconds": time.perf_counter() - started,
        "micro_batch": 1,
        "grad_accum": 16,
        "bf16": True,
        "gradient_checkpointing": False,
        "sdpa": None,
        "loss_type": "logits_pow2",
        "chunk_size": None,
        "use_cache": False,
        "technical_only": True,
        "note": "historical full-base diagnostic; not the formal LoRA training load",
    }


def lora_scheme(backend: Backend, sample: dict, scheme: str) -> dict:
    model = backend.model
    disable_cache(model)
    wrapped = wrap_lora(model)
    disable_cache(wrapped)
    ckpt = {"enabled": False}
    sdpa = {"applied": False}
    chunked = False
    selected = False
    if scheme in {"gradient_checkpointing", "sdpa", "chunked_ce", "release_memory"}:
        ckpt = enable_checkpointing(wrapped)
        if not ckpt.get("enabled"):
            raise RuntimeError(f"gradient checkpointing unsupported: {ckpt}")
    if scheme in {"sdpa", "chunked_ce", "release_memory"}:
        sdpa = enable_sdpa(wrapped)
    if scheme in {"chunked_ce", "release_memory"}:
        chunked = True
        selected = True
    supervision = build_supervision(sample["ids"], sample["slots"], backend.eos_id, W)
    backend.model = wrapped
    result = run_training_step(
        wrapped,
        sample["ids"],
        supervision,
        backend.role,
        chunked=chunked,
        selected_lm_head=selected,
        backward=True,
    )
    grads = result.get("grads") or {}
    recovered = (not result["oom"]) and result.get("loss_finite") and grads.get("finite") and grads.get("nonzero")
    return {
        "scheme": scheme,
        "oom": result["oom"],
        "forward_ok": (not result["oom"]) and result.get("finite_logits"),
        "backward_ok": bool(recovered),
        "recovered": bool(recovered),
        "finite_logits": result.get("finite_logits"),
        "loss_finite": result.get("loss_finite"),
        "loss": result.get("loss"),
        "grads": grads,
        "forwards": result.get("forwards"),
        "backwards": result.get("backwards"),
        "optimizer_steps": 0,
        "peak_allocated_mb": result.get("peak_allocated_mb"),
        "peak_reserved_mb": result.get("peak_reserved_mb"),
        "seconds": result.get("seconds"),
        "micro_batch": 1,
        "grad_accum": 16,
        "bf16": dtype_report(wrapped).get("bf16"),
        "dtype": dtype_report(wrapped),
        "gradient_checkpointing": bool(ckpt.get("enabled")),
        "checkpointing": ckpt,
        "sdpa": sdpa,
        "loss_type": result.get("loss_impl") or ("selected_lm_head" if selected else "full_ce"),
        "chunk_size": CHUNK_SIZE if chunked else None,
        "use_cache": False,
        "technical_only": True,
        "gold_used": False,
    }


def run_one(role: str, device: str, config: dict, run_dir: Path, scheme: str) -> dict:
    model_key = {"ar": "qwen", "illada": "illada", "dream": "dream"}[role]
    backend = Backend(role, config["paths"][model_key], device).load()
    sample = pick_8k(backend, config)
    private = require_private_root(config, run_dir.name, create=True)
    private_e1 = private / "e1"
    private_e1.mkdir(parents=True, exist_ok=True)
    raw_path = private_e1 / f"oom_{role}_{scheme}.json"
    raw_path.write_text(json.dumps({"role": role, "scheme": scheme, "ids": sample["ids"], "slots": sample["slots"]}, ensure_ascii=False), encoding="utf-8")
    started = time.perf_counter()
    if scheme == "baseline_full_base":
        payload = baseline_full_base(backend, sample["ids"])
    else:
        payload = lora_scheme(backend, sample, scheme)
    payload.update(
        {
            "role": role,
            "token_count": sample["token_count"],
            "input_sha256": sample["input_sha256"],
            "model_sha": model_source_sha(Path(backend.path), role),
            "model_fingerprint": model_fingerprint(Path(backend.path), role),
            "tokenizer_sha256": tokenizer_sha(backend.tokenizer),
            "gpu": gpu_info(device),
            "raw_trace_sha256": hashlib.sha256(raw_path.read_bytes()).hexdigest(),
            "seconds_total": time.perf_counter() - started,
            "filled_with_eos_or_pad": False,
        }
    )
    public = {key: value for key, value in payload.items() if key != "ids"}
    out = run_dir / "E1" / f"oom_{role}_{scheme}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(public, indent=2), encoding="utf-8")
    print(json.dumps({"role": role, "scheme": scheme, "oom": public.get("oom"), "backward_ok": public.get("backward_ok"), "peak_allocated_mb": public.get("peak_allocated_mb")}, indent=2))
    return public


def launch_scheme(role: str, device: str, config_path: str, run: str, scheme: str) -> dict:
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--role",
        role,
        "--device",
        device,
        "--config",
        config_path,
        "--run",
        run,
        "--scheme",
        scheme,
    ]
    env = os.environ.copy()
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    completed = subprocess.run(cmd, check=False, env=env)
    run_dir = resolve_run_dir(run)
    path = run_dir / "E1" / f"oom_{role}_{scheme}.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"role": role, "scheme": scheme, "oom": True, "backward_ok": False, "exit_code": completed.returncode, "missing_report": True}


def merge_reports(run_dir: Path) -> dict:
    models = {}
    for role in ("ar", "illada"):
        steps = []
        recovered = False
        last_fail = None
        for scheme in STEPS:
            path = run_dir / "E1" / f"oom_{role}_{scheme}.json"
            if not path.is_file():
                steps.append({"scheme": scheme, "missing": True})
                last_fail = scheme
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
            steps.append(
                {
                    "scheme": scheme,
                    "oom": payload.get("oom"),
                    "forward_ok": payload.get("forward_ok"),
                    "backward_ok": payload.get("backward_ok"),
                    "peak_allocated_mb": payload.get("peak_allocated_mb"),
                    "peak_reserved_mb": payload.get("peak_reserved_mb"),
                    "token_count": payload.get("token_count"),
                    "input_sha256": payload.get("input_sha256"),
                    "loss_type": payload.get("loss_type"),
                    "gradient_checkpointing": payload.get("gradient_checkpointing"),
                    "seconds": payload.get("seconds") or payload.get("seconds_total"),
                }
            )
            if scheme != "baseline_full_base" and payload.get("backward_ok"):
                recovered = True
            if scheme != "baseline_full_base" and not payload.get("backward_ok"):
                last_fail = scheme
        models[role] = {
            "recovered_8k": recovered,
            "last_failed_scheme": None if recovered else last_fail,
            "steps": steps,
        }
    report = {
        "technical_only": True,
        "recovery_exhausted": True,
        "models": models,
        "ok": all(models[role]["recovered_8k"] for role in ("ar", "illada")),
        "note": "8K LoRA technical load only; not formal smoke or training",
    }
    (run_dir / "E1" / "oom_recovery.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", choices=["ar", "illada", "dream"])
    parser.add_argument("--device", default="cuda:0")
    parser.add_argument("--config", default="configs/v3/base.yaml")
    parser.add_argument("--run", required=True)
    parser.add_argument("--scheme", choices=STEPS)
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    run_dir = resolve_run_dir(args.run)
    if args.all:
        # One GPU, one model at a time. Each scheme is a fresh process.
        for role, device in (("ar", args.device), ("illada", args.device)):
            for scheme in STEPS:
                launch_scheme(role, device, args.config, args.run, scheme)
        report = merge_reports(run_dir)
        print(json.dumps({"ok": report["ok"], "ar": report["models"]["ar"]["recovered_8k"], "illada": report["models"]["illada"]["recovered_8k"]}, indent=2))
        return 0
    if not args.role or not args.scheme:
        raise SystemExit("--role and --scheme are required unless --all is set")
    run_one(args.role, args.device, config, run_dir, args.scheme)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
