#!/usr/bin/env python3
"""Generate Stage 1-2 memories on MemOps and score JSON, fact F1, and edits.

Dev is the selection split. Test stays untouched until the dev comparison is read.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evaluation.generative import WRITING_TASKS, score_generation, summarize


def load_samples(path: Path, split: str, tasks: set[str]) -> list[dict]:
    samples = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            sample = json.loads(line)
            if sample["split"] == split and sample["task"] in tasks:
                samples.append(sample)
    samples.sort(key=lambda sample: sample["sample_id"])
    return samples


def build_writer(kind: str, model_path: str, adapter_path: str | None):
    if kind == "qwen":
        from models.writers import QwenWriter

        return QwenWriter(model_path, adapter_path=adapter_path)
    from models.writers import DreamWriter

    return DreamWriter(model_path, adapter_path=adapter_path)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_commit() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def same_run(previous: dict, identity: dict) -> bool:
    """Batch size only changes throughput, so a larger resume stays the same run."""
    left = dict(previous)
    right = dict(identity)
    left.pop("batch_size", None)
    right.pop("batch_size", None)
    return left == right


def run_identity(args, tasks: set[str]) -> dict:
    return {
        "writer": args.writer,
        "model_path": str(args.model_path.resolve()),
        "adapter": str(args.adapter.resolve()) if args.adapter else None,
        "samples": str(args.samples.resolve()),
        "split": args.split,
        "tasks": sorted(tasks),
        "max_new_tokens": args.max_new_tokens,
        "steps": args.steps if args.writer == "dream" else None,
        "temperature": args.temperature if args.writer == "dream" else 0.0,
        "alg": args.alg if args.writer == "dream" else "greedy",
        "batch_size": args.batch_size,
        "seed": args.seed,
    }


def load_done(path: Path) -> dict[str, dict]:
    done: dict[str, dict] = {}
    if not path.exists():
        return done
    lines = path.read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            if index == len(lines) - 1:
                path.write_text(
                    "".join(f"{item}\n" for item in lines[:-1]), encoding="utf-8"
                )
                continue
            raise
        done[row["sample_id"]] = row
    return done


def target_lengths(tokenizer, samples: list[dict]) -> dict[str, int]:
    lengths = [
        len(tokenizer.encode(sample["target"], add_special_tokens=False)) for sample in samples
    ]
    if not lengths:
        return {"n": 0, "max": 0}
    ordered = sorted(lengths)
    return {
        "n": len(ordered),
        "min": ordered[0],
        "p50": ordered[len(ordered) // 2],
        "p95": ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))],
        "max": ordered[-1],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--writer", choices=("qwen", "dream"), required=True)
    parser.add_argument("--model-path", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, default=None)
    parser.add_argument("--samples", type=Path, default=ROOT / "data/memops_train/samples.jsonl")
    parser.add_argument("--split", default="dev")
    parser.add_argument("--tasks", default="CONSOLIDATE,EDIT,ABSTRACT")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--max-new-tokens", type=int, default=768)
    parser.add_argument("--steps", type=int, default=128)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--alg", default="entropy")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    tasks = {task.strip() for task in args.tasks.split(",") if task.strip()}
    unknown = tasks - set(WRITING_TASKS)
    if unknown:
        raise SystemExit(f"unsupported tasks: {sorted(unknown)}")
    samples = load_samples(args.samples, args.split, tasks)
    if args.limit:
        samples = samples[: args.limit]
    args.out.mkdir(parents=True, exist_ok=True)
    prediction_path = args.out / "predictions.jsonl"
    done = load_done(prediction_path)
    pending = [sample for sample in samples if sample["sample_id"] not in done]
    print(
        f"writer={args.writer} split={args.split} selected={len(samples)} "
        f"done={len(done)} pending={len(pending)}",
        flush=True,
    )
    lock_handle = (args.out / ".lock").open("w")
    try:
        fcntl.flock(lock_handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(f"already running: {args.out}", flush=True)
        raise SystemExit(0)
    identity = run_identity(args, tasks)
    config_path = args.out / "run_config.json"
    if config_path.exists():
        previous = json.loads(config_path.read_text(encoding="utf-8"))
        if not same_run(previous.get("identity") or {}, identity):
            raise SystemExit(f"output config does not match this run: {args.out}")
    if not pending:
        print("nothing pending", flush=True)
        if config_path.exists() and prediction_path.exists():
            meta_existing = json.loads(config_path.read_text(encoding="utf-8"))
            selected_ids = {sample["sample_id"] for sample in samples}
            rows = [
                row
                for row in load_done(prediction_path).values()
                if row["sample_id"] in selected_ids
            ]
            report = summarize(rows, meta_existing)
            (args.out / "metrics.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        print("generative eval done", flush=True)
        return

    dataset_version = samples[0].get("dataset_version") if samples else None
    manifest_path = args.samples.parent / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        dataset_version = manifest.get("dataset_version", dataset_version)
    adapter = str(args.adapter) if args.adapter else None
    writer = build_writer(args.writer, str(args.model_path), adapter)
    tokenizer = writer.tokenizer

    lengths = target_lengths(tokenizer, samples)
    print(f"target_tokens {lengths}", flush=True)
    if lengths.get("max", 0) > args.max_new_tokens:
        print(
            f"warning: longest gold target is {lengths['max']} tokens, "
            f"max_new_tokens is {args.max_new_tokens}",
            flush=True,
        )

    meta = {
        "writer": args.writer,
        "model_path": str(args.model_path),
        "adapter": str(args.adapter) if args.adapter else None,
        "split": args.split,
        "tasks": sorted(tasks),
        "max_new_tokens": args.max_new_tokens,
        "steps": args.steps if args.writer == "dream" else None,
        "temperature": args.temperature if args.writer == "dream" else 0.0,
        "alg": args.alg if args.writer == "dream" else "greedy",
        "batch_size": args.batch_size,
        "seed": args.seed,
        "dataset_version": dataset_version,
        "samples_sha256": file_sha256(args.samples),
        "git_commit": git_commit(),
        "target_tokens": lengths,
        "identity": identity,
        "notes": (
            "JSON failures are scored as empty predictions and stay in the mean. "
            "Qwen2.5-7B-Instruct is the prompted AR writer, not an SFT checkpoint. "
            "Dream-Instruct is the zero-shot DLM. The LoRA row is the MemOps SFT model."
        ),
    }
    (args.out / "run_config.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    def flush_summary() -> None:
        rows = list(load_done(prediction_path).values())
        rows = [row for row in rows if row["sample_id"] in {sample["sample_id"] for sample in samples}]
        seconds = [row["seconds"] for row in rows if isinstance(row.get("seconds"), (int, float))]
        tokens = [row["generated_tokens"] for row in rows if isinstance(row.get("generated_tokens"), int)]
        peak = None
        try:
            import torch

            if torch.cuda.is_available() and torch.cuda.device_count():
                peak = max(torch.cuda.max_memory_allocated(index) for index in range(torch.cuda.device_count()))
        except Exception:
            peak = None
        meta["efficiency"] = {
            "mean_seconds": (sum(seconds) / len(seconds)) if seconds else None,
            "mean_generated_tokens": (sum(tokens) / len(tokens)) if tokens else None,
            "tokens_per_second": (sum(tokens) / sum(seconds)) if tokens and seconds and sum(seconds) else None,
            "peak_gpu_memory_bytes": peak,
        }
        report = summarize(rows, meta)
        (args.out / "metrics.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        for task, block in report["by_task"].items():
            print(
                f"{task} n={block['n']} json={block['json_ok_rate']:.3f} "
                f"schema={block['schema_ok_rate']:.3f} "
                f"fact_f1={block.get('fact_f1', float('nan')):.3f} "
                f"exact={block.get('update_exact_match', float('nan')):.3f}",
                flush=True,
            )

    started = time.time()
    with prediction_path.open("a", encoding="utf-8") as handle:
        for start in range(0, len(pending), args.batch_size):
            batch = pending[start : start + args.batch_size]
            batch_started = time.time()
            if args.writer == "qwen":
                texts = writer.generate(
                    [sample["prompt"] for sample in batch],
                    max_new_tokens=args.max_new_tokens,
                )
            else:
                texts = writer.generate(
                    [sample["prompt"] for sample in batch],
                    max_new_tokens=args.max_new_tokens,
                    steps=args.steps,
                    temperature=args.temperature,
                    alg=args.alg,
                )
            elapsed = time.time() - batch_started
            token_counts = list(getattr(writer, "last_generated_token_counts", []))
            for index, (sample, text) in enumerate(zip(batch, texts)):
                record = score_generation(sample, text)
                record["seconds"] = elapsed / len(batch)
                record["generated_tokens"] = token_counts[index] if index < len(token_counts) else None
                closing = text.strip()
                if closing.endswith("```"):
                    closing = closing[:-3].strip()
                record["truncated"] = not closing.endswith("}")
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.flush()
            done_now = len(done) + start + len(batch)
            print(
                f"progress {done_now}/{len(samples)} batch_s={elapsed:.1f} "
                f"elapsed_min={(time.time() - started) / 60:.1f}",
                flush=True,
            )
            flush_summary()
    if not pending:
        flush_summary()
    print("generative eval done", flush=True)


if __name__ == "__main__":
    main()
