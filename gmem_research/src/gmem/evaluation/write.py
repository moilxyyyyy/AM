"""Strict and official write scores.

An illegal prediction is stored for the official file as an empty item list.
Its strict score is zero. A missing canonical field fails before either number
is returned.
"""

from __future__ import annotations

from gmem.state.canonical import canon
from gmem.state.multiset import official_state_f1, write_scores


class ScoreError(ValueError):
    pass


def score_prediction(old, gold, pred, valid: bool) -> dict:
    for item in list(old) + list(gold) + (list(pred) if valid else []):
        canon(item)
    official_pred = list(pred) if valid else []
    official = official_state_f1(official_pred, gold, canon)
    strict = official_state_f1(pred, gold, canon) if valid else 0.0
    row = write_scores(old, gold, pred if valid else [], valid, canon)
    row["official_f1"] = official
    row["strict_f1"] = strict
    row["valid"] = valid
    return row
