from gmem.models.sampler_v3 import run_infill, schedule


def test_joint_and_serial_use_the_same_forward_budget():
    joint = schedule(3, 4, 16, "joint")
    serial = schedule(3, 4, 16, "serial")
    assert joint == [((0, 1, 2), 12)]
    assert sum(rounds for _, rounds in serial) == 12
    wide = schedule(2, 96, 16, "serial")
    assert sum(rounds for _, rounds in wide) == 16
    natural = schedule(3, 4, 16, "serial_natural")
    assert sum(rounds for _, rounds in natural) == 12


def test_single_slot_joint_matches_serial():
    ids = [1, 9, 9, 2]
    slots = [[1, 2]]

    def aligned(current):
        logits = []
        for index, token in enumerate(current):
            row = [0.0] * 12
            row[3 + (index % 3)] = 5.0
            logits.append(row)
        return logits

    def choose(row):
        best = max(range(len(row)), key=lambda i: (row[i], -i))
        return (0.0, best)

    joint, _ = run_infill(ids, slots, 9, 4, "joint", aligned, choose)
    serial, _ = run_infill(ids, slots, 9, 4, "serial", aligned, choose)
    assert joint == serial
    assert 9 not in joint[1:3]


def test_future_slot_stays_masked_during_serial_step():
    ids = [7, 9, 9, 8, 9, 9]
    slots = [[1, 2], [4, 5]]
    seen = []

    def aligned(current):
        seen.append(list(current))
        return [[0.0, 1.0] + [0.0] * 8 for _ in current]

    def choose(row):
        return (0.1, 1)

    run_infill(ids, slots, 9, 4, "serial", aligned, choose)
    # the first serial phase may only edit slot 0; slot 1 stays masked
    assert seen[0][4] == 9 and seen[0][5] == 9
