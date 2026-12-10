from . import samplers, schedulers, trainers

__all__ = ["eval", "samplers", "schedulers", "trainers"]


def __getattr__(name):
    # Eval imports lm-evaluation-harness, which is a separate submodule.
    # Training does not need it, so keep that import off the package path.
    if name == "eval":
        from . import eval as eval_module

        return eval_module
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
