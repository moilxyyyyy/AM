"""Sealed validation, shared plans, and failure labels."""

from __future__ import annotations

import hashlib
import json


class ProtocolError(RuntimeError):
    pass


class ValidationSeal:
    def __init__(self):
        self.unsealed = False
        self.reason = None

    def validation_gold(self, rows):
        if not self.unsealed:
            raise PermissionError("validation gold is sealed")
        return rows

    def unseal(self, reason: str) -> None:
        if not reason:
            raise ProtocolError("unsealing requires a recorded reason")
        self.unsealed = True
        self.reason = reason


def apply_planner_failure(planner_ok: bool, arms: list[str]) -> dict[str, str]:
    if planner_ok:
        return {arm: "ok" for arm in arms}
    return {arm: "fail" for arm in arms}


def cache_key(method: str, history: str, state: str, config: str) -> str:
    payload = json.dumps(
        {"method": method, "history": history, "state": state, "config": config},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def classify_output(text: str, hit_budget: bool) -> str:
    stripped = text.strip()
    if not stripped:
        return "truncation" if hit_budget else "syntax_error"
    try:
        json.loads(stripped)
    except json.JSONDecodeError:
        return "truncation" if hit_budget else "syntax_error"
    return "ok"
