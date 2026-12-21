"""Prepare the MultiWOZ probe and run A-Fill / D-Joint / D-Serial on the free GPUs."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path

import yaml

from gmem.config import package_root
from gmem.experiment.e1 import (
    IntegrityError,
    ProbeError,
    aggregate,
    changed_values,
    fit_history,
    lock_slot_width,
    prompt_text,
    select_debug_ids,
    select_probe,
    score_prediction,
)
from gmem.experiment.e1_generate import canvas_spans, prompt_ids, serial_budgets
from gmem.manifests import write_json
from gmem.types import ExitCode, Status

REQUIRED_ZIP_MEMBERS = (
    "MULTIWOZ2.4/data.json",
    "MULTIWOZ2.4/valListFile.json",
    "MULTIWOZ2.4/testListFile.json",
    "MULTIWOZ2.4/ontology.json",
    "MULTIWOZ2.4/dialogue_acts.json",
)
METHODS = ("afill", "djoint", "dserial_matched", "dserial_natural")


def _e1_config(config: dict) -> dict:
    path = package_root() / "configs" / "e1.yaml"
    extra = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(extra, dict):
        raise ProbeError("configs/e1.yaml must be a mapping")
    merged = dict(extra)
    merged["context_cap"] = int(merged.get("context_cap") or config.get("context_cap") or 2048)
    merged["data_seed"] = int(config.get("data_seed"))
    return merged


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.flush()


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _done_keys(path: Path) -> set[tuple[str, str]]:
    return {(row["id"], row["method"]) for row in _read_jsonl(path) if "id" in row and "method" in row}


def _dream_prediction_rows(out: Path) -> list[dict]:
    rows = _read_jsonl(out / "predictions" / "dream.jsonl")
    for path in sorted((out / "predictions").glob("dream.[0-9]*.jsonl")):
        rows.extend(_read_jsonl(path))
    return rows


def _stage(run_dir: Path, status: Status, reason: str, extra: dict | None = None) -> None:
    payload = {
        "stage": "E1",
        "status": status.value,
        "reason": reason,
        "dry_run": False,
        "protocol": "gmem-2.0",
        "role": "probe_only",
        "not_formal_sft": True,
        "not_leaderboard": True,
    }
    if extra:
        payload.update(extra)
    write_json(run_dir / "E1" / "stage.json", payload)


def _reject_hidden(example: dict) -> None:
    hidden = {"gold", "belief_state", "turn_label", "system_acts", "target"}
    present = hidden.intersection(example)
    if present:
        raise IntegrityError(f"generation input carries hidden fields: {sorted(present)}")


def _check_prompt_does_not_copy_gold(example: dict, gold: dict[str, str]) -> None:
    text = prompt_text(example)
    visible = json.dumps(example.get("prev_state") or {}, ensure_ascii=False) + json.dumps(
        example.get("history") or [], ensure_ascii=False
    )
    for value in gold.values():
        raw = "" if value is None else str(value)
        if raw in {"CLEAR", "dontcare", "dont care", "don't care", "do not care"}:
            continue
        if raw and raw not in visible and raw in text:
            raise IntegrityError("prompt contains a new value that is not in the visible input")


def _prepare(config: dict, run_dir: Path) -> dict:
    settings = _e1_config(config)
    vendor = Path(config["paths"]["vendor"])
    archive = vendor / "multiwoz-2.4" / "data" / "MULTIWOZ2.4.zip"
    processed = package_root() / "data" / "multiwoz24" / "processed"
    if not archive.is_file():
        raise ProbeError(f"missing MultiWOZ archive: {archive}")
    import zipfile

    with zipfile.ZipFile(archive) as handle:
        names = set(handle.namelist())
    missing = [name for name in REQUIRED_ZIP_MEMBERS if name not in names]
    if missing:
        raise ProbeError(f"archive is missing {missing}")
    train_path = processed / "train_dials.json"
    valid_path = processed / "dev_dials.json"
    test_path = processed / "test_dials.json"
    if not train_path.is_file() or not valid_path.is_file():
        raise ProbeError("train_dials.json or dev_dials.json is missing; run create_data.py against the local zip")
    print("loading MultiWOZ dials", flush=True)
    train = _load_json(train_path)
    valid = _load_json(valid_path)
    by_train = {item["dialogue_idx"]: item for item in train}
    debug_ids = select_debug_ids(train, settings["data_seed"], int(settings["debug_train_dialogues"]))
    from transformers import AutoTokenizer

    dream_tok = AutoTokenizer.from_pretrained(config["paths"]["dream"], trust_remote_code=True, local_files_only=True)
    qwen_tok = AutoTokenizer.from_pretrained(config["paths"]["qwen"], trust_remote_code=True, local_files_only=True)
    lengths = []
    for dialogue_id in debug_ids:
        for value in changed_values(by_train[dialogue_id]):
            dream_len = len(dream_tok.encode(str(value), add_special_tokens=False))
            qwen_len = len(qwen_tok.encode(str(value), add_special_tokens=False))
            lengths.append(max(dream_len, qwen_len))
    width, rate = lock_slot_width(
        lengths,
        short=int(settings["slot_width_short"]),
        long=int(settings["slot_width_long"]),
        threshold=float(settings["overflow_threshold"]),
    )
    selected, meta = select_probe(
        valid,
        settings["data_seed"],
        per_stratum=int(settings["per_stratum"]),
        noop_cap=int(settings["noop_cap"]),
    )
    steps = int(settings["steps"])
    widest = max((len(item["keys"]) for item in selected), default=1)
    steps_note = "frozen in configs/e1.yaml before any valid score"
    if widest > steps:
        steps = widest
        steps_note = "raised to the largest known slot count so S>=n; valid values were not consulted"
    width_payload = {
        "slot_width": width,
        "overflow_rate": rate,
        "n_values": len(lengths),
        "n_over_short": sum(1 for item in lengths if item > int(settings["slot_width_short"])),
        "short": int(settings["slot_width_short"]),
        "threshold": float(settings["overflow_threshold"]),
        "debug_dialogue_ids": debug_ids,
        "steps": steps,
        "steps_note": steps_note,
        "chosen_on_valid": False,
        "temperature": 0,
        "alg": "entropy",
        "alg_temp": 0,
        "stochastic_transfer": False,
        "cfg_scale": 0,
    }
    out = run_dir / "E1"
    write_json(out / "width.json", width_payload)
    print(f"slot width {width}, overflow rate {rate:.4f}, steps {steps}, selected {len(selected)}", flush=True)
    examples = []
    gold_rows = []
    truncated = 0
    cap = int(settings["context_cap"])
    for record in selected:
        public = {
            "id": f"{record['dialogue_id']}#{record['turn_idx']}",
            "dialogue_id": record["dialogue_id"],
            "turn_idx": record["turn_idx"],
            "stratum": record["stratum"],
            "prev_state": record["prev_state"],
            "history": record["history"],
            "keys": record["keys"],
        }
        _check_prompt_does_not_copy_gold(public, record["gold"])
        canvas = max(_canvas_len(dream_tok, public["keys"], width), _canvas_len(qwen_tok, public["keys"], width))

        def length_fn(candidate: dict, canvas_len=canvas) -> int:
            return max(len(prompt_ids(dream_tok, candidate)), len(prompt_ids(qwen_tok, candidate))) + canvas_len

        try:
            fitted, was_truncated = fit_history(public, length_fn, cap)
        except ValueError as exc:
            raise ProbeError(f"{public['id']} cannot fit in the context cap: {exc}") from exc
        if length_fn(fitted) > cap:
            raise ProbeError(f"{public['id']} still exceeds the context cap after truncation")
        truncated += int(was_truncated)
        _reject_hidden(fitted)
        examples.append(fitted)
        gold_rows.append({"id": public["id"], "gold": record["gold"], "keys": record["keys"]})
    examples_path = out / "examples.jsonl"
    gold_path = out / "examples_gold.jsonl"
    examples_path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in examples), encoding="utf-8")
    gold_path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in gold_rows), encoding="utf-8")
    write_json(
        out / "selection.json",
        {
            "dataset": "MultiWOZ2.4",
            "valid_file": "dev_dials.json",
            "train_file": "train_dials.json",
            "test_split_opened": False,
            "test_file_present": test_path.is_file(),
            "n_train": len(train),
            "n_valid": len(valid),
            "n_examples": len(examples),
            "n_truncated": truncated,
            "context_cap": cap,
            "selection": meta,
            "archive_sha256": _sha256(archive),
            "dev_sha256": _sha256(valid_path),
            "train_sha256": _sha256(train_path),
            "source": "upstream create_data.py outputs; split.py products were not read",
        },
    )
    prompt_body = prompt_text(examples[0]) if examples else ""
    (out / "prompt.txt").write_text(prompt_body, encoding="utf-8")
    write_json(out / "prompt.json", {"sha256": hashlib.sha256(prompt_body.encode()).hexdigest(), "frozen_before_valid_scores": True})
    return width_payload


def _canvas_len(tokenizer, keys: list[str], width: int) -> int:
    if not keys:
        return 0
    encode = lambda text: tokenizer.encode(text, add_special_tokens=False)
    ids, _spans = canvas_spans(keys, width, encode, 0)
    return len(ids)


def _free_gpus() -> list[tuple[int, int]]:
    output = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=index,memory.free", "--format=csv,noheader,nounits"],
        text=True,
    )
    rows = []
    for line in output.strip().splitlines():
        index, free = [part.strip() for part in line.split(",")]
        rows.append((int(index), int(free)))
    rows.sort(key=lambda item: item[1], reverse=True)
    return rows


def _prediction(example: dict, method: str, result: dict, copied_from: str | None = None) -> dict:
    row = {
        "id": example["id"],
        "method": method,
        "stratum": example["stratum"],
        "keys": example["keys"],
        "values": result.get("values") or [],
        "slots": result.get("slots") or [],
        "gpu_seconds": result.get("gpu_seconds") or 0.0,
        "requested_steps": result.get("requested_steps") or 0,
        "forward_steps": result.get("forward_steps") or 0,
        "commits": result.get("commits") or 0,
        "recomputed_prefix": result.get("recomputed_prefix"),
    }
    if copied_from:
        row["copied_from"] = copied_from
    return row


def _empty_result() -> dict:
    return {"values": [], "slots": [], "gpu_seconds": 0.0, "requested_steps": 0, "forward_steps": 0, "commits": 0}


def _trace_ids(examples: list[dict]) -> set[str]:
    two = [item["id"] for item in examples if len(item["keys"]) == 2][:2]
    four = [item["id"] for item in examples if len(item["keys"]) == 4][:2]
    if not four:
        four = [item["id"] for item in examples if len(item["keys"]) >= 3][:2]
    return set(two + four)


def _load_model(path: str, causal: bool):
    import torch
    from transformers import AutoModel, AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(path, trust_remote_code=True, local_files_only=True)
    loader = AutoModelForCausalLM if causal else AutoModel
    model = loader.from_pretrained(path, torch_dtype=torch.bfloat16, trust_remote_code=True, local_files_only=True)
    model.to("cuda")
    model.eval()
    return tokenizer, model


def _run_afill(config: dict, run_dir: Path) -> int:
    import torch

    out = run_dir / "E1"
    width = _load_json(out / "width.json")["slot_width"]
    examples = _read_jsonl(out / "examples.jsonl")
    destination = out / "predictions" / "afill.jsonl"
    done = _done_keys(destination)
    tokenizer, model = _load_model(config["paths"]["qwen"], causal=True)
    from gmem.experiment.e1_generate import afill, special_ids

    write_json(out / "tokenizer_afill.json", special_ids(tokenizer))
    for index, example in enumerate(examples, start=1):
        _reject_hidden(example)
        if (example["id"], "afill") in done:
            continue
        if example["stratum"] == "noop" or not example["keys"]:
            result = _empty_result()
        else:
            result = afill(model, tokenizer, example, width)
        _append_jsonl(destination, _prediction(example, "afill", result))
        if index % 10 == 0 or index == len(examples):
            print(f"afill {index}/{len(examples)}", flush=True)
    write_json(out / "afill_memory.json", {"peak_bytes": torch.cuda.max_memory_allocated()})
    return ExitCode.OK


def _run_dream(config: dict, run_dir: Path) -> int:
    import torch

    out = run_dir / "E1"
    locked = _load_json(out / "width.json")
    width = int(locked["slot_width"])
    steps = int(locked["steps"])
    examples = _read_jsonl(out / "examples.jsonl")
    shard_env = os.environ.get("GMEM_E1_SHARD", "")
    suffix = ""
    if shard_env:
        shard_text, count_text = shard_env.split("/")
        shard, n_shards = int(shard_text), int(count_text)
        examples = [example for index, example in enumerate(examples) if index % n_shards == shard]
        suffix = f".{shard}"
    destination = out / "predictions" / f"dream{suffix}.jsonl"
    done = {(row["id"], row["method"]) for row in _dream_prediction_rows(out)}
    tokenizer, model = _load_model(config["paths"]["dream"], causal=False)
    from gmem.experiment.e1_generate import dream_fill, special_ids

    checked = special_ids(tokenizer)
    if checked["mask"] is None:
        raise ProbeError("Dream mask_token_id is missing")
    write_json(out / "tokenizer_dream.json", checked)
    vendor = Path(config["paths"]["vendor"])
    traces = _trace_ids(examples)
    trace_path = out / f"traces{suffix}.jsonl"
    equality_checked = any(
        row.get("method") == "dserial_matched" and not row.get("copied_from") and len(row.get("keys") or []) == 1
        for row in _read_jsonl(destination)
    )
    for index, example in enumerate(examples, start=1):
        _reject_hidden(example)
        keys = example["keys"]
        pending = [method for method in ("djoint", "dserial_matched", "dserial_natural") if (example["id"], method) not in done]
        if not pending:
            continue
        if example["stratum"] == "noop" or not keys:
            result = _empty_result()
            for method in pending:
                _append_jsonl(destination, _prediction(example, method, result))
            continue
        joint = dream_fill(model, tokenizer, example, width, None, steps, vendor, serial=False)
        if example["id"] in traces:
            _append_jsonl(trace_path, {"id": example["id"], "method": "djoint", "n": len(keys), "trace": joint["trace"]})
        matched_steps = serial_budgets(steps, len(keys), natural=False)
        natural_steps = serial_budgets(steps, len(keys), natural=True)
        if len(keys) == 1:
            if not equality_checked:
                serial = dream_fill(model, tokenizer, example, width, matched_steps, steps, vendor, serial=True)
                if serial["token_ids"] != joint["token_ids"]:
                    raise IntegrityError("single-slot joint and serial diverged")
                equality_checked = True
                matched = serial
            else:
                matched = dict(joint)
                matched["copied_note"] = "n=1 serial budget equals the joint budget"
            natural = dict(matched)
        else:
            matched = dream_fill(model, tokenizer, example, width, matched_steps, steps, vendor, serial=True)
            natural = dream_fill(model, tokenizer, example, width, natural_steps, steps, vendor, serial=True)
            if example["id"] in traces:
                _append_jsonl(trace_path, {"id": example["id"], "method": "dserial_matched", "n": len(keys), "trace": matched["trace"]})
        produced = {"djoint": joint, "dserial_matched": matched, "dserial_natural": natural}
        for method in pending:
            copied_from = None
            if len(keys) == 1 and method == "dserial_natural":
                copied_from = "dserial_matched"
            elif len(keys) == 1 and method == "dserial_matched" and matched.get("copied_note"):
                copied_from = "djoint"
            _append_jsonl(destination, _prediction(example, method, produced[method], copied_from=copied_from))
        if index % 5 == 0 or index == len(examples):
            print(f"dream {index}/{len(examples)}", flush=True)
    write_json(
        out / f"dream_memory{suffix}.json",
        {"peak_bytes": torch.cuda.max_memory_allocated(), "n1_joint_serial_equal": equality_checked or not any(len(item["keys"]) == 1 for item in examples)},
    )
    return ExitCode.OK


def _score(run_dir: Path) -> dict:
    out = run_dir / "E1"
    examples = {item["id"]: item for item in _read_jsonl(out / "examples.jsonl")}
    gold = {item["id"]: item for item in _read_jsonl(out / "examples_gold.jsonl")}
    predictions = _read_jsonl(out / "predictions" / "afill.jsonl") + _dream_prediction_rows(out)
    grouped: dict[str, list[dict]] = {method: [] for method in METHODS}
    noop = {method: {"n": 0, "pipeline_ok": 0} for method in METHODS}
    for row in predictions:
        example = examples[row["id"]]
        if row["stratum"] == "noop":
            noop[row["method"]]["n"] += 1
            noop[row["method"]]["pipeline_ok"] += int(row.get("values") == [] and row.get("slots") == [])
            continue
        scored = score_prediction(example["keys"], gold[row["id"]]["gold"], row["slots"])
        scored["gpu_seconds"] = row.get("gpu_seconds")
        scored["stratum"] = row["stratum"]
        scored["id"] = row["id"]
        scored["forward_steps"] = row.get("forward_steps")
        grouped[row["method"]].append(scored)
    methods = {}
    for method, rows in grouped.items():
        methods[method] = {"all_changed": aggregate(rows)}
        for stratum in ("1", "2", ">=3"):
            methods[method][stratum] = aggregate([row for row in rows if row["stratum"] == stratum])
    summary = {
        "role": "probe_only",
        "not_formal_sft": True,
        "not_leaderboard": True,
        "known_position_retention_omitted": True,
        "methods": methods,
        "noop": noop,
        "n_predictions": len(predictions),
    }
    write_json(out / "summary.json", summary)
    return summary


def _log_wandb(config: dict, run_dir: Path, summary: dict) -> str | None:
    os.environ.pop("WANDB_BASE_URL", None)
    try:
        import wandb
    except Exception as exc:
        return f"wandb import failed: {exc}"
    wandb_cfg = config.get("wandb") or {}
    try:
        run = wandb.init(
            project=wandb_cfg.get("project", "gmem-2.0"),
            mode=wandb_cfg.get("mode", "offline"),
            dir=wandb_cfg.get("dir", str(run_dir / "wandb")),
            name=f"{run_dir.name}-e1",
            config={"stage": "E1", "role": "probe_only"},
            reinit=True,
        )
        flat = {}
        for method, blocks in summary["methods"].items():
            overall = blocks["all_changed"]
            for key, value in overall.items():
                if isinstance(value, (int, float)):
                    flat[f"{method}/{key}"] = value
        wandb.log(flat)
        run.finish()
    except Exception as exc:
        return str(exc)
    return None


def _spawn(config: dict, run_dir: Path, role: str, gpu: str, resume: bool) -> subprocess.Popen:
    env = os.environ.copy()
    env.pop("WANDB_BASE_URL", None)
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env["TOKENIZERS_PARALLELISM"] = "false"
    env["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
    env["GMEM_E1_ROLE"] = role
    env["CUDA_VISIBLE_DEVICES"] = gpu
    cmd = [
        sys.executable,
        "-m",
        "gmem",
        "probe",
        "--stage",
        "E1",
        "--config",
        config["_config_path"],
        "--run",
        run_dir.name,
    ]
    if resume:
        cmd.append("--resume")
    log_path = run_dir / "E1" / f"{role}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = log_path.open("a", encoding="utf-8")
    return subprocess.Popen(cmd, cwd=str(package_root()), env=env, stdout=handle, stderr=subprocess.STDOUT)


def execute_e1(config: dict, run_dir: Path, resume: bool = False) -> int:
    role = os.environ.get("GMEM_E1_ROLE", "")
    try:
        if role == "afill":
            return _run_afill(config, run_dir)
        if role == "dream":
            return _run_dream(config, run_dir)
        if not os.environ.get("TMUX"):
            _stage(run_dir, Status.BLOCKED, "E1 must run inside tmux")
            return ExitCode.PROTOCOL
        _stage(run_dir, Status.RUNNING, "preparing the MultiWOZ probe")
        _prepare(config, run_dir)
        free = [(index, mem) for index, mem in _free_gpus() if mem >= 16000]
        if not free:
            _stage(run_dir, Status.BLOCKED, "no GPU has 16 GiB free; other jobs were left untouched")
            return ExitCode.MISSING
        assignments = []
        if len(free) >= 2:
            assignments = [("afill", str(free[0][0])), ("dream", str(free[1][0]))]
        else:
            assignments = [("afill", str(free[0][0])), ("dream", str(free[0][0]))]
        write_json(run_dir / "E1" / "devices.json", {"free_mib": free, "assignments": assignments, "parallel": len(free) >= 2})
        processes = []
        if len(free) >= 2:
            processes = [_spawn(config, run_dir, name, gpu, resume) for name, gpu in assignments]
            codes = [process.wait() for process in processes]
        else:
            codes = []
            for name, gpu in assignments:
                process = _spawn(config, run_dir, name, gpu, resume)
                codes.append(process.wait())
                if codes[-1] != 0:
                    break
        if any(code != 0 for code in codes):
            _stage(run_dir, Status.STOP, "a generation process failed; see E1/afill.log and E1/dream.log", {"codes": codes})
            return ExitCode.STOP if 4 in codes else ExitCode.FAULT
        summary = _score(run_dir)
        wandb_error = _log_wandb(config, run_dir, summary)
        _stage(run_dir, Status.DONE, "zero-shot probe finished", {"wandb_error": wandb_error})
        _write_audit(run_dir, summary, wandb_error)
        return ExitCode.OK
    except IntegrityError as exc:
        _stage(run_dir, Status.STOP, str(exc))
        traceback.print_exc()
        return ExitCode.STOP
    except ProbeError as exc:
        _stage(run_dir, Status.BLOCKED, str(exc))
        traceback.print_exc()
        return ExitCode.MISSING
    except Exception:
        _stage(run_dir, Status.BLOCKED, "E1 runtime failure")
        traceback.print_exc()
        return ExitCode.FAULT


def _write_audit(run_dir: Path, summary: dict, wandb_error: str | None) -> None:
    lines = [
        "# E1 零样本探针",
        "",
        "这不是 MultiWOZ 排行榜结果，也不是正式 SFT。低分只说明零样本接口还没对齐。",
        "位置已知时的保留率没有写入结论。",
        "",
    ]
    if wandb_error:
        lines.append(f"wandb 记录失败：{wandb_error}")
        lines.append("")
    for method, blocks in summary["methods"].items():
        overall = blocks["all_changed"]
        lines.append(
            f"- {method}: 全部槽正确 {overall['all_slot_accuracy']}, 单槽正确 {overall['per_slot_accuracy']}, "
            f"未完成 {overall['incomplete_rate']}, 重复 {overall['duplicate_rate']}, "
            f"溢出 {overall['overflow_rate']}, 平均 GPU 秒 {overall['mean_gpu_seconds']}"
        )
    lines.append("")
    lines.append(f"NOOP 管线：{json.dumps(summary['noop'], ensure_ascii=False)}")
    (run_dir / "E1" / "audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
