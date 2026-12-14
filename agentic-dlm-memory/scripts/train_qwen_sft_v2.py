#!/usr/bin/env python3
"""Qwen2.5 causal LoRA SFT on MemOps V2. Launch with accelerate, not device_map."""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from audit_memops_v2_tokens import PrefixMismatch, SequenceTooLong, encode_messages, load_jsonl


def git_commit() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def fingerprint(args: argparse.Namespace) -> dict:
    return {
        "model_family": "qwen",
        "model_path": str(Path(args.model).resolve()),
        "data_dir": str(Path(args.data).resolve()),
        "learning_rate": args.learning_rate,
        "seed": args.seed,
        "epochs": args.epochs,
        "per_device_train_batch_size": args.per_device_batch_size,
        "gradient_accumulation_steps": args.grad_accum,
        "num_gpus": args.num_gpus,
        "max_length": args.max_length,
        "lora_r": 16,
        "lora_alpha": 32,
        "lora_dropout": 0.05,
        "target_modules": "all-linear",
        "precision": "bf16",
        "optimizer": "adamw_torch",
        "warmup_ratio": 0.03,
        "lr_scheduler_type": "cosine",
        "mask_prompt_loss": True,
        "objective": "causal next-token SFT",
    }


def prepare_split(path: Path, tokenizer, max_length: int, prompt_to_id: dict[str, str]) -> list[dict]:
    encoded = []
    for index, row in enumerate(load_jsonl(path)):
        user = row["messages"][0]["content"]
        sample_id = prompt_to_id.get(user, f"{path.name}:{index}")
        item = encode_messages(tokenizer, row["messages"], max_length, sample_id)
        encoded.append(
            {
                "input_ids": item["input_ids"],
                "labels": item["labels"],
                "attention_mask": item["attention_mask"],
            }
        )
    return encoded


def prompt_index(samples_path: Path | None) -> dict[str, str]:
    if samples_path is None or not samples_path.exists():
        return {}
    return {row["prompt"]: row["sample_id"] for row in load_jsonl(samples_path)}


def refuse_or_reuse(output: Path, expected: dict) -> bool:
    if not output.exists():
        return False
    manifest_path = output / "run_manifest.json"
    checkpoint = output / "checkpoint-final"
    weights = list(checkpoint.glob("adapter_model.safetensors")) + list(checkpoint.glob("adapter_model.bin"))
    if not manifest_path.exists() or not weights:
        raise SystemExit(f"{output} exists but is not a complete matching run; refusing to overwrite")
    saved = json.loads(manifest_path.read_text(encoding="utf-8"))
    if saved.get("status") != "complete" or saved.get("fingerprint") != expected:
        raise SystemExit(f"{output} exists with a different config; refusing to overwrite")
    print(f"reusing complete run: {output}", flush=True)
    return True


def finite_history(history: list[dict]) -> None:
    for row in history:
        for key in ("loss", "eval_loss"):
            if key in row and not math.isfinite(float(row[key])):
                raise SystemExit(f"non-finite {key}: {row[key]}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--samples", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--learning-rate", type=float, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--epochs", type=float, required=True)
    parser.add_argument("--per-device-batch-size", type=int, default=2)
    parser.add_argument("--grad-accum", type=int, default=8)
    parser.add_argument("--num-gpus", type=int, default=2)
    parser.add_argument("--max-length", type=int, default=2048)
    parser.add_argument("--expected-train", type=int, required=True)
    parser.add_argument("--expected-eval", type=int, required=True)
    args = parser.parse_args()

    expected = fingerprint(args)
    if refuse_or_reuse(args.output_dir, expected):
        return

    import torch
    from peft import LoraConfig, TaskType, get_peft_model
    from torch.utils.data import Dataset
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        DataCollatorForSeq2Seq,
        Trainer,
        TrainingArguments,
    )

    tokenizer = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"
    index = prompt_index(args.samples)
    try:
        train_rows = prepare_split(args.data / "train.jsonl", tokenizer, args.max_length, index)
        eval_rows = prepare_split(args.data / "test.jsonl", tokenizer, args.max_length, index)
    except (SequenceTooLong, PrefixMismatch) as exc:
        raise SystemExit(str(exc)) from exc
    if len(train_rows) != args.expected_train or len(eval_rows) != args.expected_eval:
        raise SystemExit(
            f"prepared {len(train_rows)} train and {len(eval_rows)} eval rows; "
            f"expected {args.expected_train} and {args.expected_eval}"
        )

    class EncodedDataset(Dataset):
        def __init__(self, rows: list[dict]):
            self.rows = rows

        def __len__(self) -> int:
            return len(self.rows)

        def __getitem__(self, item: int) -> dict:
            return self.rows[item]

    base = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16)
    base_params = sum(parameter.numel() for parameter in base.parameters())
    model = get_peft_model(
        base,
        LoraConfig(
            r=16,
            lora_alpha=32,
            lora_dropout=0.05,
            target_modules="all-linear",
            bias="none",
            task_type=TaskType.CAUSAL_LM,
        ),
    )
    total_params = sum(parameter.numel() for parameter in model.parameters())
    trainable_params = sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
    print(
        f"base_params={base_params} total_params={total_params} trainable_params={trainable_params}",
        flush=True,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    training_args = TrainingArguments(
        output_dir=str(args.output_dir),
        num_train_epochs=args.epochs,
        learning_rate=args.learning_rate,
        per_device_train_batch_size=args.per_device_batch_size,
        per_device_eval_batch_size=args.per_device_batch_size,
        gradient_accumulation_steps=args.grad_accum,
        warmup_ratio=0.03,
        lr_scheduler_type="cosine",
        bf16=True,
        optim="adamw_torch",
        logging_steps=5,
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=2,
        save_only_model=True,
        seed=args.seed,
        report_to="wandb",
        run_name=str(args.output_dir),
        overwrite_output_dir=False,
        remove_unused_columns=False,
        ddp_find_unused_parameters=False,
        dataloader_num_workers=0,
    )
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=EncodedDataset(train_rows),
        eval_dataset=EncodedDataset(eval_rows),
        data_collator=DataCollatorForSeq2Seq(tokenizer, padding=True, label_pad_token_id=-100),
        processing_class=tokenizer,
    )
    trainer.train()
    final = args.output_dir / "checkpoint-final"
    trainer.save_model(str(final))
    tokenizer.save_pretrained(str(final))
    trainer.save_state()
    if not trainer.is_world_process_zero():
        return
    finite_history(trainer.state.log_history)
    runtime = None
    train_loss = None
    for row in reversed(trainer.state.log_history):
        if "train_runtime" in row:
            runtime = row["train_runtime"]
        if "train_loss" in row and train_loss is None:
            train_loss = row["train_loss"]
    manifest = {
        "status": "complete",
        "fingerprint": expected,
        **expected,
        "effective_batch_size": args.per_device_batch_size * args.grad_accum * args.num_gpus,
        "git_commit": git_commit(),
        "train_examples": len(train_rows),
        "eval_examples": len(eval_rows),
        "global_step": trainer.state.global_step,
        "train_runtime_seconds": runtime,
        "train_loss": train_loss,
        "base_params": base_params,
        "all_params": total_params,
        "trainable_params": trainable_params,
        "checkpoint": str(final),
        "wandb": {
            "project": __import__("os").environ.get("WANDB_PROJECT", "memops-v2"),
            "mode": __import__("os").environ.get("WANDB_MODE", "offline"),
        },
    }
    (args.output_dir / "training_config.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    (args.output_dir / "run_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"status": "complete", "global_step": trainer.state.global_step, "train_loss": train_loss}))


if __name__ == "__main__":
    main()
