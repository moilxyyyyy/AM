"""Independent V3 and V1 scorers. The official six-field scorer is not used here."""

from __future__ import annotations

from collections import Counter

from gmem.state.multiset import f1, write_scores
from gmem.state.schema_v3 import canon_v1, canon_v3


def _field_counter(items: list, index: int, fold) -> Counter:
    values = []
    for item in items:
        value = item[index]
        values.append(None if value is None else fold(value))
    return Counter(values)


def score_v3(old, gold, pred, valid: bool) -> dict:
    base = write_scores(old, gold, pred, valid, canon_v3)
    if not valid:
        fields = {name: 0.0 for name in ("value", "label", "time_scope")}
        exact = 0
    else:
        from gmem.state.schema_v3 import fold_text

        fields = {
            "value": f1(_field_counter(pred, 0, fold_text), _field_counter(gold, 0, fold_text)),
            "label": f1(_field_counter(pred, 1, fold_text), _field_counter(gold, 1, fold_text)),
            "time_scope": f1(_field_counter(pred, 2, lambda value: value if value is None else fold_text(value)), _field_counter(gold, 2, lambda value: value if value is None else fold_text(value))),
        }
        exact = int(Counter(map(canon_v3, pred)) == Counter(map(canon_v3, gold)))
    base["field_f1"] = fields
    base["triple_exact"] = exact
    base["arm"] = "value_label_time_scope"
    return base


def score_v1(old, gold, pred, valid: bool) -> dict:
    base = write_scores(old, gold, pred, valid, canon_v1)
    base["value_exact"] = int(valid and Counter(map(canon_v1, pred)) == Counter(map(canon_v1, gold)))
    base["arm"] = "value_only"
    return base
