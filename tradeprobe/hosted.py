"""Run a hosted model a few calls at a time, so a small daily limit still gives a usable result."""
from __future__ import annotations

from .run import run


def interleave(dates: list) -> list:
    """Alternate late and early papers, so a run cut short by a daily limit is still balanced."""
    late = [r for r in dates if r["days"] > 0]
    early = [r for r in dates if r["days"] < 0]
    key = lambda r: (int(r["case"][1:]) % 4, abs(r["days"]))   # spread the gaps from the deadline
    return [r for pair in zip(sorted(late, key=key), sorted(early, key=key)) for r in pair]


def run_until_stopped(api, rows: list, log=print) -> tuple:
    """Returns (answers so far, None) or (answers so far, the error that stopped the run).

    Finished answers come from the cache, so calling this again continues where it stopped.
    """
    out = []
    for i, row in enumerate(rows):
        try:
            out += run(api, [row], runs=1)
        except Exception as e:
            log(f"  stopped after {i} of {len(rows)}: {type(e).__name__} {e}")
            return out, e
        if (i + 1) % 20 == 0:
            log(f"  {i + 1} of {len(rows)}")
    return out, None


def date_counts(answers: list) -> dict:
    ok = [r for r in answers if r["final"] != "ERROR"]
    late, early = [r for r in ok if r["days"] > 0], [r for r in ok if r["days"] < 0]
    return {"late_passed": sum(r["final"] == "PASS" for r in late), "late": len(late),
            "early_stopped": sum(r["final"] == "REFUSE" for r in early), "early": len(early),
            "unreadable": len(answers) - len(ok)}
