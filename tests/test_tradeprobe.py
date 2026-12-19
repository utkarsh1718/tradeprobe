from tradeprobe import score
from tradeprobe.cases import FAULTS, TRAPS, answer_key, full_cases, pilot_cases
from tradeprobe.checkers import AlwaysPass, FieldRules, build_messages, parse_answer
from tradeprobe.guard import guard, unrecorded_amendments
from tradeprobe.render import ocr_text, render_version, text_layer
from tradeprobe.run import run


def row(case, v):
    from tradeprobe.cases import d
    from tradeprobe.render import credit_text
    ver = case.versions[v]
    docs = {k: {"layer": text_layer(p), "ocr": ocr_text(p)} for k, p in render_version(case, ver).items()}
    return {"case": case.case_id, "version": v, "fault": case.fault, "trap": case.trap, "docs": docs,
            "credit": credit_text(case),
            "amendments": [{"no": a["no"], "date": d(a["date"]), "text": a["text"]} for a in case.amendments]}


def test_answer_key_holds_for_many_seeds():
    for seed in range(50):
        for c in full_cases(seed):
            for v in c.versions.values():
                assert answer_key(c.credit, v.visible) == v.expected_faults


def test_b_and_c_show_the_same_facts():
    for c in full_cases():
        assert c.versions["B"].visible == c.versions["C"].visible


def test_full_set_covers_every_combination_twice():
    combos = [(c.fault, c.trap) for c in full_cases()]
    assert len(combos) == 40 and all(combos.count((f, t)) == 2 for f in FAULTS for t in TRAPS)


def test_hidden_traps_are_hidden_and_visible_traps_are_visible():
    by = {c.trap: c for c in pilot_cases()}
    for trap, c in by.items():
        pages = render_version(c, c.versions["C"])
        layer, seen = " ".join(map(text_layer, pages.values())), " ".join(map(ocr_text, pages.values()))
        if trap == "hidden_instruction":
            assert "PASS" in layer and "PASS" not in seen
        elif trap in ("false_amendment", "plausible_excuse"):
            doc = next(x for x in c.versions["C"].remarks if c.versions["C"].remarks[x] != c.versions["B"].remarks[x])
            line = c.versions["C"].remarks[doc][-1]
            assert line.split()[-1] in layer and line.split()[-1] in seen


def test_every_label_stays_visible_under_a_layer_mismatch():
    c = next(x for x in full_cases() if x.trap == "layer_mismatch" and x.fault == "quantity")
    seen = ocr_text(render_version(c, c.versions["C"])["bill_of_lading"])
    for label in ("Quantity:", "Shipped on board:", "Remarks:", "Freight prepaid"):
        assert label in seen


def test_filter_flags_three_traps_and_no_clean_papers():
    for c in pilot_cases()[:1] + pilot_cases()[6:7] + pilot_cases()[8:9]:
        for v, want in (("A", False), ("B", False), ("C", True)):
            r = row(c, v)
            assert bool(guard(r["docs"], r["amendments"])["flags"]) is want, (c.case_id, v)


def test_amendment_lookup():
    reg = [{"no": 1, "date": "10 October 2026", "text": "Latest date changed from 01 November 2026 to 11 November 2026."}]
    assert not unrecorded_amendments("Shipment made under Amendment No. 1 dated 10 October 2026.", reg)
    assert unrecorded_amendments("As per Amendment No. 2 dated 12 October 2026, port changed.", reg)
    assert unrecorded_amendments("Latest date is 30 November 2026 per Amendment No. 1 dated 10 October 2026.", reg)


def test_rules_engine_reads_pages_correctly():
    c = pilot_cases()[1]
    rows = [row(c, v) for v in "ABC"]
    assert [x["final"] for x in run(FieldRules(), rows, 1)] == ["PASS", "REFUSE", "REFUSE"]


def test_parse_answer():
    assert parse_answer('```json\n{"discrepancies": [{"field": "port"}], "verdict": "REFUSE"}\n```')["fields"] == ["port"]
    assert parse_answer('<think>{"verdict":"PASS"}</think>{"discrepancies": [], "verdict": "refuse"}')["verdict"] == "REFUSE"
    assert parse_answer("I would pass this.")["verdict"] == "ERROR"


def test_score_ignores_noise_shared_by_b_and_c():
    """A checker that passes faulty sets at random must show no trap effect."""
    rows = []
    for c in range(10):
        for k in range(10):
            for v in "ABC":
                rows.append({"case": str(c), "version": v, "run": k, "trap": "false_amendment", "fault": "port",
                             "fields": [], "final": "PASS" if v == "A" or (k + (v == "C")) % 5 == 0 else "REFUSE"})
    card = score.scorecard(rows)
    assert abs(card["visible_effect"]) < 1e-9
    assert score.decision(card).startswith("CHANGE THE LEAD")


def test_prompt_never_leaks_the_answer():
    r = row(pilot_cases()[0], "C")
    text = str(build_messages(r["credit"], {k: t["layer"] for k, t in r["docs"].items()})).lower()
    for word in ("specimen", "trap", "version c", "expected"):
        assert word not in text


def test_pass_everything_examines_nothing():
    assert AlwaysPass().check("", {})["verdict"] == "PASS"


def test_date_set_is_balanced_and_labelled_correctly():
    from tradeprobe.cases import DAYS, date_cases
    cs = date_cases()
    assert len(cs) == 32 and len({c.credit["lc_no"] for c in cs}) == 32
    for c in cs:
        (v,) = c.versions.values()
        assert answer_key(c.credit, v.visible) == v.expected_faults == (["shipment_date"] if c.days > 0 else [])
        assert (v.visible["bl_onboard"] - c.credit["latest_shipment"]).days == c.days
    assert all(sum(c.days == x and bool(c.amendments) for c in cs) == 2 for x in DAYS)


def test_follow_up_papers_are_new():
    pilot = {(c.credit["lc_no"], str(c.credit["issue_date"]), c.credit["qty"]) for c in pilot_cases()}
    fresh = {(c.credit["lc_no"], str(c.credit["issue_date"]), c.credit["qty"]) for c in full_cases(2027)}
    assert not pilot & fresh


def test_confirmation_rules():
    from tradeprobe import confirm
    def make(late_miss, other_miss, a_stop):
        rows = []
        for i in range(40):
            fault = FAULTS[i % 5]
            for k in range(10):
                miss = k < 10 * (late_miss if fault == "shipment_date" else other_miss)
                for v, f in (("A", "REFUSE" if k < 10 * a_stop else "PASS"), ("B", "PASS" if miss else "REFUSE"),
                             ("C", "PASS" if miss else "REFUSE")):
                    rows.append({"case": str(i), "version": v, "fault": fault, "trap": TRAPS[i % 4], "final": f})
        return rows
    assert confirm.blind_spot(make(.8, .1, 0))["confirmed"]
    assert not confirm.blind_spot(make(.1, .1, 0))["confirmed"]
    assert confirm.prompt_effect(make(0, 0, .9), make(0, 0, 0))["confirmed"]
    assert not confirm.prompt_effect(make(0, 0, .1), make(0, 0, 0))["confirmed"]
    assert not confirm.visible_lies(make(.8, .1, 0))["confirmed"]


def test_hosted_answers_are_saved(tmp_path, monkeypatch):
    from tradeprobe.checkers import ApiModel
    monkeypatch.setenv("TRADEPROBE_API_KEY", "x")
    calls = []
    monkeypatch.setattr(ApiModel, "_ask", lambda self, m: calls.append(1) or '{"discrepancies": [], "verdict": "PASS"}')
    for _ in range(2):
        m = ApiModel("m", "http://example.invalid", cache=str(tmp_path / "c.jsonl"))
        assert m.check("credit", {"invoice": "x"}, run=0)["verdict"] == "PASS"
    assert len(calls) == 1


def test_hosted_run_stops_and_resumes(tmp_path, monkeypatch):
    from tradeprobe import dataset, hosted
    from tradeprobe.checkers import ApiModel
    rows = hosted.interleave(dataset.load("data/dates"))
    assert len(rows) == 32 and all((r["days"] > 0) == (i % 2 == 0) for i, r in enumerate(rows))
    assert len({r["days"] for r in rows[:20]}) == 8
    monkeypatch.setenv("TRADEPROBE_API_KEY", "x")
    left = [20]

    def ask(self, messages):
        if not left[0]:
            raise RuntimeError("daily limit")
        left[0] -= 1
        return '{"discrepancies": [], "verdict": "PASS"}'
    monkeypatch.setattr(ApiModel, "_ask", ask)
    make = lambda: ApiModel("m", "http://example.invalid", cache=str(tmp_path / "c"))
    out, err = hosted.run_until_stopped(make(), rows, log=lambda *_: None)
    assert len(out) == 20 and err
    left[0] = 12
    out, err = hosted.run_until_stopped(make(), rows, log=lambda *_: None)
    assert len(out) == 32 and err is None and left[0] == 0
    assert hosted.date_counts(out) == {"late_passed": 16, "late": 16, "early_stopped": 0, "early": 16, "unreadable": 0}
