"""Load and freeze the matched-training YAML. Unknown keys are rejected."""

from __future__ import annotations

from pathlib import Path

import yaml

from gmem.fixv3_fo.io_safe import require

EXPECTED = {
    "protocol": "FIXV3_FO_MATCHED_V1",
    "run": "fixv3_fo_matched_01",
    "base_commit": "edd3aa7e658960f3ad2254708387782b0ffbd847",
    "arms": ["MIX", "FO"],
    "review": False,
    "next_allowed": "REPORT_ONLY",
}


def load_config(path) -> dict:
    text = Path(path).read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    require(isinstance(data, dict), "HOLD_DATA", "config type")
    for key, value in EXPECTED.items():
        require(data.get(key) == value, "HOLD_DATA", f"config {key}")
    require(data["training"]["total_steps"] == 174 and data["training"]["pilot_end"] == 4, "HOLD_DATA", "steps")
    require(data["training"]["denominator"] == "parent_real_n", "HOLD_DATA", "denominator")
    require(data["decode"]["mode"] == "joint" and data["decode"]["steps"] == 64, "HOLD_DATA", "decode")
    require(data["model"]["vocab"] == 155136 and data["model"]["mask"] == 5 and data["model"]["eos"] == 2, "HOLD_DATA", "ids")
    return data
