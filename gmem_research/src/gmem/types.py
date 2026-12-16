"""Shared constants. Exit codes and statuses match the task contract."""

from enum import Enum

PROTOCOL = "gmem-2.0"
CANON_FIELDS = (
    "label",
    "value",
    "type",
    "preference_attitude",
    "time_scope",
    "emotion",
)
LEARN_FIELDS = (
    "value",
    "label",
    "type",
    "preference_attitude",
    "time_scope",
    "emotion",
)
TARGET_MODULES = (
    "q_proj",
    "k_proj",
    "v_proj",
    "o_proj",
    "gate_proj",
    "up_proj",
    "down_proj",
)
HIDDEN_WRITER_FIELDS = frozenset(
    {
        "gold",
        "answer",
        "has_answer",
        "benchmark_id",
        "question_type",
        "question",
        "hidden_evidence",
        "private_gold",
        "privileged",
    }
)


class Status(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    PASS = "PASS"
    HOLD = "HOLD"
    STOP = "STOP"
    BLOCKED = "BLOCKED"
    DONE = "DONE"


class ExitCode:
    OK = 0
    PROTOCOL = 2
    MISSING = 3
    STOP = 4
    FAULT = 5
