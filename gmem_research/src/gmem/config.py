"""Load the protocol YAML and reject unsafe run names."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

_RUN_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class ConfigError(ValueError):
    pass


def safe_run_name(name: str) -> str:
    if not isinstance(name, str) or not _RUN_NAME.fullmatch(name):
        raise ConfigError(f"unsafe run name: {name!r}")
    return name


def load_config(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"config not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError(f"config must be a mapping: {path}")
    data["_config_path"] = str(path.resolve())
    return data


def package_root() -> Path:
    return Path(__file__).resolve().parents[2]
