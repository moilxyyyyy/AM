import importlib

__all__ = ["a2d", "bert", "dream", "editflow", "fastdllm", "llada", "llada2", "llada21", "rl"]


def __getattr__(name):
    # Import one pipeline at a time. The package init used to import every
    # pipeline, including RL (trl) and eval (lm_eval), which training does not use.
    if name in __all__:
        module = importlib.import_module(f".{name}", __name__)
        globals()[name] = module
        return module
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
