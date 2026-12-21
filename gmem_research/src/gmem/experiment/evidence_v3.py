"""Automatic evidence localization. A hit is not a YES label."""

from __future__ import annotations

import re
import unicodedata

_SPACE = re.compile(r"\s+")


def _norm_with_map(text: str) -> tuple[str, list[int]]:
    """NFKC, casefold, and whitespace fold, with a map back to original indexes."""
    chars = []
    index_map = []
    pending_space = False
    for index, char in enumerate(text):
        folded = unicodedata.normalize("NFKC", char).casefold()
        for piece in folded:
            if piece.isspace():
                pending_space = True
                continue
            if pending_space and chars:
                chars.append(" ")
                index_map.append(index)
            pending_space = False
            chars.append(piece)
            index_map.append(index)
    return "".join(chars), index_map


def _legacy_norm(text: str) -> str:
    return _SPACE.sub(" ", text.strip().lower())


def evidence_fragments(raw_item: dict) -> list[dict]:
    fragments = []
    evidence = raw_item.get("evidence")
    if isinstance(evidence, dict):
        text = evidence.get("text")
        if isinstance(text, str) and text.strip():
            fragments.append({"text": text, "role": evidence.get("role"), "ids": _ids(evidence)})
        turns = evidence.get("turns")
        if isinstance(turns, list):
            for turn in turns:
                if isinstance(turn, dict) and isinstance(turn.get("text"), str) and turn["text"].strip():
                    fragments.append({"text": turn["text"], "role": turn.get("role"), "ids": _ids(turn)})
                elif isinstance(turn, str) and turn.strip():
                    fragments.append({"text": turn, "role": None, "ids": {}})
    elif isinstance(evidence, str) and evidence.strip():
        fragments.append({"text": evidence, "role": None, "ids": {}})
    extra = raw_item.get("evidence_text")
    if isinstance(extra, str) and extra.strip():
        fragments.append({"text": extra, "role": None, "ids": {}})
    return fragments


def _ids(obj: dict) -> dict:
    keys = ("session_id", "turn_id", "utterance_index", "index", "turn_indices", "role")
    return {key: obj.get(key) for key in keys if key in obj}


def _hits(fragment: str, turns: list[dict], role: str | None) -> list[dict]:
    needle, _ = _norm_with_map(fragment)
    found = []
    if needle == "":
        return found
    for turn in turns:
        if role and turn["role"] != role:
            continue
        hay, mapping = _norm_with_map(turn["text"])
        start = 0
        while True:
            pos = hay.find(needle, start)
            if pos < 0:
                break
            begin = mapping[pos] if mapping else 0
            end_index = pos + len(needle) - 1
            end = mapping[end_index] + 1 if mapping else 0
            found.append({"ref": turn["ref"], "begin": turn["begin"] + begin, "end": turn["begin"] + end, "role": turn["role"]})
            start = pos + 1
    return found


def locate_item(raw_item: dict, view: dict) -> dict:
    fragments = evidence_fragments(raw_item)
    turns = list(view["H"]) + list(view["N"]) + list(view["D"])
    if not fragments:
        ids_only = _ids(raw_item.get("evidence") if isinstance(raw_item.get("evidence"), dict) else {})
        status = "id_only" if ids_only else "missing"
        return {"status": status, "fragments": [], "L": status}
    reports = []
    statuses = []
    for fragment in fragments:
        needle, _ = _norm_with_map(fragment["text"])
        if len(needle.replace(" ", "")) < 4:
            statuses.append("ambiguous")
            reports.append({"text": fragment["text"], "status": "ambiguous", "hits": []})
            continue
        hits = _hits(fragment["text"], turns, fragment.get("role") if isinstance(fragment.get("role"), str) else None)
        if not hits:
            # distinguish omitted: present in the uncut source but not in this view
            statuses.append("unlocated")
            reports.append({"text": fragment["text"], "status": "unlocated", "hits": []})
            continue
        refs = {hit["ref"] for hit in hits}
        if len(hits) > 1 and len(refs) > 1:
            statuses.append("ambiguous")
            reports.append({"text": fragment["text"], "status": "ambiguous", "hits": hits})
            continue
        statuses.append("located")
        reports.append({"text": fragment["text"], "status": "located", "hits": hits})
    if any(status == "ambiguous" for status in statuses):
        label = "ambiguous"
    elif all(status == "located" for status in statuses):
        label = "located"
    elif any(status == "located" for status in statuses):
        label = "partial"
    else:
        label = "unlocated"
    return {"status": label, "fragments": reports, "L": label}


def legacy_fragment_check(new_raw_items: list[dict], new_turns: list[dict], old_turns: list[dict]) -> str:
    fragments = []
    for item in new_raw_items:
        evidence = item.get("evidence")
        if isinstance(evidence, dict):
            text = evidence.get("text")
            if isinstance(text, str) and text.strip():
                fragments.append(text)
            turns = evidence.get("turns")
            if isinstance(turns, list):
                for turn in turns:
                    if isinstance(turn, dict) and isinstance(turn.get("text"), str) and turn["text"].strip():
                        fragments.append(turn["text"])
                    elif isinstance(turn, str) and turn.strip():
                        fragments.append(turn)
    if not fragments:
        return "no_fragment"
    new_texts = [_legacy_norm(turn["text"]) for turn in new_turns]
    union_texts = new_texts + [_legacy_norm(turn["text"]) for turn in old_turns]

    def all_in(texts):
        for fragment in fragments:
            needle = _legacy_norm(fragment)
            if not any(needle in hay for hay in texts):
                return False
        return True

    if all_in(new_texts):
        return "n_all"
    if all_in(union_texts):
        return "union_only"
    return "still_missing"


def mark_omitted(report: dict, source_turns: list[dict], view: dict) -> dict:
    if report["status"] not in {"unlocated", "partial"}:
        return report
    visible_refs = {turn["ref"] for turn in list(view["H"]) + list(view["N"]) + list(view["D"])}
    source_hits = []
    for fragment in report["fragments"]:
        if fragment["status"] != "unlocated":
            continue
        hits = _hits(fragment["text"], source_turns, None)
        source_hits.extend(hits)
    if source_hits and all(hit["ref"] not in visible_refs for hit in source_hits):
        report = dict(report)
        report["status"] = "omitted"
        report["L"] = "omitted"
    return report
