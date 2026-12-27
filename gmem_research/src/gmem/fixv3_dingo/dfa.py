"""Isolated vendor copy, the V3 slot automaton and its lock record."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from gmem.fixv3_dingo.util import Hold, git, git_bytes, require, sha_bytes, sha_file

VENDOR_PREFIX = "gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/"
COPY_FILES = ("dingo_fill.py", "schema_regex.json")
HISTORICAL = {"num_states": 53, "edges": 970035}


def vendor_files(ctx) -> list[str]:
    names = git(ctx.root, "ls-files", "--", VENDOR_PREFIX + "vendor/DINGO/src").split()
    return sorted(names + [VENDOR_PREFIX + n for n in COPY_FILES])


def build_copy(ctx) -> dict:
    """Export the BASE blobs into W/vendor_copy; refuse links, caches and foreign files."""
    dest = ctx.w / "vendor_copy"
    if dest.exists():
        shutil.rmtree(dest)
    record = {}
    for rel in vendor_files(ctx):
        mode, _kind, blob = git(ctx.root, "ls-tree", ctx.cfg["base_commit"], "--", rel).split()[:3]
        require(mode in ("100644", "100755"), "HOLD_PARENT", f"link or unusual mode {rel}")
        data = git_bytes(ctx.root, "cat-file", "blob", blob)
        require(sha_file(ctx.root / rel) == sha_bytes(data), "HOLD_PARENT", f"worktree differs from BASE: {rel}")
        require(not rel.endswith((".dill", ".pyc", ".so")), "HOLD_PARENT", rel)
        out = dest / rel[len(VENDOR_PREFIX):]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        record[rel] = {"blob": blob, "sha256": sha_bytes(data)}
    return record


def check_copy(ctx, record: dict) -> None:
    dest = ctx.w / "vendor_copy"
    for rel, info in record.items():
        p = dest / rel[len(VENDOR_PREFIX):]
        require(p.is_file() and not p.is_symlink() and sha_file(p) == info["sha256"], "HOLD_DFA", f"copy changed: {rel}")
    extra = [p for p in dest.rglob("*.py") if (VENDOR_PREFIX + p.relative_to(dest).as_posix()) not in record]
    require(not extra, "HOLD_DFA", f"foreign python files in copy: {extra[:3]}")


def activate(ctx) -> Path:
    """Put the copy first on sys.path and verify where the vendor modules come from."""
    import importlib

    root = ctx.w / "vendor_copy"
    src = root / "vendor" / "DINGO" / "src"
    for p in (str(src), str(root)):
        if p in sys.path:
            sys.path.remove(p)
        sys.path.insert(0, p)
    for name in ("dfa", "tokenization", "models.constrained_decode", "models.viterbi", "models.cuda_viterbi", "rust_dfa"):
        mod = importlib.import_module(name)
        origin = Path(getattr(mod, "__file__", "") or "").resolve()
        if name == "rust_dfa":
            import importlib.machinery

            exts = [f for f in origin.parent.iterdir() if f.name.endswith(tuple(importlib.machinery.EXTENSION_SUFFIXES))]
            require(len(exts) == 1 and hasattr(mod, "RegexDFA"), "HOLD_ENV", f"rust_dfa is not the compiled extension: {origin}")
            mod.RegexDFA().initialize("a(b|c)*d")
        else:
            require(origin.is_relative_to(src.resolve()), "HOLD_DFA", f"{name} imported from {origin}")
    return src


def tokenizer(ctx):
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(str(ctx.model), local_files_only=True, trust_remote_code=True)
    if getattr(tok, "truncation", False):
        tok.truncation = False
    return tok


def edge_digest(store) -> str:
    import hashlib

    h = hashlib.sha256()
    for name in ("edge_src", "edge_dst", "edge_tok"):
        t = getattr(store, name).detach().cpu().contiguous()
        h.update(t.numpy().astype("<i8").tobytes())
    return h.hexdigest()


def build_store(ctx, tok, allow_build: bool):
    """Load the run's own cache; only the CPU owner may build it the first time."""
    import dfa as vendor_dfa
    from tokenization import get_mask_token_id

    pattern = json.loads((ctx.w / "vendor_copy" / "schema_regex.json").read_text(encoding="utf-8"))["value_label_time_scope"]
    store = vendor_dfa.DFAMatrixStore("hfill_value_label_time_scope")
    cached, _ = store.load(pattern, 0, tok)
    if cached is None:
        require(allow_build, "HOLD_DFA", "DFA cache missing; workers may only read the verified cache")
        store = store.build(pattern, 0, tok)
    else:
        store = cached
    require(tok.convert_tokens_to_ids("<[MASK]>") == get_mask_token_id(tok) == store.mask_token_id == 5, "HOLD_DFA", "mask id")
    require(tok.eos_token_id == 2 == store.eos_token_id, "HOLD_DFA", "eos id")
    return store


def describe(ctx, store, tok) -> dict:
    from tokenization import tokenizer_preprocessing

    pre = tokenizer_preprocessing(tok)
    edges = int(store.edge_tok.numel())
    rec = {
        "pattern": store.pattern, "tokenizer_fingerprint": pre.fingerprint, "eot_id": pre.eot_id,
        "eos_id": tok.eos_token_id, "mask_id": store.mask_token_id, "vocab_size": len(tok),
        "initial_state": int(store.initial_state), "final_states": [int(s) for s in store.final_states],
        "num_states": int(store.num_states), "edges": edges, "mask_edges": int((store.edge_tok == 5).sum().item()),
        "edge_sha256": edge_digest(store), "cache_file": Path(store.fpath).name, "cache_sha256": sha_file(store.fpath),
        "historical_reference": HISTORICAL,
    }
    if rec["num_states"] != HISTORICAL["num_states"] or edges != HISTORICAL["edges"]:
        raise Hold("HOLD_DFA", f"graph differs from the historical reference: {rec['num_states']} states, {edges} edges", rec)
    return rec


def check_locked(store, lock: dict) -> None:
    require(int(store.num_states) == lock["num_states"] and int(store.edge_tok.numel()) == lock["edges"] and edge_digest(store) == lock["edge_sha256"], "HOLD_DFA", "worker graph differs from the lock")
    require(sha_file(store.fpath) == lock["cache_sha256"], "HOLD_DFA", "DFA cache changed")
