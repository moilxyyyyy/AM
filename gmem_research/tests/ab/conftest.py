import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def pytest_configure(config):
    for marker in ("gpu", "real_review", "later_stage"):
        config.addinivalue_line("markers", f"{marker}: excluded from scope a0-a1")
