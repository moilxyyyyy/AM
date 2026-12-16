"""E0 audit. Capacity is chosen on fit only. Validation gold is not a feature."""

from __future__ import annotations

import itertools
import json
from pathlib import Path

from gmem.datasets.alps import load_inputs, load_joined, reference_ids, writer_payload
from gmem.datasets.groups import assign_splits, build_groups, normalize_text
from gmem.datasets.sources import SchemaError
from gmem.state.canonical import canon
from gmem.state.multiset import make_delta
from gmem.types import Status

EXPECTED_ROWS = {"examples": 2, "dev": 454, "validation": 454}
CONTEXT_CAP = 2048
SOURCE_RESERVE = 384
SEARCH = {
    "old_cap": (8, 12, 16),
    "insert_cap": (4, 6, 8),
    "slot_width": (64, 96, 128),
    "plan_width": (48, 80),
    "full_width": (384, 512, 768, 1024),
}


def _dialogue_text(row: dict) -> str:
    payload = writer_payload(row)
    parts = []
    for key in ("dialogue", "old_dialogue", "new_dialogue"):
        for turn in payload.get(key) or []:
            if isinstance(turn, dict):
                parts.append(f"{turn.get('role', '')}: {turn.get('text', '')}")
    return "\n".join(parts)


def _item_text(item: dict) -> str:
    values = [item.get(field) for field in (
        "value",
        "label",
        "type",
        "preference_attitude",
        "time_scope",
        "emotion",
    )]
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))


class _Tokenizers:
    def __init__(self, dream_path: str, qwen_path: str):
        import os

        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        from transformers import AutoTokenizer

        self.dream = AutoTokenizer.from_pretrained(dream_path, trust_remote_code=True, local_files_only=True)
        self.qwen = AutoTokenizer.from_pretrained(qwen_path, trust_remote_code=True, local_files_only=True)
        self._cache: dict[str, int] = {}

    def length(self, text: str) -> int:
        cached = self._cache.get(text)
        if cached is not None:
            return cached
        dream_len = len(self.dream(text, add_special_tokens=False)["input_ids"])
        qwen_len = len(self.qwen(text, add_special_tokens=False)["input_ids"])
        value = max(dream_len, qwen_len)
        self._cache[text] = value
        return value


def _representable(row: dict, config: dict, tokens: _Tokenizers) -> bool:
    old = row["memory"]
    gold = row["target"]
    try:
        delta, new = make_delta(old, gold, canon)
    except Exception:
        return False
    chosen = []
    for item in reversed(old):
        if len(chosen) >= config["old_cap"]:
            break
        if tokens.length(_item_text(item)) + 1 > config["slot_width"]:
            if not chosen:
                return False
            break
        chosen.append(item)
    start = len(old) - len(chosen)
    if any(index < start for index in delta["drop"]):
        return False
    if delta["n"] > config["insert_cap"]:
        return False
    if any(tokens.length(_item_text(item)) + 1 > config["slot_width"] for item in new):
        return False
    full = json.dumps([json.loads(_item_text(item)) for item in gold], ensure_ascii=False, separators=(",", ":"))
    plan = json.dumps({"drop": delta["drop"], "n": delta["n"]}, separators=(",", ":"))
    if tokens.length(full) + 1 > config["full_width"]:
        return False
    if tokens.length(plan) + 1 > config["plan_width"]:
        return False
    return True


def _choose_capacity(fit_rows: list[dict], tokens: _Tokenizers, template_len: int) -> dict:
    best = None
    legal = 0
    for values in itertools.product(
        SEARCH["old_cap"],
        SEARCH["insert_cap"],
        SEARCH["slot_width"],
        SEARCH["plan_width"],
        SEARCH["full_width"],
    ):
        config = {
            "old_cap": values[0],
            "insert_cap": values[1],
            "slot_width": values[2],
            "plan_width": values[3],
            "full_width": values[4],
        }
        canvas = max(config["full_width"], config["plan_width"], config["insert_cap"] * config["slot_width"])
        if CONTEXT_CAP - template_len - canvas < SOURCE_RESERVE:
            continue
        legal += 1
        covered = {"T1": [0, 0], "T2": [0, 0]}
        for row in fit_rows:
            covered[row["task"]][1] += 1
            if _representable(row, config, tokens):
                covered[row["task"]][0] += 1
        rates = {
            task: (hits / total if total else 0.0)
            for task, (hits, total) in covered.items()
        }
        if rates["T1"] < 0.90 or rates["T2"] < 0.90:
            continue
        rank = (
            canvas,
            -min(rates.values()),
            tuple(sorted(config.items())),
        )
        if best is None or rank < best[0]:
            best = (rank, config, rates, canvas)
    return {"best": None if best is None else {
        "config": best[1],
        "coverage": best[2],
        "canvas": best[3],
    }, "legal_configs": legal}


def run_e0(vendor: Path, dream_path: str, qwen_path: str) -> dict:
    summary_path = vendor / "alps-v4" / "benchmark_data" / "artifacts" / "build_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if summary.get("dataset_version") != "v4":
        raise SchemaError(f"dataset_version is {summary.get('dataset_version')}")

    rows = []
    counts = {}
    for split in ("examples", "dev", "validation"):
        for task in ("T1", "T2"):
            inputs = load_inputs(vendor, split, task)
            ids = reference_ids(vendor, split, task)
            counts[f"{split}_{task}"] = {"inputs": len(inputs), "references": len(ids)}
            if len(inputs) != EXPECTED_ROWS[split] or len(ids) != EXPECTED_ROWS[split]:
                raise SchemaError(f"unexpected row count for {split} {task}: {len(inputs)}/{len(ids)}")
            if [row["benchmark_id"] for row in inputs] != ids:
                raise SchemaError(f"input and reference ids differ for {split} {task}")
            if split != "validation":
                rows.extend(load_joined(vendor, split, task))
            else:
                # Input-side fields only. Gold stays in the reference file.
                for row in inputs:
                    rows.append(
                        {
                            "split": "validation",
                            "task": task,
                            "benchmark_id": row["benchmark_id"],
                            "session_id": row.get("session_id") or "",
                            "canonical_id": row.get("canonical_id") or "",
                            "input": row.get("input") or {},
                            "memory": [],
                            "target": [],
                            "provenance": "alps-v4-input-only",
                        }
                    )

    dev_rows = [row for row in rows if row["split"] == "dev"]
    replay_failures = []
    for row in dev_rows:
        if row["task"] == "T1":
            old = []
        else:
            old = row["memory"]
        try:
            make_delta(old, row["target"], canon)
        except Exception as exc:
            replay_failures.append({"id": row["benchmark_id"], "task": row["task"], "error": str(exc)})
    replay_checked = len(dev_rows)
    blocked, conflict_pairs = _cross_split_conflicts(rows)
    assignment = assign_splits(rows, blocked_groups=blocked)
    fit_ids = {row_id for row_id, place in assignment.placement.items() if place == "fit"}
    fit_rows = [row for row in dev_rows if f"dev|{row['task']}|{row['benchmark_id']}" in fit_ids]
    # T1 rows joined above have targets. Validation rows were input-only and are not in dev_rows.
    tokens = _Tokenizers(dream_path, qwen_path)
    template = (
        "Maintain reusable memory from the supplied evidence. "
        "Items are [value,label,type,preference_attitude,time_scope,emotion]."
    )
    template_len = tokens.length(template)
    choice = _choose_capacity(fit_rows, tokens, template_len)
    visibility = _evidence_visibility(fit_rows)
    passed = (
        choice["best"] is not None
        and replay_checked == len(dev_rows)
        and not replay_failures
        and visibility["counted"]
    )
    return {
        "status": Status.PASS.value if passed else Status.HOLD.value,
        "dataset_version": "v4",
        "counts": counts,
        "replay_checked": replay_checked,
        "replay_failures": replay_failures,
        "n_fit": len(fit_rows),
        "n_inner_dev": sum(1 for place in assignment.placement.values() if place == "inner_dev"),
        "n_isolated": sum(1 for place in assignment.placement.values() if place == "isolated"),
        "template_tokens": template_len,
        "capacity": choice,
        "cross_split_conflicts": len(conflict_pairs),
        "conflict_pairs": conflict_pairs[:50],
        "evidence_visibility": visibility,
        "placement": assignment.placement,
    }


def _grams(text: str) -> set[str] | None:
    tokens = normalize_text(text).split()
    if len(tokens) < 50:
        return None
    return {" ".join(tokens[i : i + 5]) for i in range(len(tokens) - 4)}


def _cross_split_conflicts(rows: list[dict]) -> tuple[set[str], list[dict]]:
    """Isolate dev groups whose long text nearly duplicates a validation group."""
    group_of = build_groups(rows)
    by_group: dict[str, list[dict]] = {}
    for row in rows:
        by_group.setdefault(group_of[f"{row['split']}|{row['task']}|{row['benchmark_id']}"], []).append(row)
    grams = {}
    split_of = {}
    for key, members in by_group.items():
        text = "\n".join(_dialogue_text(row) for row in members)
        grams[key] = _grams(text)
        split_of[key] = {row["split"] for row in members}
    blocked = set()
    pairs = []
    dev_keys = [key for key, splits in split_of.items() if "dev" in splits and grams[key]]
    val_keys = [key for key, splits in split_of.items() if "validation" in splits and grams[key]]
    for dev_key in dev_keys:
        for val_key in val_keys:
            union = grams[dev_key] | grams[val_key]
            if not union:
                continue
            score = len(grams[dev_key] & grams[val_key]) / len(union)
            if score >= 0.85:
                blocked.add(dev_key)
                pairs.append({"dev_group": dev_key, "validation_group": val_key, "jaccard": round(score, 4)})
    return blocked, pairs


def _evidence_strings(item: dict) -> list[str]:
    evidence = item.get("evidence")
    if isinstance(evidence, str):
        return [evidence]
    if isinstance(evidence, dict):
        texts = []
        if isinstance(evidence.get("text"), str):
            texts.append(evidence["text"])
        for turn in evidence.get("turns") or []:
            if isinstance(turn, dict) and isinstance(turn.get("text"), str):
                texts.append(turn["text"])
        return texts
    return []


def _evidence_visibility(fit_rows: list[dict]) -> dict:
    """Automatic string proxy. This is not a human visibility label."""
    checked = 0
    visible = 0
    missing = 0
    for row in fit_rows:
        if row["task"] != "T2":
            continue
        dialogue = _dialogue_text(row).casefold()
        for item in row["target"]:
            texts = [text.strip() for text in _evidence_strings(item) if text and text.strip()]
            if not texts:
                missing += 1
                continue
            checked += 1
            if any(len(text) >= 12 and text.casefold() in dialogue for text in texts):
                visible += 1
    return {
        "counted": True,
        "method": "automatic_substring_proxy",
        "human_review": "pending",
        "checked_items": checked,
        "visible_items": visible,
        "missing_evidence_text": missing,
        "rate": (visible / checked) if checked else None,
    }
