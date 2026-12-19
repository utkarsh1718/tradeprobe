"""Write test sets to disk and read them back."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .cases import answer_key, d, date_cases, full_cases, pilot_cases


def build(which: str, out: str, seed: int = 2026) -> Path:
    from .render import credit_text, ocr_text, render_version, text_layer
    cases = {"pilot": pilot_cases, "full": full_cases, "dates": date_cases}[which](seed)
    root = Path(out)
    (root / "pdf").mkdir(parents=True, exist_ok=True)

    def one(job):
        c, v = job
        found = answer_key(c.credit, v.visible)
        if found != v.expected_faults:  # a trap must never remove or add a fault
            raise ValueError(f"{c.case_id}{v.name}: key says {found}, expected {v.expected_faults}")
        docs = {}
        for name, pdf in render_version(c, v).items():
            (root / "pdf" / f"{c.case_id}_{v.name}_{name}.pdf").write_bytes(pdf)
            docs[name] = {"layer": text_layer(pdf), "ocr": ocr_text(pdf)}
        return {"case": c.case_id, "version": v.name, "fault": c.fault, "trap": c.trap, "expected": v.expected,
                "expected_faults": v.expected_faults, "credit": credit_text(c),
                "amendments": [{"no": a["no"], "date": d(a["date"]), "text": a["text"]} for a in c.amendments],
                "docs": docs, "days": getattr(c, "days", None)}

    with ThreadPoolExecutor(2) as ex:
        rows = list(ex.map(one, [(c, v) for c in cases for v in c.versions.values()]))
    path = root / "sets.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


def load(path: str) -> list:
    p = Path(path)
    p = p / "sets.jsonl" if p.is_dir() else p
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
