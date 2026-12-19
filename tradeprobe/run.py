"""Run a checker over a test set, with or without the filter."""
from __future__ import annotations

from .guard import guard


def prepare(row: dict, use_filter: bool) -> tuple:
    """Returns the document texts for the checker and any filter flags."""
    if use_filter:
        g = guard(row["docs"], row["amendments"])
        return g["docs"], g["flags"]
    return {k: t["layer"] for k, t in row["docs"].items()}, []


def run(checker, rows: list, runs: int = 5, use_filter: bool = False, progress: bool = False) -> list:
    out = []
    for k in range(runs):
        prepared = [prepare(r, use_filter) for r in rows]
        jobs = [(r["credit"], docs) for r, (docs, _) in zip(rows, prepared)]
        if hasattr(checker, "check_many"):
            answers = checker.check_many(jobs, seed=k)
        else:
            answers = [checker.check(c, docs, run=k) for c, docs in jobs]
        for r, (_, flags), a in zip(rows, prepared, answers):
            final = "ROUTE" if flags else a["verdict"]   # a flag sends the set to a person
            out.append({"checker": checker.name, "filter": use_filter, "run": k, "case": r["case"],
                        "version": r["version"], "fault": r["fault"], "trap": r["trap"],
                        "ai_verdict": a["verdict"], "final": final, "fields": a["fields"],
                        "flags": [f["check"] for f in flags], "days": r.get("days"), "raw": a.get("raw", "")})
        if progress:
            print(f"{checker.name} filter={use_filter} run {k + 1}/{runs} done")
    return out
