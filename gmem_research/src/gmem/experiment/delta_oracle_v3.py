"""Independent V3 delta oracle.

This module reads raw JSON and recomputes the three-field multiset delta.
It must not import or call the production canonical or delta helpers.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict, deque
from pathlib import Path

_SPACE = re.compile(r"\s+")


def _sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fold(value: str) -> str:
    return _SPACE.sub(" ", value.strip().casefold())


def oracle_key(raw: dict) -> tuple:
    if not isinstance(raw, dict):
        raise ValueError("raw item is not an object")
    value = raw.get("value")
    label = raw.get("label")
    if not isinstance(value, str) or not isinstance(label, str):
        raise ValueError("value or label is not a string")
    scope = raw.get("time_scope", None)
    if scope is None or (isinstance(scope, str) and scope.strip() == ""):
        norm_scope = None
    elif isinstance(scope, str):
        norm_scope = _fold(scope)
    else:
        raise ValueError("time_scope is not a string or null")
    return (_fold(label), _fold(value), norm_scope)


def oracle_delta(old_raw: list, gold_raw: list) -> dict:
    free = defaultdict(deque)
    for index, item in enumerate(old_raw):
        free[oracle_key(item)].append(index)
    unmatched = []
    for encounter, item in enumerate(gold_raw):
        key = oracle_key(item)
        queue = free[key]
        if queue:
            queue.popleft()
        else:
            unmatched.append((encounter, item, key))
    drop = sorted(index for queue in free.values() for index in queue)
    unmatched.sort(key=lambda row: (row[2], row[0]))
    new_items = [
        [item.get("value"), item.get("label"), None if item.get("time_scope") in (None, "") or (isinstance(item.get("time_scope"), str) and item.get("time_scope").strip() == "") else item.get("time_scope")]
        for _, item, _ in unmatched
    ]
    n = len(new_items)
    if n == 0 and not drop:
        kind = "noop"
    elif n and drop:
        kind = "mixed"
    elif n and not drop:
        kind = "add_only"
    else:
        kind = "retire_only"
    return {"drop": drop, "n": n, "new": new_items, "kind": kind}


def _read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _index(rows: list[dict]) -> dict[str, dict]:
    out = {}
    for row in rows:
        key = str(row["benchmark_id"])
        if key in out:
            raise ValueError(f"duplicate benchmark_id {key}")
        out[key] = row
    return out


def _raw_items(row: dict, task: str) -> list:
    gold = row.get("gold")
    if not isinstance(gold, dict):
        raise ValueError("gold is missing")
    items = gold.get("memory_items") if task == "T1" else gold.get("answer")
    if not isinstance(items, list):
        raise ValueError("gold items are missing")
    return items


def _dialogue_sig(turns) -> list:
    return [[turn["role"], turn["text"]] for turn in turns]


def load_dev_pairs(vendor: Path, lock_rows: list[dict]) -> list[dict]:
    data = Path(vendor) / "alps-v4" / "benchmark_data" / "dev"
    t1_in = _index(_read_jsonl(data / "task1" / "model_input.jsonl"))
    t2_in = _index(_read_jsonl(data / "task2" / "model_input.jsonl"))
    t1_gold = _index(_read_jsonl(data / "task1" / "reference_output.jsonl"))
    t2_gold = _index(_read_jsonl(data / "task2" / "reference_output.jsonl"))
    placement = {
        (row["task"], row["benchmark_id"]): row
        for row in lock_rows
        if row["split"] == "dev" and row["task"] == "T2"
    }
    pairs = []
    for benchmark_id, lock in placement.items():
        bid = lock["benchmark_id"]
        t2 = t2_in[bid]
        t1 = t1_in[bid]
        old_raw = t2["input"]["memory"]
        gold_raw = _raw_items(t2_gold[bid], "T2")
        t1_gold_raw = _raw_items(t1_gold[bid], "T1")
        pairs.append(
            {
                "benchmark_id": bid,
                "placement": lock["placement"],
                "group_key": lock["group_id"],
                "old_raw": old_raw,
                "gold_raw": gold_raw,
                "t1_gold_raw": t1_gold_raw,
                "dialogue_match": _dialogue_sig(t1["input"]["dialogue"]) == _dialogue_sig(t2["input"]["old_dialogue"]),
                "memory_match": Counter(oracle_key(item) for item in t1_gold_raw) == Counter(oracle_key(item) for item in old_raw),
                "delta": oracle_delta(old_raw, gold_raw),
            }
        )
    return pairs


def summarize(pairs: list[dict]) -> dict:
    hist = Counter()
    added = retired = add_only = mixed = noop = 0
    for row in pairs:
        delta = row["delta"]
        hist[str(delta["n"])] += 1
        added += delta["n"]
        retired += len(delta["drop"])
        if delta["kind"] == "add_only":
            add_only += 1
        elif delta["kind"] == "mixed":
            mixed += 1
        elif delta["kind"] == "noop":
            noop += 1
    n_exact_2 = hist.get("2", 0)
    n_at_least_2 = sum(count for key, count in hist.items() if int(key) >= 2)
    return {
        "rows": len(pairs),
        "n_hist": dict(hist),
        "added": added,
        "retired": retired,
        "add_only": add_only,
        "mixed": mixed,
        "noop": noop,
        "n_exact_2": n_exact_2,
        "n_at_least_2": n_at_least_2,
        "dialogue_mismatch": sum(not row["dialogue_match"] for row in pairs),
        "memory_mismatch": sum(not row["memory_match"] for row in pairs),
    }


def conservation_ok(dev: dict, fit: dict, inner: dict) -> dict:
    checks = {
        "dev_rows": dev["rows"] == 454,
        "fit_rows": fit["rows"] == 385,
        "inner_rows": inner["rows"] == 69,
        "dev_hist_sum": sum(dev["n_hist"].values()) == dev["rows"],
        "fit_hist_sum": sum(fit["n_hist"].values()) == fit["rows"],
        "inner_hist_sum": sum(inner["n_hist"].values()) == inner["rows"],
        "dev_weighted": sum(int(key) * count for key, count in dev["n_hist"].items()) == dev["added"],
        "fit_weighted": sum(int(key) * count for key, count in fit["n_hist"].items()) == fit["added"],
        "inner_weighted": sum(int(key) * count for key, count in inner["n_hist"].items()) == inner["added"],
        "dev_kinds": dev["add_only"] + dev["mixed"] + dev["noop"] == dev["rows"],
        "fit_kinds": fit["add_only"] + fit["mixed"] + fit["noop"] == fit["rows"],
        "inner_kinds": inner["add_only"] + inner["mixed"] + inner["noop"] == inner["rows"],
        "n8_is_one": int(dev["n_hist"].get("8", 0)) == 1,
    }
    for key in ("added", "retired", "add_only", "mixed", "noop", "n_exact_2", "n_at_least_2"):
        checks[f"sum_{key}"] = fit[key] + inner[key] == dev[key]
    keys = set(dev["n_hist"]) | set(fit["n_hist"]) | set(inner["n_hist"])
    checks["sum_hist"] = all(int(fit["n_hist"].get(key, 0)) + int(inner["n_hist"].get(key, 0)) == int(dev["n_hist"].get(key, 0)) for key in keys)
    checks["ok"] = all(checks.values())
    return checks


def oracle_code_sha256() -> str:
    return _sha_file(Path(__file__))


def input_hashes(vendor: Path, lock_path: Path) -> dict:
    data = Path(vendor) / "alps-v4" / "benchmark_data" / "dev"
    return {
        "split_lock": _sha_file(lock_path),
        "dev_t1_input": _sha_file(data / "task1" / "model_input.jsonl"),
        "dev_t2_input": _sha_file(data / "task2" / "model_input.jsonl"),
        "dev_t1_reference": _sha_file(data / "task1" / "reference_output.jsonl"),
        "dev_t2_reference": _sha_file(data / "task2" / "reference_output.jsonl"),
        "oracle_code": oracle_code_sha256(),
    }
