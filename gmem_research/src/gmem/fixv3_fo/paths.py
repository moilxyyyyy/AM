"""Repository paths for FIXV3_FO_MATCHED_V1."""

from __future__ import annotations

from pathlib import Path

BASE = "edd3aa7e658960f3ad2254708387782b0ffbd847"
DELETED = "DLM_Generative_Memory_H_Exploratory_Track_Progress_20261224.md"
SEQS19 = [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]
EVENT_SEQS = [2, 12, 13, 16, 19, 20, 21, 28, 41, 42, 43, 45, 46, 50]
M13 = [2, 12, 13, 16, 19, 20, 21, 28, 41, 43, 45, 46, 50]
INFER_PILOT = [1, 8, 38, 49]


class Paths:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.pkg = self.root / "gmem_research"
        self.a = self.root / "experiment_artifacts/ab_maskfix_12"
        self.b = self.root / "experiment_artifacts/ab_maskfix_b13"
        self.l = self.pkg / "runs/ab_maskfix_b13"
        self.t = self.root / "experiment_artifacts/fixv3_tail19_01"
        self.f = self.root / "experiment_artifacts/fixv3_fixed_pos19_01"
        self.q = self.root / "experiment_artifacts/fixv3_p_probe19_01"
        self.u = self.pkg / "runs/fixv3_p_probe19_01"
        self.z = self.pkg / "audits/fixv3_p_probe19_01/adapter_mount_correction_01"
        self.model = self.root / "models/iLLaDA-8B-Instruct"
        self.v = self.pkg / "runs/v3_h_exploratory_01/dingo_hfill_v1"
        self.src = self.pkg / "src/gmem/fixv3_fo"
        self.test = self.pkg / "tests/fixv3_fo"
        self.cfg = self.pkg / "configs/ab/fixv3_fo_matched.yaml"
        self.c = self.pkg / "audits/fixv3_fo_matched_01/pprobe_closeout"
        self.d = self.root / "experiment_artifacts/fixv3_fo_matched_01"
        self.o = self.pkg / "runs/fixv3_fo_matched_01"
        self.w = self.root / ".local_runs/fixv3_fo_matched_01"
        self.doc = self.root / "CURSOR_TASK_FIXV3_PProbe19_Closeout_FILL_Only_v1.0.md"
        self.start = self.root / "CURSOR_START_FIXV3_PProbe19_Closeout_FILL_Only_v1.0.txt"
