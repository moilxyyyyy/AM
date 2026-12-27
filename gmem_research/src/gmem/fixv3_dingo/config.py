"""Strict configuration: exactly the registered values, no duplicate keys, no overrides."""

from __future__ import annotations

from pathlib import Path

from gmem.fixv3_dingo.util import Hold

REGISTERED = {
    "protocol": "FIXV3_DINGO_JOINT_01", "run_id": "fixv3_dingo_joint_01",
    "base_commit": "ccc792c9a8d85e5ab158bc78be9deb3c881ed62b", "parent_run_id": "b13-20261227-e4f76220",
    "arm": "FIX-J+DINGO", "task": "T2", "view": "H", "population": "inner_dev", "assumption": "S_ASSUMED",
    "plan": "P_STAR", "schema": "value_label_time_scope", "model": "/data/lxy/agent_memory/models/iLLaDA-8B-Instruct",
    "endpoint": "FIX", "seed": 42,
    "decode": {"mode": "joint", "width": 96, "context": 8192, "rounds": 64, "temperature": 0, "cfg_scale": 0, "batch_size": 1, "resample": False},
    "projection": {"remaining_tokens": 0, "require_complete": True, "greedy": False, "defer_validation": True},
    "scheduler": {"allow_shared": True, "max_workers": 2, "resource_poll_seconds": 30},
    "bootstrap": {"seed": 2701, "replicates": 10000},
    "train": False, "review": False, "serial": False, "formal": False,
}


def _equal(value, expected, where):
    if type(value) is not type(expected):
        raise Hold("HOLD_CONFIG", f"{where}: type differs")
    if isinstance(expected, dict):
        if set(value) != set(expected):
            raise Hold("HOLD_CONFIG", f"{where}: unknown {sorted(set(value) - set(expected))} missing {sorted(set(expected) - set(value))}")
        for k in expected:
            _equal(value[k], expected[k], f"{where}.{k}")
    elif value != expected:
        raise Hold("HOLD_CONFIG", f"{where}: {value!r} != registered {expected!r}")


def parse_config(text: str) -> dict:
    import yaml

    class Unique(yaml.SafeLoader):
        pass

    def mapping(loader, node, deep=False):
        keys = [loader.construct_object(k, deep=deep) for k, _ in node.value]
        if len(keys) != len(set(keys)):
            raise Hold("HOLD_CONFIG", f"duplicate key {keys}")
        return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)

    Unique.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
    data = yaml.load(text, Loader=Unique)
    _equal(data, REGISTERED, "config")
    return data


def load(path) -> dict:
    return parse_config(Path(path).read_text(encoding="utf-8"))
