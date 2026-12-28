"""External judge. Does not call the production verifier to invent expected values."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from challenge_runtime import judge_case  # noqa: F401
