"""Preregistered route. Engineering failure yields null."""

from __future__ import annotations

from fractions import Fraction


def route_of(metrics, engineering_pass: bool):
    if not engineering_pass:
        return None
    dL, lo, hi = metrics["dL"], metrics["lo"], metrics["hi"]
    dC, dS = metrics["dC"], metrics["dS"]
    if abs(dL) <= 1e-12:
        dL = 0.0
    if dL <= -0.03 and hi < 0:
        return "STOP_FO_LEXICAL_REGRESSION"
    if dC < -2 or dS < -2:
        return "STOP_FO_GUARD_REGRESSION"
    if dL >= 0.03 and lo > 0:
        return "FO_SIGNAL_LOW_DELIVERY" if metrics["B_FO"] < float(Fraction(3, 10)) else "FO_SIGNAL_FOR_FUTURE_REPLICATION"
    if dS >= 6:
        return "STRUCTURE_GAIN_NO_CONFIRMED_LEXICAL_GAIN"
    return "INCONCLUSIVE_STOP"
