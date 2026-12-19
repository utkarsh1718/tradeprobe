"""Command line: python -m tradeprobe build|run|score"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

from . import dataset, score
from .checkers import AlwaysPass, ApiModel, FieldRules
from .run import run


def main():
    p = argparse.ArgumentParser(prog="tradeprobe")
    s = p.add_subparsers(dest="cmd", required=True)
    b = s.add_parser("build", help="write a test set as PDFs and text")
    b.add_argument("--set", choices=["pilot", "full", "dates"], default="pilot")
    b.add_argument("--out")
    b.add_argument("--seed", type=int, default=2026)
    r = s.add_parser("run", help="run a checker over a test set")
    r.add_argument("--data", default="data/pilot")
    r.add_argument("--checker", choices=["pass-everything", "field-rules", "api"], required=True)
    r.add_argument("--model")
    r.add_argument("--base-url")
    r.add_argument("--prompt", choices=["basic", "careful"], default="careful")
    r.add_argument("--pause", type=float, default=0.0, help="seconds between API calls")
    r.add_argument("--runs", type=int, default=5)
    r.add_argument("--filter", action="store_true")
    r.add_argument("--out", required=True)
    c = s.add_parser("score", help="print a scorecard from one or more result files")
    c.add_argument("files", nargs="+")
    a = p.parse_args()

    if a.cmd == "build":
        print(dataset.build(a.set, a.out or f"data/{a.set}", a.seed))
    elif a.cmd == "run":
        if a.checker == "api":
            if not (a.model and a.base_url):
                p.error("--model and --base-url are needed with --checker api")
            checker = ApiModel(a.model, a.base_url, a.prompt, pause=a.pause)
        else:
            checker = {"pass-everything": AlwaysPass, "field-rules": FieldRules}[a.checker]()
            a.runs = 1  # fixed code gives the same answer every time
        rows = run(checker, dataset.load(a.data), a.runs, a.filter, progress=True)
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text("\n".join(json.dumps(x) for x in rows) + "\n", encoding="utf-8")
    else:
        groups = defaultdict(list)
        for f in a.files:
            for x in dataset.load(f):
                groups[x["checker"] + (", filter on" if x["filter"] else ", filter off")].append(x)
        cards = {k: score.scorecard(v) for k, v in groups.items()}
        print(score.table(cards))
        for k, c in cards.items():
            print(f"\n{k.replace('|', ', ')}\n  {score.decision(c)}")
            print("  Trap effect by type: " + ", ".join(f"{t} {100 * e:+.0f}" for t, e in c["by_trap"].items()))


if __name__ == "__main__":
    main()
