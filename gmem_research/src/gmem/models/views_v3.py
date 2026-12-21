"""Deterministic D/N/H/C/R/B2 views. Core O is never truncated to eight items."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

from gmem.datasets.alps_v3 import public_dialogue
from gmem.state.wire import dumps, dumps_sorted

_TOKEN = re.compile(r"[a-z0-9_]+|[\u3400-\u9fff]|[^\W\d_]+")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _spans(turns: list[dict]) -> list[dict]:
    return [
        {
            "ref": turn["ref"],
            "role": turn["role"],
            "begin": turn["begin"],
            "end": turn["end"],
            "text": turn["text"],
        }
        for turn in turns
    ]


def _view(source: dict, kind: str, old, history, new, dialogue, cap: int, omitted=None, complete=True) -> dict:
    spans = _spans(history) + _spans(new) + _spans(dialogue)
    body = {"O": old, "spans": spans, "kind": kind}
    return {
        "uid": source["uid"],
        "group_key": source["group_key"],
        "task": source["task"],
        "kind": kind,
        "O": old,
        "H": history,
        "N": new,
        "D": dialogue,
        "spans": spans,
        "omitted": omitted or [],
        "cap": cap,
        "complete": complete,
        "visible_hash": _sha(dumps_sorted(body)),
    }


def build_d(source: dict, cap: int = 8192) -> dict:
    return _view(source, "D", [], [], [], list(source["dialogue"]), cap)


def build_n(source: dict, cap: int = 8192) -> dict:
    return _view(source, "N", list(source["old_items"]), [], list(source["new_dialogue"]), [], cap)


def build_h(source: dict, cap: int = 8192) -> dict:
    return _view(
        source,
        "H",
        list(source["old_items"]),
        list(source["old_dialogue"]),
        list(source["new_dialogue"]),
        [],
        cap,
    )


def tokenize_bm25(text: str) -> list[str]:
    return _TOKEN.findall(text.casefold())


def _encode_len(tokenizer, text: str) -> int:
    return len(tokenizer.encode(text, add_special_tokens=False))


def chunk_turn(turn: dict, tokenizer, limit: int = 128) -> list[dict]:
    text = turn["text"]
    if text == "":
        return []
    chunks = []
    start = 0
    while start < len(text):
        lo, hi = start + 1, len(text)
        best = start + 1
        while lo <= hi:
            mid = (lo + hi) // 2
            piece = text[start:mid]
            if _encode_len(tokenizer, piece) <= limit:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        piece = text[start:best]
        if _encode_len(tokenizer, piece) > limit:
            raise ValueError("single character exceeds chunk limit")
        chunks.append(
            {
                "ref": turn["ref"],
                "role": turn["role"],
                "begin": turn["begin"] + start,
                "end": turn["begin"] + best,
                "text": piece,
                "turn_index": int(turn["ref"].split(":")[1]),
            }
        )
        start = best
    rebuilt = "".join(chunk["text"] for chunk in chunks)
    if rebuilt != text:
        raise ValueError("chunk reconstruction lost characters")
    return chunks


def _bm25_scores(chunks: list[dict], query: str) -> list[float]:
    docs = [tokenize_bm25(chunk["text"]) for chunk in chunks]
    q_terms = []
    seen = set()
    for term in tokenize_bm25(query):
        if term not in seen:
            seen.add(term)
            q_terms.append(term)
    n_docs = len(docs)
    if n_docs == 0:
        return []
    avgdl = sum(len(doc) for doc in docs) / n_docs
    df = Counter()
    for doc in docs:
        df.update(set(doc))
    scores = []
    for doc in docs:
        tf = Counter(doc)
        dl = len(doc) or 1
        score = 0.0
        for term in q_terms:
            if term not in tf:
                continue
            idf = math.log(1 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            weight = tf[term] * 2.2 / (tf[term] + 1.2 * (0.25 + 0.75 * dl / (avgdl or 1)))
            score += idf * weight
        scores.append(score)
    return scores


def _c_order(chunks: list[dict]) -> list[int]:
    return sorted(range(len(chunks)), key=lambda i: (chunks[i]["turn_index"], chunks[i]["begin"]), reverse=True)


def _history_cost(tokenizer, turns: list[dict]) -> int:
    filled = _encode_len(tokenizer, dumps(public_dialogue(turns)))
    empty = _encode_len(tokenizer, dumps([]))
    return filled - empty


def _merge_selected(chunks: list[dict]) -> list[dict]:
    ordered = sorted(chunks, key=lambda chunk: (chunk["turn_index"], chunk["begin"]))
    merged = []
    for chunk in ordered:
        if (
            merged
            and merged[-1]["ref"] == chunk["ref"]
            and merged[-1]["end"] == chunk["begin"]
            and merged[-1]["role"] == chunk["role"]
        ):
            merged[-1] = dict(merged[-1])
            merged[-1]["end"] = chunk["end"]
            merged[-1]["text"] += chunk["text"]
        else:
            merged.append(
                {
                    "ref": chunk["ref"],
                    "role": chunk["role"],
                    "text": chunk["text"],
                    "source_turn_id": None,
                    "begin": chunk["begin"],
                    "end": chunk["end"],
                }
            )
    return merged


def _prefix_fit(text: str, tokenizer, budget_fn, suffix: bool) -> str:
    if text == "":
        return ""
    # Longest feasible slice. Binary search assumes a longer slice is not cheaper;
    # the chosen length is then checked downward so the result stays the longest fit.
    lo, hi = 1, len(text)
    best = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        piece = text[-mid:] if suffix else text[:mid]
        if budget_fn(piece):
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    while best < len(text):
        piece = text[-(best + 1):] if suffix else text[: best + 1]
        if not budget_fn(piece):
            break
        best += 1
    if best == 0:
        return ""
    return text[-best:] if suffix else text[:best]


def pack_history(source: dict, kind: str, tokenizer, budget: int) -> dict:
    history = list(source["old_dialogue"])
    chunks = []
    for turn in history:
        chunks.extend(chunk_turn(turn, tokenizer))
    query = "".join(turn["role"] + turn["text"] for turn in source["new_dialogue"])
    if kind == "C":
        order = _c_order(chunks)
    elif kind == "R":
        scores = _bm25_scores(chunks, query)
        c_rank = {index: rank for rank, index in enumerate(_c_order(chunks))}
        if not query.strip() or not scores or all(score == 0 for score in scores):
            order = _c_order(chunks)
        else:
            order = sorted(range(len(chunks)), key=lambda i: (-scores[i], c_rank[i]))
    else:
        raise ValueError(kind)

    selected: list[dict] = []

    def current_turns(extra=None):
        items = list(selected)
        if extra is not None:
            items.append(extra)
        return _merge_selected(items)

    def fits(turns):
        return _history_cost(tokenizer, turns) <= budget

    for index in order:
        chunk = dict(chunks[index])
        trial = current_turns(chunk)
        if fits(trial):
            selected.append(chunk)
            continue
        suffix = kind == "C"

        def budget_fn(piece, base=chunk):
            partial = dict(base)
            if suffix:
                partial["text"] = piece
                partial["begin"] = base["end"] - len(piece)
            else:
                partial["text"] = piece
                partial["end"] = base["begin"] + len(piece)
            return fits(current_turns(partial))

        piece = _prefix_fit(chunk["text"], tokenizer, budget_fn, suffix=suffix)
        if piece:
            partial = dict(chunk)
            if suffix:
                partial["text"] = piece
                partial["begin"] = chunk["end"] - len(piece)
            else:
                partial["text"] = piece
                partial["end"] = chunk["begin"] + len(piece)
            selected.append(partial)
        break
    turns = _merge_selected(selected)
    omitted = []
    visible = {(turn["ref"], turn["begin"], turn["end"]) for turn in turns}
    for turn in history:
        covered = any(ref == turn["ref"] for ref, _, _ in visible)
        if not covered:
            omitted.append(turn["ref"])
    view = _view(source, kind, list(source["old_items"]), turns, list(source["new_dialogue"]), [], 8192, omitted, complete=False)
    view["history_tokens"] = _history_cost(tokenizer, turns)
    view["zero_extra"] = len(turns) == 0
    view["rank"] = order
    return view


def build_cr(source: dict, tokenizer, extra_cap: int = 1024) -> tuple[dict, dict]:
    packed_c = pack_history(source, "C", tokenizer, extra_cap)
    packed_r = pack_history(source, "R", tokenizer, extra_cap)
    shared = min(packed_c["history_tokens"], packed_r["history_tokens"])
    packed_c = pack_history(source, "C", tokenizer, shared)
    packed_r = pack_history(source, "R", tokenizer, shared)
    packed_c["shared_cap"] = shared
    packed_r["shared_cap"] = shared
    packed_c["identical"] = packed_c["visible_hash"] == packed_r["visible_hash"]
    packed_r["identical"] = packed_c["identical"]
    return packed_c, packed_r


def _suffix_turns(turns: list[dict], tokenizer, budget: int, render) -> tuple[list[dict], bool]:
    """Keep chronological order. Prefer later turns. A failed turn may keep a suffix."""
    chosen: list[dict] = []
    overflow = False
    for turn in reversed(turns):
        trial = [turn] + chosen
        if _encode_len(tokenizer, render(trial)) <= budget:
            chosen = trial
            continue
        text = turn["text"]

        def fits_suffix(piece, base=turn, kept=chosen):
            partial = dict(base)
            partial["text"] = piece
            partial["begin"] = base["end"] - len(piece)
            return _encode_len(tokenizer, render([partial] + kept)) <= budget

        best = _prefix_fit(text, tokenizer, fits_suffix, suffix=True)
        if best:
            partial = dict(turn)
            partial["text"] = best
            partial["begin"] = turn["end"] - len(best)
            chosen = [partial] + chosen
        overflow = True
        break
    return chosen, overflow


def build_b2(source: dict, tokenizer, cap: int = 2048) -> dict:
    if source["task"] == "T1":
        def render(turns):
            return dumps(public_dialogue(turns))

        kept, overflow = _suffix_turns(list(source["dialogue"]), tokenizer, cap, render)
        view = _view(source, "B2", [], [], [], kept, cap, complete=not overflow)
        view["old_overflow"] = False
        return view

    old = list(source["old_items"])
    old_text = dumps(old)
    if _encode_len(tokenizer, old_text) > cap:
        view = _view(source, "B2", old, [], [], [], cap, complete=False)
        view["old_overflow"] = True
        return view

    def render_n(turns):
        return dumps({"O": old, "N": public_dialogue(turns)})

    new_kept, _ = _suffix_turns(list(source["new_dialogue"]), tokenizer, cap, render_n)
    remain_base = _encode_len(tokenizer, render_n(new_kept))

    def render_h(turns):
        return dumps({"O": old, "H": public_dialogue(turns), "N": public_dialogue(new_kept)})

    history_budget = cap
    history_kept, _ = _suffix_turns(list(source["old_dialogue"]), tokenizer, history_budget, render_h)
    view = _view(source, "B2", old, history_kept, new_kept, [], cap, complete=False)
    view["old_overflow"] = False
    view["base_tokens"] = remain_base
    return view
