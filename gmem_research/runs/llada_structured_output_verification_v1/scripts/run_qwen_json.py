#!/usr/bin/env python3
"""Qwen2.5-7B-Instruct AR control on the same JSON prompts and metrics."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import torch
from datasets import load_dataset
from jsonschema import SchemaError, ValidationError, validate
from transformers import AutoModelForCausalLM, AutoTokenizer


def parse_json(text: str):
    def reject_constant(value):
        raise ValueError(f"Invalid JSON constant: {value}")

    return json.loads(text, parse_constant=reject_constant)


def extract_json_text(text: str) -> str:
    return text.strip()


def score(response: str, schema, gold):
    parses = False
    schema_ok = False
    exact = False
    error_type = "No Error"
    error_message = ""
    generated = None
    try:
        generated = parse_json(extract_json_text(response))
        parses = True
    except (ValueError, TypeError) as exc:
        error_type, error_message = "Syntax Error", str(exc)
    if parses:
        try:
            validate(instance=generated, schema=schema)
            schema_ok = True
        except (ValidationError, SchemaError) as exc:
            error_type, error_message = "Validation Error", getattr(exc, "message", str(exc))
        try:
            gold_obj = gold if not isinstance(gold, str) else parse_json(gold)
            exact = generated == gold_obj
        except Exception:
            exact = False
    return {
        "parses": parses,
        "schema_ok": schema_ok,
        "exact": exact,
        "error_type": error_type,
        "error_message": error_message,
        "generated_json": generated,
    }


def load_rows(dataset_name: str, data_root: Path):
    if dataset_name == "json_mode":
        ds = load_dataset(str(data_root / "json-mode-eval-rgx"), split="train")
        rows = []
        for row in ds:
            prompt = row["prompt"]
            rows.append(
                {
                    "idx": row["idx"],
                    "prompt": prompt,
                    "schema": json.loads(row["schema"]) if isinstance(row["schema"], str) else row["schema"],
                    "gold": row["completion"],
                }
            )
        return rows
    if dataset_name == "jsonschema":
        ds = load_dataset(str(data_root / "json-mode-eval-extended"), split="test")
        rows = []
        for row in ds:
            schema = row["schema"]
            system = (
                "You are a helpful assistant that answers in JSON. Here's the JSON schema you must adhere to:\n"
                f"<schema>\n{schema}\n</schema>\n"
            )
            rows.append(
                {
                    "idx": row["instance_id"],
                    "prompt": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": row["input"]},
                    ],
                    "schema": json.loads(schema) if isinstance(schema, str) else schema,
                    "gold": row["output"],
                }
            )
        return rows
    raise ValueError(dataset_name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=["json_mode", "jsonschema"], required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--max-new-tokens", type=int, required=True)
    parser.add_argument("--temperature", type=float, default=0.0)
    args = parser.parse_args()

    data_root = Path("/data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/data")
    rows = load_rows(args.dataset, data_root)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out_path.exists():
        for line in out_path.read_text().splitlines():
            if line.strip():
                done.add(json.loads(line)["idx"])

    tokenizer = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    model = AutoModelForCausalLM.from_pretrained(
        args.model, torch_dtype=torch.bfloat16, trust_remote_code=True
    ).to("cuda")
    model.eval()

    with out_path.open("a") as fout:
        for row in rows:
            if row["idx"] in done:
                continue
            prompt = row["prompt"]
            if isinstance(prompt, list):
                text = tokenizer.apply_chat_template(prompt, tokenize=False, add_generation_prompt=True)
            else:
                text = prompt
            inputs = tokenizer(text, return_tensors="pt").to(model.device)
            gen_kwargs = dict(max_new_tokens=args.max_new_tokens, do_sample=args.temperature > 0)
            if args.temperature > 0:
                gen_kwargs["temperature"] = args.temperature
            start = time.perf_counter()
            with torch.no_grad():
                output_ids = model.generate(**inputs, **gen_kwargs)
            elapsed = time.perf_counter() - start
            response = tokenizer.decode(output_ids[0, inputs["input_ids"].shape[1] :], skip_special_tokens=True)
            metrics = score(response, row["schema"], row["gold"])
            rec = {
                "idx": row["idx"],
                "llm_response": response,
                "gold_answer": row["gold"],
                "schema": row["schema"],
                "time": elapsed,
                "completion": True,
                **metrics,
            }
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fout.flush()
            print(f"{row['idx']} parse={metrics['parses']} schema={metrics['schema_ok']} time={elapsed:.2f}", flush=True)


if __name__ == "__main__":
    main()
