"""§2 eligibility and fairness on synthetic sources with fake tokenizers."""

from __future__ import annotations

import copy

import pytest

from gmem.ab.panel import (
    DataHold,
    check_group_weights,
    eval_sets,
    parity_problems,
    payload_roundtrip,
    qualification_table,
    qualify,
    row_projection,
    schedule_digests,
    shared_training_rows,
)
from gmem.models.length_guard import view_payload
from gmem.models.views_v3 import build_h


class CharTokenizer:
    all_special_tokens = ["<s>"]
    eos_token_id = 1

    def __init__(self, per_char=1.0, lossy=False):
        self.per_char = per_char
        self.lossy = lossy

    def encode(self, text, add_special_tokens=False):
        ids = [ord(c) for c in text]
        if self.per_char >= 1:
            return [i for i in ids for _ in range(int(self.per_char))]
        step = int(round(1 / self.per_char))
        chunks = [text[i : i + step] for i in range(0, len(text), step)]
        self._chunks = getattr(self, "_chunks", {})
        out = []
        for chunk in chunks:
            key = 1000000 + len(self._chunks) if chunk not in self._chunks.values() else next(k for k, v in self._chunks.items() if v == chunk)
            self._chunks[key] = chunk
            out.append(key)
        return out

    def decode(self, ids, skip_special_tokens=True):
        if self.per_char >= 1:
            text = "".join(chr(i) for i in ids[:: int(self.per_char)])
        else:
            text = "".join(self._chunks[i] for i in ids)
        return text.replace("é", "e") if self.lossy else text

    def apply_chat_template(self, messages, tokenize=True, add_generation_prompt=True):
        return self.encode("".join(m["content"] for m in messages))


def toks(**kwargs):
    base = {"ar": CharTokenizer(), "illada": CharTokenizer()}
    base.update(kwargs)
    return base


def item(value, label="l", scope=None):
    return [value, label, scope]


def turn(ref, role, text):
    return {"ref": ref, "role": role, "text": text, "source_turn_id": None, "begin": 0, "end": len(text)}


def source(uid="u1", placement="fit", old=None, h_text="hello", n_text="bye"):
    return {
        "uid": uid, "group_key": "g-" + uid, "split": "dev", "task": "T2", "placement": placement,
        "old_items": old if old is not None else [item("old")],
        "old_dialogue": [turn("H:000000", "user", h_text)],
        "new_dialogue": [turn("N:000000", "user", n_text)],
        "dialogue": [],
    }


def gold_for(n_new, old):
    return list(old) + [item(f"new{i}") for i in range(n_new)]


def keep_of(src, gold, tok):
    keep, I, F, *_ = qualify(src, gold, tok)
    return keep, I, F


def test_both_writers_share_one_decision():
    src = source()
    gold = gold_for(2, src["old_items"])
    assert keep_of(src, gold, toks())[0]
    keep, I, F = keep_of(source(h_text="x" * 4000), gold, toks(illada=CharTokenizer(per_char=2)))
    assert not keep and I == {"ar": 1, "illada": 0}
    keep, _I, F = keep_of(src, src["old_items"] + [item("y" * 120)], toks(ar=CharTokenizer(per_char=0.25)))
    assert not keep and F == {"ar": 1, "illada": 0}
    keep, _I, F = keep_of(src, src["old_items"] + [item("café")], toks(ar=CharTokenizer(lossy=True)))
    assert not keep and F == {"ar": 0, "illada": 1}


def test_fit_and_inner_dev_use_the_same_function_and_other_placements_are_rejected():
    gold = gold_for(1, [item("old")])
    assert keep_of(source(placement="fit"), gold, toks()) == keep_of(source(placement="inner_dev"), gold, toks())
    for bad in ({"placement": "validation"}, {"task": "T1"}, {"split": "validation"}):
        with pytest.raises(DataHold):
            qualify({**source(), **bad}, gold, toks())


def test_injected_review_metadata_changes_nothing():
    src = source()
    gold = gold_for(2, src["old_items"])
    noisy = {**src, "S_cert": "YES", "review_status_v2": "NO", "F_by_arm": {"ar_v1": 0}, "population": "PRIMARY"}
    assert qualify(src, gold, toks())[:3] == qualify(noisy, gold, toks())[:3]
    a = qualification_table([src], {"u1": {"items": gold}}, toks())
    b = qualification_table([noisy], {"u1": {"items": gold}}, toks())
    assert a == b and a[0]["S_assumed"] == "YES_EXPLORATORY_ONLY" and a[0]["S_cert"] == "NOT_REVIEWED"
    assert shared_training_rows([src], {"u1": {"items": gold}}, a) == shared_training_rows([noisy], {"u1": {"items": gold}}, b)


def test_h_view_contains_o_h0_n0_and_any_change_is_visible():
    tok = toks()
    base = source()
    payload_roundtrip(base, tok)
    reference = view_payload(build_h(base), ["<s>"]), build_h(base)["visible_hash"]
    variants = [
        source(n_text="byf"),
        {**base, "new_dialogue": []},
        {**base, "new_dialogue": [turn("N:000000", "user", "by")]},
        {**base, "old_dialogue": base["new_dialogue"], "new_dialogue": base["old_dialogue"]},
        {**base, "old_items": []},
    ]
    for other in variants:
        assert view_payload(build_h(other), ["<s>"]) != reference[0]
        assert build_h(other)["visible_hash"] != reference[1]
    assert keep_of({**base, "old_dialogue": [], "new_dialogue": [], "old_items": []}, [item("a")], tok)[0]


def build_fixture():
    sources, gold = [], {}
    for index, n in enumerate((0, 1, 2, 3, 4, 6)):
        src = source(uid=f"u{index}", old=[item("old"), item("gone")])
        sources.append(src)
        gold[src["uid"]] = {"items": [item("old")] + [item(f"new{index}-{i}") for i in range(n)]}
    table = qualification_table(sources, gold, toks())
    return sources, gold, table


def test_shared_rows_modes_and_weights_for_every_slot_count():
    sources, gold, table = build_fixture()
    assert [r["n"] for r in table] == [0, 1, 2, 3, 4, 6]
    rows = shared_training_rows(sources, gold, table)
    assert sum(r["mode"] == "FILL" for r in rows) == 5 and len(rows) == 17
    check_group_weights(rows)
    for row in rows:
        m = sum(1 for other in rows if other["group_key"] == row["group_key"])
        assert row["weight"] == (1.0 / m) * (len(rows) / 6)
        assert "track_status" not in row and row["S_cert"] == "NOT_REVIEWED"


def test_any_table_tampering_is_detected():
    sources, gold, table = build_fixture()
    rows = [row_projection(r) for r in shared_training_rows(sources, gold, table)]
    assert parity_problems(rows, copy.deepcopy(rows)) == []
    swapped = copy.deepcopy(rows)
    swapped[0], swapped[1] = swapped[1], swapped[0]
    weight = copy.deepcopy(rows)
    weight[3]["weight"] = weight[3]["weight"] * (1 + 1e-15)
    missing_fill = [r for i, r in enumerate(rows) if not (r["mode"] == "FILL" and i < 8)]
    plan = copy.deepcopy(rows)
    plan[2]["plan"]["n"] += 1
    extra = rows + [rows[-1]]
    for tampered in (swapped, weight, missing_fill, plan, extra):
        assert parity_problems(rows, tampered)
    assert schedule_digests(rows) != schedule_digests(weight)
    assert rows != swapped


def test_eval_sets_keep_empty_plans_in_e_only():
    _sources, _gold, table = build_fixture()
    for record in table:
        record["placement"] = "inner_dev"
    sets = eval_sets(table)
    assert len(sets["E"]) == 6 and len(sets["E_plus"]) == 5 and len(sets["E2"]) == 4 and sets["items_total"] == 16
