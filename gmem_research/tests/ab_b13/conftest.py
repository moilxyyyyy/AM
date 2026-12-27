import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

import pytest  # noqa: E402

from gmem.ab_b13 import guard  # noqa: E402


@pytest.fixture(autouse=True)
def _isolation(tmp_path, monkeypatch):
    """Keys go to the temporary directory; the audit guard never leaks between tests."""
    monkeypatch.setenv("GMEM_KEY_DIR", str(tmp_path / "keys"))
    yield
    guard.disable()
