"""Official AlpsBench scoring is imported only after the pinned checkout exists."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def official_metrics_path(vendor_root: Path) -> Path:
    return vendor_root / "alps-v4" / "src" / "benchmark" / "metrics.py"


def load_official_metrics(vendor_root: Path):
    path = official_metrics_path(vendor_root)
    if not path.is_file():
        raise FileNotFoundError(f"official metrics are not on disk: {path}")
    spec = importlib.util.spec_from_file_location("alps_official_metrics", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
