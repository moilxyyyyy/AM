"""Package negative tests K01-K03."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from challenge_runtime import cmd_test_package  # noqa: F401
