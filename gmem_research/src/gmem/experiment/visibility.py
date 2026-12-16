"""Evidence visibility against the packed input, plus a pending human sample."""

from __future__ import annotations

import hashlib
import json


def _fragments(item: dict) -> list[dict]:
    evidence = item.get("evidence")
    if evidence is None:
        return []
    if isinstance(evidence, str):
        return [{"text": evidence, "turn_id": None}]
    if isinstance(evidence, dict):
        found = []
        turn_id = evidence.get("turn_id", evidence.get("utterance_index"))
        if isinstance(evidence.get("text"), str):
            found.append({"text": evidence["text"], "turn_id": None if turn_id is None else str(turn_id)})
        for turn in evidence.get("turns") or []:
            if not isinstance(turn, dict):
                continue
            nested = turn.get("turn_id", turn.get("utterance_index"))
            found.append(
                {
                    "text": turn.get("text") or "",
                    "turn_id": None if nested is None else str(nested),
                }
            )
        return found
    return []


def _packed_turns(packed: dict) -> dict[str, dict]:
    parts = packed.get("parts") or {}
    found = {}
    for key in ("dialogue", "old", "new"):
        pack = parts.get(key) or {}
        for turn in pack.get("turns") or []:
            found[str(turn.get("turn_id"))] = turn
        for info in pack.get("omissions") or []:
            turn_id = str(info.get("turn_id"))
            if turn_id in found:
                found[turn_id] = {**found[turn_id], "omission": info}
    return found


def _source_turns(packed: dict) -> list[dict]:
    """Recover original rendered turns from the pre-pack fields when present."""
    return list(packed.get("source_turns") or [])


def judge_fragment(fragment: dict, source_turns: list[dict], packed_turns: dict[str, dict]) -> str:
    text = (fragment.get("text") or "").strip()
    if not text:
        return "missing"
    folded = text.casefold()
    turn_id = fragment.get("turn_id")
    candidates = []
    for turn in source_turns:
        raw = (turn.get("raw_text") or "").casefold()
        same_id = turn_id is not None and str(turn.get("turn_id")) == str(turn_id)
        if same_id or (len(folded) >= 12 and folded in raw):
            candidates.append(turn)
    if not candidates:
        return "undetermined"
    statuses = []
    for turn in candidates:
        visible = packed_turns.get(str(turn["turn_id"]))
        if visible is None:
            statuses.append("invisible")
            continue
        if folded in (visible.get("text") or "").casefold():
            statuses.append("visible")
        else:
            statuses.append("invisible")
    if "visible" in statuses:
        return "visible"
    if all(status == "invisible" for status in statuses):
        return "invisible"
    return "undetermined"


def _item_status(statuses: list[str]) -> str:
    if not statuses or all(status == "missing" for status in statuses):
        return "missing"
    usable = [status for status in statuses if status != "missing"]
    if any(status == "invisible" for status in usable):
        return "invisible"
    if any(status == "undetermined" for status in usable):
        return "undetermined"
    return "visible"


def summarize_visibility(records: list[dict], pilot_seed: int = 42) -> dict:
    fragments = {"visible": 0, "invisible": 0, "undetermined": 0, "missing": 0}
    items = {"visible": 0, "invisible": 0, "undetermined": 0, "missing": 0}
    digest = hashlib.sha256()
    for record in records:
        digest.update(f"{record['task']}|{record['benchmark_id']}|{record.get('packed_text', '')}".encode())
        for item_status, fragment_statuses in record["items"]:
            items[item_status] += 1
            for status in fragment_statuses:
                fragments[status] += 1

    def rate(bucket: dict) -> float | None:
        denominator = bucket["visible"] + bucket["invisible"] + bucket["undetermined"]
        if not denominator:
            return None
        return bucket["visible"] / denominator

    groups = []
    seen = set()
    for record in records:
        group_id = record.get("group_id")
        if group_id in seen:
            continue
        seen.add(group_id)
        groups.append(group_id)
    ranked = sorted(groups, key=lambda group_id: hashlib.sha256(f"{pilot_seed}|{group_id}".encode()).hexdigest())
    return {
        "evidence_total": sum(fragments.values()),
        "fragments": fragments,
        "items": items,
        "fragment_visible_rate": rate(fragments),
        "item_visible_rate": rate(items),
        "visible": fragments["visible"],
        "invisible": fragments["invisible"],
        "undetermined": fragments["undetermined"],
        "missing_evidence_text": fragments["missing"],
        "visible_rate": rate(fragments),
        "visibility_method": "packed_input_turn_alignment",
        "packed_input_hash": digest.hexdigest(),
        "human_review": "pending",
        "provisional": True,
        "human_sample_groups": ranked[:60],
        "counted": bool(records),
    }


def visibility_records(fit_rows: list[dict], detailed: list[dict], group_of: dict[str, str]) -> list[dict]:
    by_id = {(row["task"], row["benchmark_id"]): row for row in detailed}
    records = []
    for row in fit_rows:
        detail = by_id[(row["task"], row["benchmark_id"])]
        packed = detail["packed"]
        # Source turns are not stored on the packed result. Rebuild ids from source_turn_ids
        # and the original payload through the caller-supplied source_turns.
        source_turns = detail.get("source_turns") or []
        packed_turns = _packed_turns(packed)
        item_rows = []
        for item in row.get("target") or []:
            fragments = _fragments(item)
            statuses = [judge_fragment(fragment, source_turns, packed_turns) for fragment in fragments]
            item_rows.append((_item_status(statuses), statuses, fragments))
        records.append(
            {
                "task": row["task"],
                "benchmark_id": row["benchmark_id"],
                "group_id": group_of.get(f"dev|{row['task']}|{row['benchmark_id']}"),
                "packed_text": packed.get("text") or "",
                "items": [(status, statuses) for status, statuses, _fragments in item_rows],
                "detail": item_rows,
                "packed_turns": packed_turns,
            }
        )
    return records


def human_review_rows(records: list[dict], sample_groups: list[str]) -> list[dict]:
    wanted = set(sample_groups)
    rows = []
    for record in records:
        if record.get("group_id") not in wanted:
            continue
        visible_ids = sorted(record["packed_turns"])
        for index, (status, statuses, fragments) in enumerate(record["detail"]):
            for fragment, fragment_status in zip(fragments, statuses):
                rows.append(
                    {
                        "group_id": record["group_id"],
                        "benchmark_id": record["benchmark_id"],
                        "task": record["task"],
                        "item_index": index,
                        "evidence_text": fragment.get("text"),
                        "original_turn_id": fragment.get("turn_id"),
                        "visible_turn_ids": visible_ids,
                        "fragment_status": fragment_status,
                        "item_status": status,
                        "audit_label": "PENDING",
                    }
                )
    return rows


def dumps_review(rows: list[dict]) -> str:
    return "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
