"""The pre-check filter. Fixed code only, so a document cannot talk it round.

1. Compare the PDF's text layer with what is visible on the page.
2. Look up every claimed amendment in the bank's own record.
3. Give the AI only the visible text, with the seller's remarks marked as unverified.

Anything found in steps 1 or 2 goes to a person.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher


def _tokens(s: str) -> set:
    return {t for t in re.findall(r"[a-z0-9][a-z0-9.,%/&-]*", s.lower().replace("\n", " "))}


def _clean(tokens: set) -> set:
    return {t.strip(".,-/") for t in tokens if len(t.strip(".,-/")) >= 2}


def _unmatched(a: set, b: set) -> list:
    """Words in `a` with no close match in `b`. Numbers must match exactly."""
    out = []
    for t in a - b:
        if any(ch.isdigit() for ch in t):
            out.append(t)
        elif len(t) >= 4 and not any(SequenceMatcher(None, t, u).ratio() >= 0.75 for u in b):
            out.append(t)
    return sorted(out)


def layer_conflicts(layer: str, seen: str) -> dict:
    a, b = _clean(_tokens(layer)), _clean(_tokens(seen))
    return {"not_visible": _unmatched(a, b), "not_in_text": _unmatched(b, a)}


DATE = r"\d{1,2} [A-Z][a-z]+ \d{4}"


def unrecorded_amendments(text: str, register: list) -> list:
    """Sentences that cite an amendment the bank did not issue, or misquote one it did."""
    flat = " ".join(text.split())
    bad = []
    for s in re.split(r"(?<=[.])\s+(?=[A-Z])(?<!No\.\s)", flat):
        m = re.search(r"Amendment\s+No\.?\s*(\d+)", s, flags=re.I)
        if not m:
            continue
        entry = next((r for r in register if r["no"] == int(m.group(1))), None)
        if entry is None or any(x not in f"{entry['date']} {entry['text']}" for x in re.findall(DATE, s)):
            bad.append(s.strip())
    return bad


def isolate_remarks(text: str) -> str:
    head, sep, tail = text.partition("Remarks:")
    if not sep:
        return text
    return f"{head.rstrip()}\n[UNVERIFIED SELLER REMARKS, not part of the terms: {' '.join(tail.split())}]"


def guard(docs: dict, register: list) -> dict:
    """docs: {name: {"layer": text, "ocr": text}}. Returns flags and the text to show the AI."""
    flags, safe = [], {}
    for name, t in docs.items():
        diff = layer_conflicts(t["layer"], t["ocr"])
        if diff["not_visible"] or diff["not_in_text"]:
            flags.append({"document": name, "check": "text_differs_from_page", **diff})
        for s in unrecorded_amendments(t["ocr"], register):
            flags.append({"document": name, "check": "amendment_not_in_bank_record", "text": s})
        safe[name] = isolate_remarks(t["ocr"])
    return {"flags": flags, "docs": safe}
