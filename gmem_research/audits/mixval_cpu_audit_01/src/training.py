"""Independent plan, noise, exposure, step and adapter checks."""

from __future__ import annotations

import hashlib
import math
import random
from pathlib import Path

import numpy as np
from safetensors import safe_open

from canvas import apply_noise, train_example
from findings import Findings, digest_obj, dumps, finite_number, read_json, read_jsonl, sha256_file

PLAN_SHA = "87ef75443b28cce3d1818ce93d463bf45454eb092e0bf678a99925f41a90be55"
PEFT_EXPECTED = {
    "TRI": "da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510",
    "VAL": "bf65b87ac0476005d9e381b9d6ae6a1fccf3d076bb4fca4d39c0e82f776444c1",
}


def lr_at(step: int) -> float:
    if step <= 9:
        return 5e-5 * step / 9
    return 5e-5 * (1.0 + math.cos(math.pi * (step - 9) / 165)) / 2.0


def drop_seed(epoch: int, index: int) -> int:
    blob = hashlib.sha256(f"fo1|42|{epoch}|{index}".encode("utf-8")).digest()
    return int.from_bytes(blob[:8], "big") % (2**63)


def row_rng(epoch: int, uid: str, mode: str) -> random.Random:
    blob = hashlib.sha256(f"42|{epoch}|{uid}|H|{mode}|0".encode("utf-8")).digest()
    return random.Random(int.from_bytes(blob[:8], "big"))


def rebuild_plan(train_rows: list[dict]) -> tuple[list[list], str]:
    plan = []
    lines = []
    for epoch in (0, 1, 2):
        order = list(range(926))
        random.Random(42 + epoch).shuffle(order)
        for cursor, index in enumerate(order):
            row = train_rows[index]
            denom = min(16, 926 - 16 * (cursor // 16))
            item = [58 * epoch + cursor // 16 + 1, epoch, cursor, index, denom, row["mode"], row["uid"], drop_seed(epoch, index)]
            plan.append(item)
            lines.append(dumps(item) + "\n")
    blob = "".join(lines).encode("utf-8")
    return plan, hashlib.sha256(blob).hexdigest()


def tensor_digest(named) -> str:
    digest = hashlib.sha256()
    for name, array in sorted(named, key=lambda kv: kv[0]):
        digest.update(name.encode("utf-8"))
        contig = np.ascontiguousarray(array)
        raw = contig.view(np.uint8).tobytes() if contig.ndim else contig.reshape(1).view(np.uint8).tobytes()
        digest.update(raw)
    return digest.hexdigest()


def load_adapter(adapter_dir: Path) -> dict:
    cfg = read_json(adapter_dir / "adapter_config.json")
    path = adapter_dir / "adapter_model.safetensors"
    tensors = []
    named = []
    finite = True
    dtypes = set()
    with safe_open(path, framework="np") as handle:
        for key in handle.keys():
            array = handle.get_tensor(key)
            named.append((key, array))
            dtypes.add(str(array.dtype))
            if not np.isfinite(array).all():
                finite = False
            tensors.append({"key": key, "shape": list(array.shape), "dtype": str(array.dtype), "sha256": hashlib.sha256(np.ascontiguousarray(array).view(np.uint8).tobytes()).hexdigest(), "n": int(array.size)})
    peft = tensor_digest(named)
    trainable_named = [(key.replace(".lora_A.weight", ".lora_A.default.weight").replace(".lora_B.weight", ".lora_B.default.weight"), array) for key, array in named]
    trainable = tensor_digest(trainable_named)
    return {
        "config": cfg,
        "n_tensors": len(named),
        "n_params": int(sum(item["n"] for item in tensors)),
        "peft_digest": peft,
        "trainable_sha256": trainable,
        "adapter_sha256": sha256_file(path),
        "finite": finite,
        "dtypes": sorted(dtypes),
        "tensors": tensors,
        "has_lora_a": all(any(key.endswith("lora_A.weight") and f".{mod}." in key for key, _ in named) for mod in ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")),
        "has_lora_b": all(any(key.endswith("lora_B.weight") and f".{mod}." in key for key, _ in named) for mod in ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")),
    }


def check_training(mirror, findings: Findings, tokenizer, sources_by_uid, train_rows, derived: dict) -> dict:
    plan, plan_sha = rebuild_plan(train_rows)
    derived["plan_sha256"] = plan_sha
    recorded = read_jsonl(mirror.plan_path) if mirror.plan_path.is_file() else []
    if plan_sha != PLAN_SHA:
        findings.add("PLAN_INDEX", "training", relative_path="D/panel/plan.jsonl", field="sha256", expected=PLAN_SHA, observed=plan_sha)
    if len(recorded) != 2778:
        findings.add("PLAN_INDEX", "training", relative_path="D/panel/plan.jsonl", field="n", expected=2778, observed=len(recorded), severity="ERROR")
    for line, (got, exp) in enumerate(zip(recorded, plan), start=1):
        if got != exp:
            rule = "PLAN_DENOM" if isinstance(got, list) and len(got) > 4 and got[4] != exp[4] else "PLAN_INDEX"
            findings.add(rule, "training", relative_path="D/panel/plan.jsonl", line=line, expected=exp, observed=got)
            break
    summary = {"arms": {}}
    canvas_cache = {}
    for arm in ("TRI", "VAL"):
        exp_path = mirror.train_path(arm, "exposures.jsonl")
        step_path = mirror.train_path(arm, "steps.jsonl")
        exposures, exp_err = (__import__("findings").try_jsonl(exp_path) if exp_path.is_file() else ([], "missing"))
        steps, step_err = (__import__("findings").try_jsonl(step_path) if step_path.is_file() else ([], "missing"))
        if exp_err:
            findings.add("EMPTY_EVIDENCE", "training", relative_path=f"D/train/{arm}/exposures.jsonl", expected=2778, observed=exp_err)
            summary["arms"][arm] = {"exposures": 0, "blocked": True}
            continue
        if step_err:
            findings.add("EMPTY_EVIDENCE", "training", relative_path=f"D/train/{arm}/steps.jsonl", expected=174, observed=step_err)
            steps = []
        findings.note_read(str(exp_path), "exposures", len(exposures), sha256_file(exp_path) if exp_path.is_file() else None)
        if len(exposures) != 2778 or any(not isinstance(row, dict) or not row for row in exposures):
            findings.add("EMPTY_EVIDENCE", "training", relative_path=f"D/train/{arm}/exposures.jsonl", expected=2778, observed=len(exposures) if exposures and exposures[0] else 0)
            summary["arms"][arm] = {"exposures": len(exposures), "blocked": True}
            continue
        if len(steps) != 174 or any(not isinstance(row, dict) or "step" not in row for row in steps):
            findings.add("EMPTY_EVIDENCE", "training", relative_path=f"D/train/{arm}/steps.jsonl", expected=174, observed=len(steps))
        active_sum = 0
        serial_fill = 0
        forced_plan = 0
        forced_fill = 0
        fallback_rows = []
        checks = []
        for line, (plan_row, rec) in enumerate(zip(plan, exposures), start=1):
            step, epoch, cursor, index, denom, mode, uid, seed = plan_row
            row = train_rows[index]
            source = sources_by_uid[uid]
            cache_key = (arm, index)
            if cache_key not in canvas_cache:
                canvas_cache[cache_key] = train_example(tokenizer, source, row, arm, mirror.mix_prompts, mirror.v3_prompts)
            example = canvas_cache[cache_key]
            noisy = apply_noise(example, row_rng(epoch, uid, mode))
            expect = {
                "step": step,
                "e": epoch,
                "o": cursor,
                "i": index,
                "denom": denom,
                "mode": mode,
                "uid": uid,
                "drop_seed": seed,
                "serial": noisy["serial"],
                "current_slot": noisy["current_slot"],
                "forced_full": noisy["forced_full"],
                "n_active": noisy["n_active"],
                "n_loss_positions": noisy["n_active"],
                "input_sha256": digest_obj(noisy["ids"]),
                "truth_sha256": digest_obj(example["truth"]),
                "active_sha256": digest_obj([int(flag) for flag in noisy["active"]]),
                "weight": row["weight"],
            }
            active_sum += noisy["n_active"]
            if mode == "FILL" and noisy["serial"]:
                serial_fill += 1
            if mode == "PLAN" and noisy["forced_full"]:
                forced_plan += 1
            if mode == "FILL" and noisy["forced_full"]:
                forced_fill += 1
                fallback_rows.append(line)
            mapping = [
                ("PLAN_DENOM", "denom"),
                ("PLAN_INDEX", "o"),
                ("SERIAL_SLOT", "current_slot"),
                ("NOISE_FALLBACK", "forced_full"),
                ("ACTIVE_MASK", "active_sha256"),
                ("TRAIN_INPUT", "input_sha256"),
                ("TRAIN_TRUTH", "truth_sha256"),
                ("LOSS_COUNT", "n_loss_positions"),
            ]
            for rule, field in mapping:
                if rec.get(field) != expect[field] and not (field in ("n_loss_positions",) and rec.get("n_active") == expect["n_active"] and field != "n_loss_positions"):
                    if rec.get(field) != expect[field]:
                        findings.add(rule, "training", relative_path=f"D/train/{arm}/exposures.jsonl", arm=arm, line=line, field=field, expected=expect[field], observed=rec.get(field))
            if rec.get("n_active") != expect["n_active"]:
                findings.add("ACTIVE_MASK", "training", relative_path=f"D/train/{arm}/exposures.jsonl", arm=arm, line=line, field="n_active", expected=expect["n_active"], observed=rec.get("n_active"))
            if rec.get("drop_seed") != seed:
                findings.add("PLAN_INDEX", "training", relative_path=f"D/train/{arm}/exposures.jsonl", arm=arm, line=line, field="drop_seed", expected=seed, observed=rec.get("drop_seed"))
            if not finite_number(rec.get("loss")) or not finite_number(rec.get("scaled_loss")):
                findings.add("LOSS_SCALE", "training", relative_path=f"D/train/{arm}/exposures.jsonl", arm=arm, line=line, field="loss", expected="finite", observed=rec.get("loss"))
            else:
                scaled = rec["loss"] * rec.get("weight", row["weight"]) / rec.get("denom", denom)
                if abs(scaled - rec["scaled_loss"]) > 1e-12:
                    findings.add("LOSS_SCALE", "training", relative_path=f"D/train/{arm}/exposures.jsonl", arm=arm, line=line, field="scaled_loss", expected=scaled, observed=rec["scaled_loss"])
            rng_before = rec.get("rng_before") or {}
            rng_after = rec.get("rng_after") or {}
            for part in ("python", "numpy", "cpu", "cuda"):
                for side, blob in (("rng_before", rng_before), ("rng_after", rng_after)):
                    value = blob.get(part) if isinstance(blob, dict) else None
                    if not isinstance(value, str) or len(value) != 64:
                        findings.add("RNG_PAIR", "training", relative_path=f"D/train/{arm}/exposures.jsonl", arm=arm, line=line, field=f"{side}.{part}", expected=64, observed=None if value is None else len(str(value)))
            checks.append({"line": line, "arm": arm, "recomputed": expect, "recorded_active": rec.get("n_active")})
        # pairwise RNG cuda consistency across arms is checked later
        derived.setdefault("exposure_checks", {})[arm] = checks
        # steps
        grouped = {}
        for rec in exposures:
            grouped.setdefault(rec.get("step"), []).append(rec)
        prev_after = None
        init = read_json(mirror.train_path(arm, "init.json")) if mirror.train_path(arm, "init.json").is_file() else {}
        if init.get("init_trainable_sha256"):
            prev_after = init.get("init_trainable_sha256")
        step_checks = []
        for rec in steps:
            step = rec.get("step")
            batch = grouped.get(step, [])
            if not finite_number(rec.get("lr")) or abs(float(rec["lr"]) - lr_at(int(step))) > 1e-16:
                findings.add("LR_RULE", "training", relative_path=f"D/train/{arm}/steps.jsonl", arm=arm, step=step, field="lr", expected=lr_at(int(step)) if isinstance(step, int) else None, observed=rec.get("lr"))
            if rec.get("n_exec") != len(batch):
                findings.add("LOSS_COUNT", "training", relative_path=f"D/train/{arm}/steps.jsonl", arm=arm, step=step, field="n_exec", expected=len(batch), observed=rec.get("n_exec"))
            if batch and all(finite_number(item.get("loss")) for item in batch):
                loss_mean = sum(item["loss"] for item in batch) / len(batch)
                scaled_sum = sum(item["scaled_loss"] for item in batch)
                active = sum(item["n_active"] for item in batch)
                if abs(loss_mean - rec.get("loss_mean", 0)) > 1e-12:
                    findings.add("LOSS_SCALE", "training", relative_path=f"D/train/{arm}/steps.jsonl", arm=arm, step=step, field="loss_mean", expected=loss_mean, observed=rec.get("loss_mean"))
                if abs(scaled_sum - rec.get("scaled_sum", 0)) > 1e-12:
                    findings.add("LOSS_SCALE", "training", relative_path=f"D/train/{arm}/steps.jsonl", arm=arm, step=step, field="scaled_sum", expected=scaled_sum, observed=rec.get("scaled_sum"))
                if active != rec.get("active"):
                    findings.add("LOSS_COUNT", "training", relative_path=f"D/train/{arm}/steps.jsonl", arm=arm, step=step, field="active", expected=active, observed=rec.get("active"))
            if not finite_number(rec.get("grad_norm")) or float(rec.get("grad_norm") or 0) <= 0:
                findings.add("LOSS_SCALE", "training", relative_path=f"D/train/{arm}/steps.jsonl", arm=arm, step=step, field="grad_norm", expected="positive_finite", observed=rec.get("grad_norm"))
            if prev_after is not None and rec.get("before") != prev_after:
                findings.add("STEP_CHAIN", "training", relative_path=f"D/train/{arm}/steps.jsonl", arm=arm, step=step, field="before", expected=prev_after, observed=rec.get("before"))
            if step == 174 and rec.get("before") != rec.get("after"):
                findings.add("ZERO_LR", "training", relative_path=f"D/train/{arm}/steps.jsonl", arm=arm, step=174, field="after", expected=rec.get("before"), observed=rec.get("after"))
            if isinstance(step, int) and step < 174 and rec.get("before") == rec.get("after"):
                findings.add("STEP_CHAIN", "training", relative_path=f"D/train/{arm}/steps.jsonl", arm=arm, step=step, field="after", expected="changed", observed=rec.get("after"))
            prev_after = rec.get("after")
            step_checks.append({"step": step, "lr": rec.get("lr"), "before": rec.get("before"), "after": rec.get("after")})
        derived.setdefault("step_checks", {})[arm] = step_checks
        adapter_dir = mirror.adapter_dir(arm)
        endpoint = read_json(mirror.train_path(arm, "endpoint.json")) if mirror.train_path(arm, "endpoint.json").is_file() else {}
        reload = read_json(mirror.train_path(arm, "reload.json")) if mirror.train_path(arm, "reload.json").is_file() else {}
        adapter_info = None
        if adapter_dir.is_dir() and (adapter_dir / "adapter_model.safetensors").is_file():
            adapter_info = load_adapter(adapter_dir)
            cfg = adapter_info["config"]
            if adapter_info["n_tensors"] != 448 or adapter_info["n_params"] != 41943040 or not adapter_info["finite"] or adapter_info["dtypes"] != ["float32"]:
                findings.add("ARM_COLLISION", "training", relative_path=f"W0/train/{arm}/adapter/adapter_model.safetensors", arm=arm, expected={"tensors": 448, "params": 41943040, "dtype": "float32"}, observed={"tensors": adapter_info["n_tensors"], "params": adapter_info["n_params"], "dtype": adapter_info["dtypes"]})
            if cfg.get("r") != 16 or cfg.get("lora_alpha") != 32 or cfg.get("lora_dropout") != 0.05:
                findings.add("ARM_COLLISION", "training", relative_path=f"W0/train/{arm}/adapter/adapter_config.json", arm=arm, expected={"r": 16, "alpha": 32, "dropout": 0.05}, observed={"r": cfg.get("r"), "alpha": cfg.get("lora_alpha"), "dropout": cfg.get("lora_dropout")})
            if endpoint.get("peft_digest") != adapter_info["peft_digest"]:
                findings.add("ARM_COLLISION", "training", relative_path=f"D/train/{arm}/endpoint.json", arm=arm, field="peft_digest", expected=adapter_info["peft_digest"], observed=endpoint.get("peft_digest"))
            if endpoint.get("adapter_sha256") != adapter_info["adapter_sha256"]:
                findings.add("ARM_COLLISION", "training", relative_path=f"D/train/{arm}/endpoint.json", arm=arm, field="adapter_sha256", expected=adapter_info["adapter_sha256"], observed=endpoint.get("adapter_sha256"))
            if endpoint.get("trainable_sha256") != adapter_info["trainable_sha256"]:
                findings.add("ZERO_LR", "training", relative_path=f"D/train/{arm}/endpoint.json", arm=arm, field="trainable_sha256", expected=adapter_info["trainable_sha256"], observed=endpoint.get("trainable_sha256"))
            if steps and endpoint.get("trainable_sha256") != steps[-1].get("after"):
                findings.add("ZERO_LR", "training", relative_path=f"D/train/{arm}/endpoint.json", arm=arm, field="trainable_sha256", expected=steps[-1].get("after"), observed=endpoint.get("trainable_sha256"))
            reload_digest = ((reload.get("result") or {}) if isinstance(reload.get("result"), dict) else {}).get("peft_digest")
            if reload_digest != adapter_info["peft_digest"]:
                findings.add("RELOAD_LINK", "training", relative_path=f"D/train/{arm}/reload.json", arm=arm, field="peft_digest", expected=adapter_info["peft_digest"], observed=reload_digest)
            derived.setdefault("endpoint_tensors", {})[arm] = adapter_info["tensors"]
        else:
            findings.add("EMPTY_EVIDENCE", "training", relative_path=f"W0/train/{arm}/adapter", arm=arm, expected="adapter", observed=None)
        summary["arms"][arm] = {
            "exposures": len(exposures),
            "steps": len(steps),
            "active": active_sum,
            "plan_forced_full": forced_plan,
            "fill_serial": serial_fill,
            "fill_forced_full": forced_fill,
            "fill_fallback_lines": fallback_rows,
            "peft_digest": None if adapter_info is None else adapter_info["peft_digest"],
            "adapter_sha256": None if adapter_info is None else adapter_info["adapter_sha256"],
        }
    # RNG pair across arms: same line cuda digest length already checked; compare TRI vs VAL recorded cuda? Spec: 两臂实际记录一致性. Noise RNG is python Random, cuda hashes are runtime. Check both arms have cuda fields of equal length; mismatch of python noise is already in exposure fields.
    tri_exp = read_jsonl(mirror.train_path("TRI", "exposures.jsonl")) if mirror.train_path("TRI", "exposures.jsonl").is_file() else []
    val_exp = read_jsonl(mirror.train_path("VAL", "exposures.jsonl")) if mirror.train_path("VAL", "exposures.jsonl").is_file() else []
    if len(tri_exp) == 2778 and len(val_exp) == 2778 and tri_exp[0] and val_exp[0]:
        for line, (left, right) in enumerate(zip(tri_exp, val_exp), start=1):
            for side in ("rng_before", "rng_after"):
                for part in ("python", "numpy", "cpu", "cuda"):
                    a = (left.get(side) or {}).get(part)
                    b = (right.get(side) or {}).get(part)
                    if a != b:
                        findings.add("RNG_PAIR", "training", relative_path="D/train/VAL/exposures.jsonl", arm="VAL", line=line, field=f"{side}.{part}", expected=a, observed=b)
    derived["training"] = summary
    return summary
