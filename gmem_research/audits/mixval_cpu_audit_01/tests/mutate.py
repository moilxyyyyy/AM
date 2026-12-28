"""Mutation helpers live in src/challenge_runtime.py; this module re-exports apply_mutation."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from challenge_runtime import apply_mutation, make_view  # noqa: F401
