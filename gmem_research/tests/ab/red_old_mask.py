"""Expected-failure run against the ORIGINAL noise function (test-first evidence).

This is a script, not a pytest module: it asserts the correct behaviour on the
historical ``apply_dlm_noise`` and is expected to raise ``AssertionError``.
The regression suite separately asserts the old wrong signature positively.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cases import CFG, EXPECTED_ACTIVE, EXPECTED_FIXED_IDS, FIXED_DRAWS, FIXED_EXAMPLE, MASK, FakeRNG

from gmem.experiment.h_explore_loss import apply_dlm_noise

rng = FakeRNG(FIXED_DRAWS)
out = apply_dlm_noise(FIXED_EXAMPLE, MASK, rng, CFG)
rng.assert_consumed()
assert [i for i, flag in enumerate(out["active"]) if flag] == EXPECTED_ACTIVE, "active set differs"
assert out["ids"] == EXPECTED_FIXED_IDS, (
    "original apply_dlm_noise: unmasked participating positions are not restored to truth\n"
    f"expected {EXPECTED_FIXED_IDS}\nobserved {out['ids']}"
)
