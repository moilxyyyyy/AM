"""Repository paths for one run. Root is discovered from the config file."""

from __future__ import annotations

from pathlib import Path

SEQS = [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]
EVENT_SEQS = [2, 12, 13, 16, 19, 20, 21, 28, 41, 42, 43, 45, 46, 50]
PILOT = [42, 19]
REST = [2, 12, 13, 16, 20, 21, 28, 41, 43, 45, 46, 50]
K = [4, 12, 13, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50]
M = [2, 12, 13, 16, 19, 20, 21, 28, 41, 43, 45, 46, 50]
NO_EVENT = [3, 4, 17, 25, 53]


class Paths:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.pkg = self.root / "gmem_research"
        self.b = self.root / "experiment_artifacts/ab_maskfix_b13"
        self.l = self.pkg / "runs/ab_maskfix_b13"
        self.t = self.root / "experiment_artifacts/fixv3_tail19_01"
        self.h = self.pkg / "runs/fixv3_tail19_01"
        self.c = self.pkg / "audits/fixv3_tail19_01/parent_scope_correction_01"
        self.f = self.root / "experiment_artifacts/fixv3_fixed_pos19_01"
        self.o = self.pkg / "runs/fixv3_fixed_pos19_01"
        self.a = self.pkg / "audits/fixv3_fixed_pos19_01/replay_boundary_correction_01"
        self.v = self.pkg / "runs/v3_h_exploratory_01/dingo_hfill_v1"
        self.model = self.root / "models/iLLaDA-8B-Instruct"
        self.d = self.root / "experiment_artifacts/fixv3_p_probe19_01"
        self.u = self.pkg / "runs/fixv3_p_probe19_01"
        self.w = self.root / ".local_runs/fixv3_p_probe19_01"
        self.src = self.pkg / "src/gmem/fixv3_pprobe19"
        self.test = self.pkg / "tests/fixv3_pprobe19"
        self.cfg = self.pkg / "configs/ab/fixv3_pprobe19.yaml"
        self.doc = self.root / "CURSOR_TASK_FIXV3_Fixed19_CPU_PProbe_v1.0.md"
        self.start = self.root / "CURSOR_START_FIXV3_Fixed19_CPU_PProbe_v1.0.txt"

    def request_dir(self, seq: int) -> Path:
        return self.d / "requests" / f"{seq:03d}"
