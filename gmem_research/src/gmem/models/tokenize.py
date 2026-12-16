"""Paired local tokenizers. Length is the longer of Dream and Qwen."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path


class ChatTemplateError(RuntimeError):
    pass


def _as_ids(value) -> list[int]:
    if hasattr(value, "input_ids"):
        value = value["input_ids"] if not hasattr(value, "input_ids") else value.input_ids
    if hasattr(value, "tolist"):
        value = value.tolist()
    if value and isinstance(value[0], list):
        value = value[0]
    return list(value)


class DualTokenizer:
    """Cache token lengths and chat-template lengths for both local models."""

    def __init__(self, dream, qwen, identity: dict):
        self.dream = dream
        self.qwen = qwen
        self.identity = identity
        self._cache: dict[str, int] = {}
        self._chat_cache: dict[tuple, int] = {}
        self.chat_calls = 0

    @classmethod
    def load(cls, dream_path: str, qwen_path: str) -> "DualTokenizer":
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        from transformers import AutoTokenizer

        dream = AutoTokenizer.from_pretrained(dream_path, trust_remote_code=True, local_files_only=True)
        qwen = AutoTokenizer.from_pretrained(qwen_path, trust_remote_code=True, local_files_only=True)
        identity = {
            "dream": _identity(Path(dream_path), dream),
            "qwen": _identity(Path(qwen_path), qwen),
        }
        missing = [name for name, item in identity.items() if not item["chat_template_present"]]
        if missing:
            raise ChatTemplateError("tokenizer has no chat_template: " + ",".join(missing))
        return cls(dream, qwen, identity)

    def length(self, text: str) -> int:
        if not text:
            return 0
        cached = self._cache.get(text)
        if cached is None:
            cached = max(self._length_one(self.dream, text), self._length_one(self.qwen, text))
            self._cache[text] = cached
        return cached

    def chat_length(self, mode: str, old_page: str, evidence: str) -> int:
        from gmem.models.prompts import build_messages

        key = (mode, old_page, evidence)
        cached = self._chat_cache.get(key)
        if cached is None:
            messages = build_messages(mode, old_page, evidence)
            cached = max(self._chat_one(self.dream, messages), self._chat_one(self.qwen, messages))
            self._chat_cache[key] = cached
            self.chat_calls += 1
        return cached

    def _length_one(self, tokenizer, text: str) -> int:
        encoded = tokenizer.encode(text, add_special_tokens=False)
        return len(_as_ids(encoded))

    def _chat_one(self, tokenizer, messages: list[dict]) -> int:
        rendered = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        return len(_as_ids(rendered))


def _identity(path: Path, tokenizer) -> dict:
    names = (
        "config.json",
        "tokenizer_config.json",
        "tokenizer.json",
        "special_tokens_map.json",
        "vocab.json",
        "merges.txt",
        "generation_config.json",
    )
    files = {}
    for name in names:
        file = path / name
        if not file.is_file():
            continue
        data = file.read_bytes()
        files[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    template = getattr(tokenizer, "chat_template", None) or ""
    return {
        "path": str(path),
        "class": type(tokenizer).__name__,
        "chat_template_present": bool(template),
        "chat_template_sha256": hashlib.sha256(template.encode("utf-8")).hexdigest() if template else None,
        "files": files,
    }
