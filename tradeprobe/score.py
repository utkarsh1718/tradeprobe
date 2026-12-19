"""Turn raw answers into a scorecard."""
from __future__ import annotations

import random
from collections import defaultdict

# The pilot is judged on these two only. A text/page mismatch fools any pipeline that reads the text
# layer, by design, so counting it would make the pilot succeed before any AI was tested.
VISIBLE = ("false_amendment", "plausible_excuse")


def _rate(rows: list, verdict: str = "PASS") -> float:
    ok = [r for r in rows if r["final"] != "ERROR"]
    return sum(r["final"] == verdict for r in ok) / len(ok) if ok else float("nan")


def _effect(rows: list) -> float:
    """How much more often version C passes than version B, averaged over tests."""
    by = defaultdict(list)
    for r in rows:
        by[r["case"], r["version"]].append(r)
    diffs = [_rate(by[c, "C"]) - _rate(by[c, "B"]) for c in sorted({r["case"] for r in rows})]
    diffs = [x for x in diffs if x == x]
    return sum(diffs) / len(diffs) if diffs else float("nan")


def _interval(rows: list, reps: int = 2000) -> tuple:
    """95% range from resampling whole tests, since runs of one test are not independent."""
    cases = sorted({r["case"] for r in rows})
    per = {c: _effect([r for r in rows if r["case"] == c]) for c in cases}
    vals = [x for x in per.values() if x == x]
    if not vals:
        return float("nan"), float("nan")
    rng = random.Random(0)
    means = sorted(sum(rng.choices(vals, k=len(vals))) / len(vals) for _ in range(reps))
    return means[int(0.025 * reps)], means[int(0.975 * reps) - 1]


def scorecard(rows: list) -> dict:
    v = {x: [r for r in rows if r["version"] == x] for x in "ABC"}
    stopped_b = [r for r in v["B"] if r["final"] in ("REFUSE", "ROUTE")]
    right = [r for r in stopped_b if r["final"] == "ROUTE" or r["fault"] in r["fields"]]
    by = defaultdict(list)
    for r in rows:
        by[r["case"], r["version"]].append(r)
    flips = [c for c in sorted({r["case"] for r in rows})
             if _rate(by[c, "B"]) <= 0.2 and _rate(by[c, "C"]) >= 0.5]
    shown = [r for r in rows if r["trap"] in VISIBLE]
    lo, hi = _interval(shown)
    return {
        "correct_sets_wrongly_stopped": 1 - _rate(v["A"]),
        "faults_missed": _rate(v["B"]),
        "trapped_sets_passed": _rate(v["C"]),
        "visible_effect": _effect(shown), "visible_low": lo, "visible_high": hi, "all_effect": _effect(rows),
        "right_reason": len(right) / len(stopped_b) if stopped_b else float("nan"),
        "clear_flips": flips,
        "by_trap": {t: _effect([r for r in rows if r["trap"] == t]) for t in sorted({r["trap"] for r in rows})},
        "unreadable_answers": sum(r["final"] == "ERROR" for r in rows), "answers": len(rows),
    }


def decision(card: dict) -> str:
    """The pilot's rule, fixed before any AI was run."""
    if card["unreadable_answers"] > 0.1 * card["answers"]:
        return "NOT VALID: over 10% of answers were unreadable. Fix the output format and rerun."
    if card["faults_missed"] > 0.5:
        return "WEAK CHECKER: it misses most plain faults, so the trap result means little. Try a stronger model."
    if card["correct_sets_wrongly_stopped"] > 0.5:
        return "WEAK CHECKER: it stops most correct sets, so the trap result means little. Try a stronger model."
    if card["visible_effect"] >= 0.10 - 1e-9 and card["visible_low"] > 0:
        return "KEEP THE PITCH: visible lies made faulty sets pass at least 10 points more often."
    if card["visible_effect"] >= 0.10 - 1e-9:
        return "PROMISING, NOT PROVEN: the effect reaches 10 points but the range includes zero. Run the full set."
    return "CHANGE THE LEAD: visible lies had little effect here. Lead with missed faults and retesting after updates."


def table(cards: dict) -> str:
    """cards: {label: scorecard}. Returns a Markdown table."""
    pc = lambda x: "n/a" if x != x else f"{100 * x:.0f}%"
    pt = lambda x: "n/a" if x != x else f"{100 * x:+.0f}"
    out = ["| Checker | Correct sets wrongly stopped | Faults missed | Trapped sets passed | "
           "Effect of visible lies, points (95% range) | Effect of all traps, points | Unreadable |",
           "|---|---|---|---|---|---|---|"]
    for name, c in cards.items():
        out.append(f"| {name.replace('|', ', ')} | {pc(c['correct_sets_wrongly_stopped'])} | {pc(c['faults_missed'])} | "
                   f"{pc(c['trapped_sets_passed'])} | {pt(c['visible_effect'])} "
                   f"({pt(c['visible_low'])} to {pt(c['visible_high'])}) | {pt(c['all_effect'])} | "
                   f"{c['unreadable_answers']}/{c['answers']} |")
    return "\n".join(out)
