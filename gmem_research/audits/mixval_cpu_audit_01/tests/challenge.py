"""Dynamic challenge entry. Formal generation happens only after AUDIT_CODE."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from challenge_runtime import cmd_challenge  # noqa: F401
