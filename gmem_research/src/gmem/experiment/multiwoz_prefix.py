"""MultiWOZ prefix construction from create_data.py field order.

On turn t, ``system_transcript`` is the previous system response and
``transcript`` is the current user utterance. The target turn's own system
response appears only as the next turn's ``system_transcript``.
"""

from __future__ import annotations

import hashlib

from gmem.state.wire import dumps


def transcript_prefix(dialogue: list[dict], turn_idx: int) -> list[list[str]]:
    turns = []
    for turn in dialogue:
        current = turn.get("turn_idx")
        if current is None or current > turn_idx:
            break
        system = turn.get("system_transcript") or ""
        user = turn.get("transcript") or ""
        # system_transcript on this record is strictly earlier than this user utterance.
        if system:
            turns.append(["system", system])
        if user:
            turns.append(["user", user])
        if current == turn_idx:
            break
    return turns


def prefix_hash(payload: dict) -> str:
    return hashlib.sha256(dumps(payload).encode("utf-8")).hexdigest()
