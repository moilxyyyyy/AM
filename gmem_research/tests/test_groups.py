from gmem.datasets.groups import assign_splits, build_groups, mark_overlaps


def row(split, task, benchmark_id, session, text):
    return {
        "split": split,
        "task": task,
        "benchmark_id": benchmark_id,
        "session_id": session,
        "input": {"dialogue": text},
        "text": text,
    }


def test_same_session_groups_across_tasks_and_empty_string_does_not():
    linked = [
        row("dev", "T1", "a", "sess", "hello from one task"),
        row("dev", "T2", "b", "sess", "hello from the other task"),
    ]
    groups = build_groups(linked)
    assert len(set(groups.values())) == 1
    blank = [
        row("dev", "T1", "a", "", "first"),
        row("dev", "T1", "b", "", "second"),
    ]
    assert len(set(build_groups(blank).values())) == 2


def test_common_short_sentence_is_not_removed():
    rows = [row("dev", "T1", f"id{i}", f"s{i}", "ok thanks") for i in range(10)]
    kept, flagged = mark_overlaps(rows)
    assert len(kept) == 10
    assert flagged == []


def test_cross_split_overlap_is_isolated_and_order_is_stable():
    long = " ".join(f"word{i}" for i in range(60))
    other = " ".join(f"unique{i}" for i in range(60))
    rows = [
        row("validation", "T1", "v", "shared", long),
        row("dev", "T2", "d", "shared", long),
        row("dev", "T1", "free", "other", other),
    ]
    first = assign_splits(rows)
    second = assign_splits(rows)
    assert first.placement["dev|T2|d"] == "isolated"
    assert first.placement["validation|T1|v"] == "validation"
    assert first.placement["dev|T1|free"] in {"fit", "inner_dev"}
    assert first.ordered_ids == second.ordered_ids
