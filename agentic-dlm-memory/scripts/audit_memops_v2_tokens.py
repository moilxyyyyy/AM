#!/usr/bin/env python3
"""Measure MemOps V2 chat-template lengths and refuse silent truncation."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SequenceTooLong(ValueError):
    pass


class PrefixMismatch(ValueError):
    pass


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def as_ids(value) -> list[int]:
    if hasattr(value, "input_ids"):
        value = value.input_ids
    if hasattr(value, "tolist"):
        value = value.tolist()
    return list(value)


def encode_messages(tokenizer, messages: list[dict], max_length: int, sample_id: str) -> dict:
    full = as_ids(tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=False))
    prompt = as_ids(
        tokenizer.apply_chat_template(messages[:-1], tokenize=True, add_generation_prompt=True)
    )
    if full[: len(prompt)] != prompt:
        raise PrefixMismatch(f"{sample_id}: chat-template prompt is not a prefix of the full sequence")
    if len(full) > max_length:
        raise SequenceTooLong(
            f"{sample_id}: full sequence has {len(full)} tokens, above max_length {max_length}"
        )
    labels = [-100] * len(prompt) + full[len(prompt) :]
    return {
        "input_ids": full,
        "labels": labels,
        "attention_mask": [1] * len(full),
        "prompt_len": len(prompt),
        "target_len": len(full) - len(prompt),
    }


def percentile(values: list[int], fraction: float) -> int:
    ordered = sorted(values)
    if not ordered:
        return 0
    index = min(len(ordered) - 1, int(len(ordered) * fraction))
    if fraction == 0.5:
        index = len(ordered) // 2
    return ordered[index]


def summarize_lengths(rows: list[dict]) -> dict:
    full = [row["prompt_len"] + row["target_len"] for row in rows]
    prompt = [row["prompt_len"] for row in rows]
    target = [row["target_len"] for row in rows]

    def block(values: list[int]) -> dict:
        return {
            "n": len(values),
            "p50": percentile(values, 0.5),
            "p95": percentile(values, 0.95),
            "max": max(values) if values else 0,
        }

    return {"full": block(full), "prompt": block(prompt), "target": block(target)}


def recommend_max_new_tokens(max_target: int) -> int:
    if max_target <= 512:
        return 512
    budget = math.ceil(max_target * 1.2 / 64) * 64
    if budget < 256:
        budget = 256
    if budget > 768:
        raise SystemExit(
            f"shared max_new_tokens would be {budget}, above 768; longest target is {max_target} tokens"
        )
    return int(budget)


def load_tokenizer(path: str):
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(path, trust_remote_code=True)


def messages_for_sample(sample: dict) -> list[dict]:
    return [
        {"role": "user", "content": sample["prompt"]},
        {"role": "assistant", "content": sample["target"]},
    ]


def audit_samples(samples: list[dict], tokenizers: dict, max_length: int) -> dict:
    report = {"models": {}, "overlong": []}
    max_target = 0
    for name, tokenizer in tokenizers.items():
        by_split: dict[str, list[dict]] = {}
        for sample in samples:
            encoded = encode_messages(
                tokenizer, messages_for_sample(sample), max_length, sample["sample_id"]
            )
            by_split.setdefault(sample["split"], []).append(encoded)
            max_target = max(max_target, encoded["target_len"])
        report["models"][name] = {
            split: summarize_lengths(rows) for split, rows in sorted(by_split.items())
        }
    counts = {}
    for sample in samples:
        counts[sample["split"]] = counts.get(sample["split"], 0) + 1
    report["counts"] = counts
    report["max_target_tokens"] = max_target
    report["max_new_tokens"] = recommend_max_new_tokens(max_target)
    report["filtered"] = 0
    report["truncated"] = 0
    expected = {"train": 2000, "dev": 218, "test": 270}
    if counts != expected:
        raise SystemExit(f"sample counts {counts} do not match {expected}")
    return report


def check_sft_directory(
    sft_dir: Path,
    tokenizer,
    max_length: int,
    expected_train: int,
    expected_eval: int,
    samples_index: dict[str, str] | None = None,
) -> dict:
    train_rows = load_jsonl(sft_dir / "train.jsonl")
    eval_rows = load_jsonl(sft_dir / "test.jsonl")
    if len(train_rows) != expected_train or len(eval_rows) != expected_eval:
        raise SystemExit(
            f"{sft_dir} has {len(train_rows)} train and {len(eval_rows)} eval rows; "
            f"expected {expected_train} and {expected_eval}"
        )
    max_target = 0
    for split_name, rows in (("train", train_rows), ("eval", eval_rows)):
        for index, row in enumerate(rows):
            user = row["messages"][0]["content"]
            sample_id = (samples_index or {}).get(user, f"{split_name}:{index}")
            encoded = encode_messages(tokenizer, row["messages"], max_length, sample_id)
            if encoded["labels"][: encoded["prompt_len"]] != [-100] * encoded["prompt_len"]:
                raise PrefixMismatch(sample_id)
            if any(label == -100 for label in encoded["labels"][encoded["prompt_len"] :]):
                raise PrefixMismatch(f"{sample_id}: assistant labels were masked")
            max_target = max(max_target, encoded["target_len"])
    return {"train": len(train_rows), "eval": len(eval_rows), "max_target_tokens": max_target}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=Path, default=None)
    parser.add_argument("--sft-dir", type=Path, default=None)
    parser.add_argument("--max-length", type=int, default=2048)
    parser.add_argument("--dream", default="/data/lxy/agent_memory/models/Dream-v0-Base-7B")
    parser.add_argument("--qwen", default="/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct")
    parser.add_argument("--tokenizer", choices=("dream", "qwen"), default="dream")
    parser.add_argument("--expected-train", type=int, default=None)
    parser.add_argument("--expected-eval", type=int, default=None)
    parser.add_argument("--out", type=Path, default=ROOT / "outputs/v2_experiments/token_audit.json")
    args = parser.parse_args()
    try:
        if args.samples:
            samples = load_jsonl(args.samples)
            tokenizers = {
                "dream": load_tokenizer(args.dream),
                "qwen": load_tokenizer(args.qwen),
            }
            report = audit_samples(samples, tokenizers, args.max_length)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            print(json.dumps({"max_new_tokens": report["max_new_tokens"], "counts": report["counts"], "out": str(args.out)}))
            return
        if args.sft_dir:
            if args.expected_train is None or args.expected_eval is None:
                raise SystemExit("--sft-dir requires --expected-train and --expected-eval")
            model = args.dream if args.tokenizer == "dream" else args.qwen
            report = check_sft_directory(
                args.sft_dir,
                load_tokenizer(model),
                args.max_length,
                args.expected_train,
                args.expected_eval,
            )
            print(json.dumps(report))
            return
    except (SequenceTooLong, PrefixMismatch) as exc:
        raise SystemExit(str(exc)) from exc
    raise SystemExit("pass --samples or --sft-dir")


if __name__ == "__main__":
    main()
