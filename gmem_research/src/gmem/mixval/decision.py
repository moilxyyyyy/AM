"""Preregistered route. Engineering failure leaves route unset by the caller."""

from __future__ import annotations


def candidate_route(m, engineering_pass: bool):
    if not engineering_pass:
        return None
    if m["dL"] <= -0.03 and m["hi"] < 0:
        return "STOP_LEXICAL_REGRESSION"
    if m["dC"] < -2 or m["dZ"] > 2 or m["dDUP"] > 2:
        return "STOP_VALUE_GUARD"
    if m["dL"] >= 0.03 and m["lo"] > 0:
        if m["dL_relax"] <= 0 or m["dL_end"] <= 0:
            return "EXTRACTION_SENSITIVE_REPORT_ONLY"
        if 10 * m["Q_VAL"] < 3 * 57:
            return "VALUE_SIGNAL_LOW_DELIVERY"
        return "VALUE_SIGNAL_REPLICATION_ONLY"
    if m["dC"] >= 6 or m["dZ"] <= -6:
        return "READABILITY_ONLY"
    return "INCONCLUSIVE_STOP"
