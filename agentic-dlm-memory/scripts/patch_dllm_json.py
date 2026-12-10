#!/usr/bin/env python3
"""Teach dLLM's SFT loader to read a local JSONL directory. Idempotent."""

from __future__ import annotations

import sys
from pathlib import Path

HELPER = '''
def _is_local_json_dataset(path: str) -> bool:
    import os

    if os.path.isdir(path):
        for split in ("train", "test", "validation", "dev"):
            for ext in (".jsonl", ".json"):
                if os.path.exists(os.path.join(path, split + ext)):
                    return True
        return False
    return path.endswith(".json") or path.endswith(".jsonl")


def _load_local_json_dataset(path: str):
    import os

    from datasets import load_dataset

    if os.path.isdir(path):
        files = {}
        for split in ("train", "test", "validation", "dev"):
            for ext in (".jsonl", ".json"):
                candidate = os.path.join(path, split + ext)
                if os.path.exists(candidate):
                    key = "test" if split == "dev" else split
                    files[key] = candidate
                    break
        if not files:
            raise FileNotFoundError(path)
        return load_dataset("json", data_files=files)
    return load_dataset("json", data_files=path)


'''

OLD = "        else:\n            ds = load_dataset(dataset_name_or_path)\n"
NEW = (
    "        elif _is_local_json_dataset(dataset_name_or_path):\n"
    "            ds = _load_local_json_dataset(dataset_name_or_path)\n"
    "        else:\n"
    "            ds = load_dataset(dataset_name_or_path)\n"
)


def main() -> None:
    root = Path(sys.argv[1])
    path = root / "dllm" / "data" / "utils.py"
    text = path.read_text(encoding="utf-8")
    if "_load_local_json_dataset" in text:
        print(f"already patched: {path}")
        return
    needle = "logger = get_default_logger(__name__)\n"
    if needle not in text or OLD not in text:
        raise SystemExit(f"unexpected dllm data utils layout: {path}")
    text = text.replace(needle, needle + HELPER, 1)
    text = text.replace(OLD, NEW, 1)
    path.write_text(text, encoding="utf-8")
    print(f"patched: {path}")


if __name__ == "__main__":
    main()
