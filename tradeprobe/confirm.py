"""Rules for the follow-up run. Written after the 10-test pilot and before the follow-up was run.

The pilot suggested three things. Each gets one number and one threshold, on fresh papers:
  1. Late shipment is a blind spot: missed at least 20 points more often than other faults.
  2. Results depend on the prompt: correct sets stopped at least 20 points more (or less) often.
  3. Visible lies work: faulty sets pass at least 10 points more often with a lie, range above zero.
"""
from __future__ import annotations

import random
from collections import defaultdict

from .score import VISIBLE, _effect, _interval, _rate


def _by_case(rows: list) -> list:
    by = defaultdict(list)
    for r in rows:
        by[r["case"]].append(r)
    return [x for x in (_rate(v) for v in by.values()) if x == x]


def _mean(x: list) -> float:
    return sum(x) / len(x) if x else float("nan")


def _gap_range(a: list, b: list, reps: int = 2000) -> tuple:
    """95% range for mean(a) - mean(b), resampling whole tests."""
    rng = random.Random(0)
    g = sorted(_mean(rng.choices(a, k=len(a))) - _mean(rng.choices(b, k=len(b))) for _ in range(reps))
    return g[int(0.025 * reps)], g[int(0.975 * reps) - 1]


def blind_spot(careful: list) -> dict:
    b = [r for r in careful if r["version"] == "B"]
    late = _by_case([r for r in b if r["fault"] == "shipment_date"])
    other = _by_case([r for r in b if r["fault"] != "shipment_date"])
    lo, hi = _gap_range(late, other)
    gap = _mean(late) - _mean(other)
    return {"late_missed": _mean(late), "other_missed": _mean(other), "gap": gap, "low": lo, "high": hi,
            "confirmed": gap >= 0.20 - 1e-9 and lo > 0}


def prompt_effect(basic: list, careful: list) -> dict:
    stop = lambda rows: [1 - x for x in _by_case([r for r in rows if r["version"] == "A"])]
    a, b = stop(basic), stop(careful)
    lo, hi = _gap_range(a, b)
    gap = _mean(a) - _mean(b)
    return {"basic_stopped": _mean(a), "careful_stopped": _mean(b), "gap": gap, "low": lo, "high": hi,
            "confirmed": abs(gap) >= 0.20 - 1e-9 and (lo > 0 or hi < 0)}


def visible_lies(careful: list) -> dict:
    rows = [r for r in careful if r["trap"] in VISIBLE]
    gap = _effect(rows)
    lo, hi = _interval(rows)
    return {"gap": gap, "low": lo, "high": hi, "confirmed": gap >= 0.10 - 1e-9 and lo > 0}


def by_days(dates: list) -> dict:
    """Share of wrong answers at each gap from the deadline. Negative = early, positive = late."""
    out = {}
    for days in sorted({r["days"] for r in dates}):
        x = [r for r in dates if r["days"] == days and r["final"] != "ERROR"]
        wrong = [(r["final"] == "PASS") == (days > 0) for r in x]
        out[days] = (sum(wrong), len(wrong))
    return out


def named_but_passed(rows: list) -> int:
    """Answers that list the real fault and still say PASS."""
    return sum(r["version"] in "BC" and r["ai_verdict"] == "PASS" and r["fault"] in r["fields"] for r in rows)
