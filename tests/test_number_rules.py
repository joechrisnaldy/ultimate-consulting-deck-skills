"""Number rules: an excerpt is re-found through PDF text quirks, label literals need no declaration, and a quantity
typed in prose is never a label literal (D5)."""
import json
import re
import shutil
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"
BASE = FIXTURES / "base-case"
SOFT_HYPHEN, NO_BREAK, EN_DASH = "\u00ad", "\u00a0", "\u2013"
EXCERPT = "electrify the short routes: $18.9 million"


def _spec(folder: Path, ops: list, text: str | None = None):
    """base-case patched with ops in folder, with its inputs copied; text replaces in-1.txt when given."""
    import jsonpatch
    from ucd.spec.load import load_spec, read_document
    folder.mkdir()
    (folder / "deck.json").write_text(json.dumps(jsonpatch.apply_patch(read_document(BASE), ops)), encoding="utf-8")
    shutil.copytree(BASE / "inputs", folder / "inputs")
    if text is not None:
        (folder / "inputs" / "in-1.txt").write_text(text, encoding="utf-8")
    return load_spec(folder / "deck.json")


def _findings(spec) -> tuple:
    """Every finding of every rule, with the inputs' text indexed as the fixture harness does."""
    from ucd.checks import core
    from ucd.extract.text import ExtractIndex
    texts = {i["id"]: (spec.root / i["text_path"]).read_text(encoding="utf-8")
             for i in spec.deck["inputs"] if i.get("text_path")}
    return core.run_checks(spec, core.CheckContext(extracted=ExtractIndex.from_texts(texts), only_slide=None)).findings


def _d5(findings) -> dict:
    return {f.pointer: f for f in findings if f.rule == "D5"}


def _run(spec, extracted) -> tuple:
    """Every finding of every rule, with extracted (an ExtractIndex or None) as the index of extracted text."""
    from ucd.checks import core
    return core.run_checks(spec, core.CheckContext(extracted=extracted, only_slide=None)).findings


def _rule(findings, rule_id: str) -> list:
    """(level, pointer) of each finding of rule_id, in order."""
    return [(f.level, f.pointer) for f in findings if f.rule == rule_id]


def _types(*typed: str) -> str:
    """The D5 message for a text that types these numerals."""
    return ("the text types %s, which is neither a {token} nor a label literal such as 2030 or Q3, part of a name or "
            "a declared literal" % ", ".join("'%s'" % numeral for numeral in typed))


def _base_text() -> str:
    return (BASE / "inputs" / "in-1.txt").read_text(encoding="utf-8")


TEAM = {"op": "add", "path": "/sources/-", "value": {"id": "src-team", "kind": "derived", "name": "Team sums"}}


def _derived(dp_id: str, value: float, calc: str, inputs: tuple | None = ("refit_life",)) -> dict:
    """An op that adds a derived point, on source src-team, whose calc reads refit_life (10 years) unless inputs names
    other points; None leaves derived_from out."""
    listed = {} if inputs is None else {"derived_from": list(inputs)}
    return {"op": "add", "path": "/data_points/-", "value": {
        "id": dp_id, "label": "Tolerance check", "value": value, "unit": "x", "decimals": 2, "period": "one off",
        "source_id": "src-team", "calc": calc, **listed}}


def _check_refind_scope(tmp_path):
    """U-N2 looks only in the text of the point's own input, does not fold case, counts whitespace-only text as no
    text, and skips estimates, excerpts read off an image and web pages with no saved text."""
    from ucd.checks.rules_numbers import not_refound
    from ucd.extract.text import ExtractIndex
    ops = [
        {"op": "add", "path": "/inputs/-", "value": {"id": "in-2", "file": "user-notes.txt", "kind": "txt",
                                                     "text_path": "inputs/in-2.txt"}},
        {"op": "add", "path": "/sources/-", "value": {"id": "src-notes", "kind": "user_provided",
                                                      "name": "Notes the user wrote", "input_id": "in-2"}},
        {"op": "add", "path": "/sources/-", "value": {"id": "src-web", "kind": "web", "name": "Harbour authority",
                                                      "url": "https://example.org/limits", "tier": "T1",
                                                      "input_id": "in-1"}},  # a web page saved as text
        {"op": "add", "path": "/sources/-", "value": {"id": "src-page", "kind": "web", "name": "Harbour notice",
                                                      "url": "https://example.org/notice", "tier": "T1"}},
        {"op": "replace", "path": "/data_points/9/source_id", "value": "src-notes"},
        {"op": "replace", "path": "/data_points/0/excerpt", "value": "Earned Revenue of $48.5 Million"},
        {"op": "add", "path": "/data_points/2/excerpt_from", "value": "image"},
        {"op": "replace", "path": "/data_points/2/excerpt", "value": "3.2 million passengers, as the chart shows"},
        {"op": "replace", "path": "/data_points/4/source_id", "value": "src-web"},
        {"op": "replace", "path": "/data_points/4/excerpt", "value": "a refit costs $12.0 million in all"},
        {"op": "replace", "path": "/data_points/6/source_id", "value": "src-page"},
        {"op": "replace", "path": "/data_points/6/excerpt", "value": "the yard asks $41.0 million for two of them"},
        {"op": "add", "path": "/data_points/8/estimate", "value": True},
        {"op": "add", "path": "/data_points/8/calc", "value": "refit_life * 0.32"},
        {"op": "add", "path": "/data_points/8/assumptions", "value": ["Lessors quote the rate the case gives."]},
        {"op": "add", "path": "/data_points/8/basis", "value": "The yearly lease rate the case states."},
        {"op": "replace", "path": "/data_points/8/period", "value": "2027"},
        {"op": "replace", "path": "/data_points/8/excerpt", "value": "leases cost €9.9 million in 2030"},
    ]
    spec = _spec(tmp_path / "scope", ops)
    index = ExtractIndex.from_texts({"in-1": _base_text(), "in-2": "Notes the user typed, with no figures in them."})
    found = _run(spec, index)
    # ins_up's excerpt is in in-1 but its source names in-2; rev_25's excerpt differs from the text only in case;
    # refit_cost quotes a saved web page in other words, and elec_cost a page that was never saved
    assert _rule(found, "U-N2") == [("warn", "/data_points/%d/excerpt" % k) for k in (0, 4, 9)]
    assert not_refound(spec, index) == {"rev_25", "refit_cost", "ins_up"}
    # the estimate's excerpt holds another value, currency and year and is not in the text, yet it is never checked
    assert [f for f in found if f.pointer.startswith("/data_points/8/") and f.rule in ("V-01", "V-02", "U-N2")] == []
    # text that is only whitespace, as from a scanned PDF, is no text: one warning, nothing graded down
    blank = _spec(tmp_path / "blank", [])
    index = ExtractIndex.from_texts({"in-1": "  \n \n"})
    assert _rule(_run(blank, index), "U-N2") == [("warn", "/inputs")]
    assert not_refound(blank, index) == frozenset()


def _check_refind_per_input(tmp_path):
    """U-N2 judges each input on its own text. An input a source names with no usable text (no text_path, not in
    the index, or only whitespace) gets one warning and its points keep their grade; a source with no input_id,
    such as figures the user gave in chat, has nothing to re-find in."""
    from ucd.checks.rules_numbers import not_refound
    from ucd.extract.text import ExtractIndex
    inputs = [{"id": "in-2", "file": "user-notes.txt", "kind": "txt", "text_path": "inputs/in-2.txt"},
              {"id": "in-3", "file": "board-memo.docx", "kind": "docx"},
              {"id": "in-4", "file": "scan.pdf", "kind": "pdf", "text_path": "inputs/in-4.txt"}]
    sources = [{"id": "src-notes", "kind": "user_provided", "name": "Notes the user wrote", "input_id": "in-2"},
               {"id": "src-memo", "kind": "user_provided", "name": "Board memo", "input_id": "in-3"},
               {"id": "src-scan", "kind": "case", "name": "Scanned case pages", "input_id": "in-4"},
               {"id": "src-chat", "kind": "user_provided", "name": "Figures the user gave in chat"}]
    ops = [{"op": "add", "path": "/inputs/-", "value": entry} for entry in inputs]
    ops += [{"op": "add", "path": "/sources/-", "value": entry} for entry in sources]
    ops += [{"op": "replace", "path": "/data_points/%d/source_id" % k, "value": source_id}
            for k, source_id in ((2, "src-scan"), (5, "src-chat"), (7, "src-memo"), (8, "src-memo"), (9, "src-notes"))]
    ops.append({"op": "replace", "path": "/data_points/5/excerpt", "value": "the refit adds 10 years of life"})
    spec = _spec(tmp_path / "inputs", ops)
    index = ExtractIndex.from_texts({"in-1": _base_text(), "in-2": "Notes the user typed.", "in-4": "  \n  "})
    found = [f for f in _run(spec, index) if f.rule == "U-N2"]
    unread = ("input %s has no extracted text; run extract.py on it so the excerpts quoted from it can be re-found")
    assert [(f.level, f.pointer, f.message) for f in found[:2]] == [
        ("warn", "/inputs/3", unread % "in-4"), ("warn", "/inputs/2", unread % "in-3")]
    assert [(f.level, f.pointer) for f in found[2:]] == [("warn", "/data_points/9/excerpt")]
    assert not_refound(spec, index) == {"ins_up"}
    assert [f.fix for f in _run(spec, index) if f.pointer.startswith("/data_points/5/") and "image" in f.fix] == []
    # a case source that names no input switches the look-up off, so the rule says how many quotes nobody looked up
    unlinked = [{"op": "remove", "path": "/sources/0/input_id"},
                {"op": "add", "path": "/data_points/2/excerpt_from", "value": "image"}]
    for name, more, expected in (("unlinked", [], 1), ("unread", [{"op": "remove", "path": "/inputs/0/text_path"}], 0)):
        found = [f for f in _findings(_spec(tmp_path / name, unlinked + more)) if f.rule == "U-N2"]
        assert [(f.level, f.pointer, f.message) for f in found] == [
            ("warn", "/sources/0/input_id",
             "source src-case names no input, so none of its 9 quotes was looked up")] * expected, name


COPY_EXCERPT = "Copy the sentence the value comes from into excerpt."
READ_OFF_IMAGE = " For a number read from a picture, set excerpt_from to image and name the exhibit in locator."


def _check_excerpt_required(tmp_path):
    """V-01 fails a point quoted from case or user text that has no excerpt, unless calc, derived_from or an
    estimate gives its value, or it was read off a picture its locator names. A web point needs one too, unless it was
    read off such a picture."""
    ops = [
        {"op": "add", "path": "/sources/-", "value": {"id": "src-chat", "kind": "user_provided",
                                                      "name": "Figures the user gave in chat"}},
        {"op": "remove", "path": "/data_points/0/excerpt"},
        {"op": "replace", "path": "/data_points/1/excerpt", "value": "   "},
        {"op": "remove", "path": "/data_points/2/excerpt"},
        {"op": "add", "path": "/data_points/2/excerpt_from", "value": "image"},
        {"op": "replace", "path": "/data_points/2/locator", "value": "Exhibit 3, passengers by year"},
        {"op": "remove", "path": "/data_points/3/excerpt"},
        {"op": "add", "path": "/data_points/3/excerpt_from", "value": "image"},
        {"op": "replace", "path": "/data_points/3/locator", "value": " "},
        {"op": "remove", "path": "/data_points/4/excerpt"},
        {"op": "add", "path": "/data_points/4/calc", "value": "refit_life * 1.2"},
        {"op": "remove", "path": "/data_points/5/excerpt"},
        {"op": "add", "path": "/data_points/5/derived_from", "value": ["age_old"]},
        {"op": "remove", "path": "/data_points/6/excerpt"},
        {"op": "add", "path": "/data_points/6/estimate", "value": True},
        {"op": "add", "path": "/data_points/6/calc", "value": "refit_life * 4.1"},
        {"op": "add", "path": "/data_points/6/assumptions", "value": ["The price the case states holds."]},
        {"op": "add", "path": "/data_points/6/basis", "value": "The price the case states for two ferries."},
        {"op": "replace", "path": "/data_points/7/source_id", "value": "src-chat"},
        {"op": "remove", "path": "/data_points/7/excerpt"},
    ]
    found = [f for f in _findings(_spec(tmp_path / "unquoted", ops)) if f.rule == "V-01"]
    # src-chat names no input, so its fix does not suggest a picture
    assert [(f.level, f.pointer, f.fix) for f in found] == [
        ("fail", "/data_points/0/excerpt", COPY_EXCERPT + READ_OFF_IMAGE),
        ("fail", "/data_points/1/excerpt", COPY_EXCERPT + READ_OFF_IMAGE),
        ("fail", "/data_points/3/excerpt", COPY_EXCERPT + READ_OFF_IMAGE),
        ("fail", "/data_points/7/excerpt", COPY_EXCERPT)]
    assert found[0].message == "rev_25 has no excerpt, so its value cannot be checked against the passage it comes from"
    web = {"id": "src-web", "kind": "web", "name": "Harbour yearbook", "url": "https://example.org/book", "tier": "T1"}
    ops = [{"op": "add", "path": "/sources/-", "value": web},
           {"op": "add", "path": "/meta/outside_case_approvals", "value": [{"source_id": "src-web"}]}]
    for k, chart in ((2, "Yearbook page 15, chart of passengers"), (3, None), (4, " ")):
        ops += [{"op": "replace", "path": "/data_points/%d/source_id" % k, "value": "src-web"},
                {"op": "remove", "path": "/data_points/%d/excerpt" % k}]
        if chart:
            ops += [{"op": "add", "path": "/data_points/%d/excerpt_from" % k, "value": "image"},
                    {"op": "replace", "path": "/data_points/%d/locator" % k, "value": chart}]
    found = [f for f in _findings(_spec(tmp_path / "web-picture", ops)) if f.rule == "V-01"]
    assert [(f.level, f.pointer, f.fix) for f in found] == [
        ("fail", "/data_points/%d/excerpt" % k, "Copy the sentence or table cell the value comes from into excerpt."
         + READ_OFF_IMAGE) for k in (3, 4)]


def _check_excerpt_figures(tmp_path):
    """V-01 warns on an excerpt with no figure. V-02 warns on another currency and on a period whose year the
    excerpt and locator leave out, reads a range of up to 30 years as every year in it, and skips a period with no
    year."""
    ops = [
        {"op": "replace", "path": "/data_points/0/excerpt", "value": "earned revenue of €48.5 million"},
        {"op": "replace", "path": "/data_points/1/period", "value": "2024"},
        {"op": "replace", "path": "/data_points/1/excerpt", "value": "Operating cost was $44.1 million in 2020-2026"},
        {"op": "replace", "path": "/data_points/2/period", "value": "2024"},
        {"op": "replace", "path": "/data_points/2/excerpt", "value": "carried 3.2 million passengers in 1990-2026"},
        {"op": "replace", "path": "/data_points/4/locator", "value": "paragraph 3, 2025 budget"},
        {"op": "replace", "path": "/data_points/5/excerpt", "value": "extends their life"},
    ]
    found = _findings(_spec(tmp_path / "figures", ops))
    assert _rule(found, "V-01") == [("warn", "/data_points/5/excerpt")]
    assert _rule(found, "V-02") == [("warn", "/data_points/0/unit"), ("warn", "/data_points/2/period")]


def _check_calc_tolerance(tmp_path):
    """B-08 lets a calc land within 1% of its value, or, for a small value, within half a unit of the last decimal
    shown and at most 0.011, and no further; a calc that gives no finite number fails. Each pair sits just inside and
    just outside its tolerance, a negative value gets the same 1%, and a calc exactly 1% off (101 for 100, exact in
    floats) passes. A calc inside the tolerance that would print another number than its value gets a warning."""
    ops = [TEAM,
           _derived("rel_in", 100, "refit_life * 10 + 0.9"), _derived("rel_out", 100, "refit_life * 10 + 1.1"),
           _derived("abs_in", 0.5, "refit_life / 20 + 0.004"), _derived("abs_out", 0.5, "refit_life / 20 + 0.01"),
           _derived("not_finite", 5, "1e308 * 10 - 1e308 * 10"), _derived("rel_edge", 100, "refit_life * 10 + 1"),
           _derived("neg_in", -100, "0 - refit_life * 10 - 0.9"),
           _derived("neg_out", -100, "0 - refit_life * 10 - 1.1"), _derived("huge_int", 5, "1" + "0" * 400)]
    found = _findings(_spec(tmp_path / "calcs", ops))
    failed = [f for f in found if f.level == "fail"]
    assert _rule(failed, "B-08") == [("fail", "/data_points/11/calc"), ("fail", "/data_points/13/calc"),
                                    ("fail", "/data_points/14/calc"), ("fail", "/data_points/17/calc"),
                                    ("fail", "/data_points/18/calc")]  # a calc too large for a float fails, not crashes
    assert [f.message for f in found if f.pointer == "/data_points/14/calc"] == [
        "the calc '1e308 * 10 - 1e308 * 10' of not_finite does not give a finite number"]
    prints = "the slide shows %s for %s, but the workbook's formula %r shows %s"
    assert [(f.level, f.pointer, f.message) for f in found if f.rule == "B-08" and "the slide shows" in f.message] == [
        ("warn", "/data_points/10/calc", prints % ("100.00x", "rel_in", "refit_life * 10 + 0.9", "100.90x")),
        ("warn", "/data_points/15/calc", prints % ("100.00x", "rel_edge", "refit_life * 10 + 1", "101.00x")),
        ("warn", "/data_points/16/calc", prints % ("-100.00x", "neg_in", "0 - refit_life * 10 - 0.9", "-100.90x"))]
    # with 3 decimals shown the half unit is 0.0005, and a sum that only floats make uneven prints the same number
    ops = [TEAM, _derived("fine", 0.014, "refit_life / 3125"),
           _derived("float_tie", 3.85, "(rev_25 - cost_25) * 7 / 8", ("rev_25", "cost_25"))]
    ops[1]["value"]["decimals"], ops[2]["value"]["decimals"] = 3, 1
    # with no decimals set, the workbook's cell takes them from the stored value: 90.93 shows as 91 there too
    ops += [_derived("share", 91, "cost_25 / rev_25 * 100", ("cost_25", "rev_25")),
            _derived("total", 60, "(rev_25 + refit_cost) * 1", ("rev_25", "refit_cost"))]
    for op in ops[-2:]:
        del op["value"]["decimals"]
    found = [f for f in _findings(_spec(tmp_path / "small", ops)) if "types" not in f.message]
    assert _rule(found, "B-08") == [("fail", "/data_points/10/calc"), ("warn", "/data_points/13/calc")]
    assert [f.message for f in found if f.pointer == "/data_points/13/calc"] == [
        prints % ("60x", "total", "(rev_25 + refit_cost) * 1", "61x")]


def _check_worked_out(tmp_path):
    """B-08 on a number someone worked out: it fails one filed under a source that is not derived, and warns on one
    with no calc, on a number typed into a calc that is not whole, and on a sum of two units. An estimate may type
    numbers, and a term that is multiplied may be a conversion."""
    ops = [TEAM, _derived("no_calc", 42, " "), _derived("typed", 1.28, "lease_cost * .4", ("lease_cost",)),
           _derived("whole", 6.4, "lease_cost * 2.0", ("lease_cost",)),
           _derived("mixed", 15.2, "(pax_25 + refit_cost) * 1", ("pax_25", "refit_cost")),
           _derived("converted", 3212, "pax_25 * 1000 + refit_cost", ("pax_25", "refit_cost")),
           _derived("same", 60.5, "rev_25 + refit_cost", ("rev_25", "refit_cost")),
           _derived("guess", 1.28, "lease_cost * 0.4", ("lease_cost",))]
    ops[-1]["value"].update(estimate=True, assumptions=["Two in five weeks"], basis="Team view")
    filed = {"op": "replace", "path": "/data_points/9", "value": {
        "id": "ins_up", "label": "Premium", "value": 15, "unit": "%", "source_id": "src-case",
        "derived_from": ["fuel_cut"]}}
    found = [f for f in _findings(_spec(tmp_path / "worked", ops + [filed])) if f.rule == "B-08"]
    assert [(f.level, f.pointer, f.message) for f in found] == [
        ("fail", "/data_points/9/source_id",
         "ins_up is worked out from other points, but its source src-case is of kind case"),
        ("warn", "/data_points/10/calc", "no_calc has no calc, so nothing checks its value 42.00x"),
        ("warn", "/data_points/11/calc", "the calc 'lease_cost * .4' of typed types .4, which has no source"),
        ("warn", "/data_points/13/calc",
         "the calc '(pax_25 + refit_cost) * 1' of mixed adds or subtracts numbers in M (pax_25) and $M (refit_cost)")]
    assert "as a division, such as / 100" in found[2].fix
    # the result of a sum is in the unit of what it adds; a unit counted by the year or by the head keeps its scale
    left = ("rev_25", "lease_cost")
    ops = [TEAM, {"op": "replace", "path": "/data_points/8/unit", "value": "$M a year"}]
    for dp_id, value, calc, unit in (
            ("wrong", 45.3, "rev_25 - lease_cost", "$B"), ("bare", 45.3, "rev_25 - lease_cost", "$"),
            ("right", 45.3, "rev_25 - lease_cost", "$M"), ("yearly", 45.3, "rev_25 - lease_cost", "$M per year"),
            ("divided", 0.05, "(rev_25 - lease_cost) / 1000", "$B"), ("times", 45.3, "rev_25 - lease_cost", "x"),
            ("spelt", 51.7, "elec_cost + refit_cost", "$M")):  # their unit is one the script does not split
        ops.append(_derived(dp_id, value, calc, ("elec_cost", "refit_cost") if dp_id == "spelt" else left))
        ops[-1]["value"]["unit"] = unit
    ops += [{"op": "replace", "path": "/data_points/%d/unit" % k, "value": "US$ million"} for k in (4, 6)]
    ops += [{"op": "replace", "path": "/data_points/4/value", "value": 10.7}]
    found = [f for f in _findings(_spec(tmp_path / "results", ops)) if f.rule == "B-08"]
    said = "the calc 'rev_25 - lease_cost' of %s adds or subtracts numbers in $M, but its result is in %s"
    assert [(f.level, f.pointer, f.message) for f in found] == [
        ("warn", "/data_points/10/unit", said % ("wrong", "$B")),
        ("warn", "/data_points/11/unit", said % ("bare", "$"))]
    ops = [{"op": "add", "path": "/data_points/9/calc", "value": "fuel_cut - 20"}]
    found = [f for f in _findings(_spec(tmp_path / "filed", ops)) if f.level == "fail"]
    assert _rule(found, "B-08") == [("fail", "/data_points/9/source_id"), ("fail", "/data_points/9/derived_from")]


def _check_excerpt_doubts(tmp_path):
    """V-01 warns on a value whose only figure in the excerpt is a percentage, or a negative for a number whose label
    names a profit, and on a value that no decimals setting rounds."""
    ops = [{"op": "replace", "path": "/data_points/0/excerpt", "value": "earned revenue 48.5% higher"},
           {"op": "replace", "path": "/data_points/1/excerpt", "value": "Net income of (44.1) million"},
           {"op": "replace", "path": "/data_points/1/label", "value": "Net income in 2025"},
           {"op": "replace", "path": "/data_points/4/excerpt", "value": "refit cost (12.0) million"},
           {"op": "replace", "path": "/data_points/6/value", "value": 41.04},
           {"op": "remove", "path": "/data_points/6/decimals"},
           {"op": "replace", "path": "/data_points/6/excerpt", "value": "for $41.04 million"},
           TEAM, _derived("near", 9.0722, "refit_life - 0.9278"), _derived("lost", 0.024, "refit_life * 0.0024")]
    for k in (-1, -2):
        del ops[k]["value"]["decimals"]
    found = [f for f in _findings(_spec(tmp_path / "doubts", ops)) if f.rule == "V-01"]
    assert [(f.level, f.pointer, f.message) for f in found] == [
        ("warn", "/data_points/0/unit", "the excerpt of rev_25 gives its figure as a percentage, but it is in $M"),
        ("warn", "/data_points/1/value", "the excerpt of cost_25 writes its figure as a negative, but it shows $44.1M"),
        ("warn", "/data_points/6/decimals", "elec_cost is 41.04, but with no decimals the slide shows $41.0M"),
        ("warn", "/data_points/11/decimals", "lost is 0.024, but with no decimals the slide shows 0.0x")]
    # a cost or a tax stands in brackets though it is no loss, and a label may name a fall in many words
    from ucd.checks.rules_numbers import PROFIT_LABEL
    for label in ("Income tax expense", "Provision for income taxes", "Tax on earnings", "Taxes on income",
                  "Cost of change management", "Costs of a change of crew", "Change management",
                  "Reduction in operating margin", "Cash flow deficit", "Profit shortfall", "Negative cash flow",
                  "Lower earnings", "Cut in margin", "Cash flow, outflow", "Loss of income", "Ferries",
                  "Income tax expense before credits"):
        assert not PROFIT_LABEL.match(label), label
    for label in ("Net income", "Profit before tax", "Income before income taxes", "Profit after income tax",
                  "Earnings before interest and taxes", "Change in operating cost", "Return on capital",
                  "Income before provision for income taxes", "Income before the provision for income taxes"):
        assert PROFIT_LABEL.match(label), label


def _check_other_currencies(tmp_path):
    """V-02 names the currency of an excerpt that states money in another one than the unit's, by its sign, code or
    word."""
    for text, sign in (("Rp 48.5 billion", "IDR"), ("48.5 rupiah", "IDR"), ("Rs 48.5", "INR"), ("48.5 rupees", "INR"),
                       ("SGD 48.5", "SGD"), ("CHF 48.5", "CHF"), ("48.5 baht", "THB"), ("HKD 48.5", "HKD"),
                       ("RMB 48.5", "\u00a5"), ("AUD 48.5", "AUD"), ("CAD 48.5", "CAD"), ("S$48.5", None)):
        spec = _spec(tmp_path / re.sub("[^A-Za-z]", "-", text), [
            {"op": "replace", "path": "/data_points/0/excerpt", "value": text}])
        found = [f.message for f in _findings(spec) if f.rule == "V-02"]
        assert found == ([] if sign is None else [
            "rev_25 is in $M but its excerpt states money in %s" % sign]), text


def _check_calc_inputs(tmp_path):
    """B-08 fails a calc that names a data point derived_from leaves out, and says which to add, because the grade and
    the slide's labels follow derived_from; A-07 fails a derived point that lists none. A point listed there that the
    calc does not name is no finding."""
    ops = [TEAM, _derived("part", 8.8, "refit_cost - lease_cost", ("refit_cost",)),
           _derived("none", 4.4, "rev_25 - cost_25", ()), _derived("absent", 1.6, "lease_cost / 2", None),
           _derived("wrong", 1.6, "lease_cost / 2", ("fuel_cut",)),
           _derived("more", 1.6, "lease_cost / 2", ("lease_cost", "refit_cost"))]
    found = [f for f in _findings(_spec(tmp_path / "inputs-listed", ops)) if f.rule in ("A-07", "B-08")]
    left_out = "the calc %r of %s names %s, which derived_from does not list"
    assert sorted((f.rule, f.level, f.pointer, f.message) for f in found) == [
        ("A-07", "fail", "/data_points/11/derived_from", "none is derived but lists no inputs"),
        ("A-07", "fail", "/data_points/12/derived_from", "absent is derived but lists no inputs"),
        ("B-08", "fail", "/data_points/10/derived_from",
         left_out % ("refit_cost - lease_cost", "part", "lease_cost")),
        ("B-08", "fail", "/data_points/11/derived_from",
         left_out % ("rev_25 - cost_25", "none", "rev_25, cost_25")),
        ("B-08", "fail", "/data_points/12/derived_from", left_out % ("lease_cost / 2", "absent", "lease_cost")),
        ("B-08", "fail", "/data_points/13/derived_from", left_out % ("lease_cost / 2", "wrong", "lease_cost"))]
    [fix] = [f.fix for f in found if f.pointer == "/data_points/10/derived_from"]
    assert fix.startswith("Add lease_cost to derived_from")


def _check_calc_chains(tmp_path):
    """B-08 works out a calc on the computed values of the points it names, as the workbook does, whatever their order
    in data.json: a value that only its inputs' rounded values give fails, and the value the chain gives passes. An
    input that misses its own value, or has none, never hides behind the point built on it."""
    def listed(*rows: tuple) -> list:
        return [TEAM] + [_derived(dp_id, value, calc, inputs) for dp_id, value, calc, inputs in rows]
    ops = listed(("year_low", 7.3, "day_margin * 365", ("day_margin",)),  # 0.02 * 365, where the chain gives 8.92
                 ("year_margin", 8.92, "day_margin * 365", ("day_margin",)),
                 ("day_margin", 0.02, "(rev_25 - cost_25) / 180", ("rev_25", "cost_25")),
                 ("double_low", 14.6, "year_low * 2", ("year_low",)),
                 ("double", 17.8, "year_margin * 2", ("year_margin",)))
    found = [f for f in _findings(_spec(tmp_path / "chains", ops)) if (f.rule, f.level) == ("B-08", "fail")]
    assert [(f.pointer, f.message) for f in found] == [
        ("/data_points/10/calc", "the calc 'day_margin * 365' of year_low gives 8.922, but its value is 7.3"),
        ("/data_points/13/calc", "the calc 'year_low * 2' of double_low gives 17.84, but its value is 14.6")]
    assert "unrounded" in found[0].fix
    # a calc that leads back to its own point has no value a workbook can work out: one finding per loop, at its first
    # point, names every point of it in turn, and a point built on a loop from outside is not part of it. Its inputs
    # keep the values data.json gives them, so it has no finding of its own
    ops = listed(("margin", 4.4, "rev_25 * margin_pct / 100", ("rev_25", "margin_pct")),
                 ("margin_pct", 9.072, "margin / rev_25 * 100", ("margin", "rev_25")),
                 ("own", 5, "own * 1", ("own",)),
                 ("one", 2, "three * 1", ("three",)), ("two", 2, "one * 1", ("one",)), ("three", 2, "two", ("two",)),
                 ("outside", 8.8, "margin * 2", ("margin",)))
    found = [f for f in _findings(_spec(tmp_path / "loops", ops)) if f.rule == "B-08"]
    assert [(f.pointer, f.message) for f in found] == [
        ("/data_points/10/calc", "the calc 'rev_25 * margin_pct / 100' of margin is built on its own "
                                 "result: margin -> margin_pct -> margin"),
        ("/data_points/12/calc", "the calc 'own * 1' of own is built on its own result: own -> own"),
        ("/data_points/13/calc", "the calc 'three * 1' of one is built on its own result: "
                                 "one -> three -> two -> one")]


PROSE_PATHS = (
    "/meta/title", "/meta/kicker", "/meta/footer", "/storyline/answer", "/storyline/governing_thought",
    "/storyline/exec_rows/0/label", "/storyline/exec_rows/0/text", "/registers/risks/0/evidence",
    "/registers/risks/0/note", "/registers/risks/0/further_actions/0", "/registers/levers/0/items/0/name",
    "/registers/levers/0/items/0/desc", "/slides/2/notes",
)


def _check_prose_paths(tmp_path):
    """D5 reads every prose path of the deck, and each slide's notes."""
    ops = [{"op": "add", "path": path, "value": "Lease 3 vessels"} for path in PROSE_PATHS]
    found = _d5(_findings(_spec(tmp_path / "prose", ops)))
    assert sorted(found) == sorted(PROSE_PATHS)
    for path in PROSE_PATHS:
        assert found[path].message == _types("3"), path
        assert found[path].slide == ("choice-verdict" if path.startswith("/slides/") else None), path


def _check_body_prose(tmp_path):
    """D5 reads a body's table cells, band text and matrix criteria and cells, but not its codes or register ids."""
    typed = {"/slides/0/body/criteria/0": "Upfront cost of 3 vessels",
             "/slides/0/body/cells/0/0/text": "{refit_cost} for 3 vessels",
             "/slides/1/body/rows/0/0/text": "Refit 3 ferries",
             "/slides/2/body/text": "Lease 3 vessels now"}
    ops = [{"op": "replace", "path": path, "value": text} for path, text in typed.items()]
    ops += [{"op": "replace", "path": path, "value": "opt-3"} for path in (
        "/registers/options/2/id", "/slides/0/body/options/2", "/slides/0/body/win", "/slides/7/body/options/2",
        "/slides/7/body/win")]
    found = _d5(_findings(_spec(tmp_path / "body", ops)))
    assert sorted(found) == sorted(typed)
    assert [found[path].slide for path in sorted(typed)] == [
        "choice-matrix", "choice-matrix", "choice-refit", "choice-verdict"]


def _check_literal_scope(tmp_path):
    """A literal one slide declares does not excuse the same numeral on another slide or in the deck's prose."""
    ops = [
        {"op": "add", "path": "/slides/2/literals", "value": [
            {"text": "3 vessels", "why": "The case counts the vessels in words."}]},
        {"op": "add", "path": "/slides/2/footnotes/-", "value": "Keep 3 vessels on the short routes."},
        {"op": "add", "path": "/slides/0/footnotes/-", "value": "Only 3 vessels qualify."},
        {"op": "replace", "path": "/storyline/next_steps/1", "value": "Name 3 vessels as standby."},
    ]
    found = _d5(_findings(_spec(tmp_path / "scoped", ops)))
    assert sorted(found) == ["/slides/0/footnotes/1", "/storyline/next_steps/1"]


def _check_removed_gap(tmp_path):
    """A token or a name that D5 removes still stands between a label word and a number, so the rendered words
    'Phase $3.2M 3 vessels' never read as the label Phase 3."""
    ops = [{"op": "replace", "path": "/registers/levers/0/name", "value": "100-day plan"},
           {"op": "add", "path": "/slides/2/footnotes/-", "value": "Phase {lease_cost} 3 vessels stand by."},
           {"op": "add", "path": "/slides/2/footnotes/-", "value": "Phase 100-day plan 3 crews train."}]
    found = _d5(_findings(_spec(tmp_path / "gap", ops)))
    assert {pointer: f.message for pointer, f in found.items()} == {
        "/slides/2/footnotes/0": _types("3"), "/slides/2/footnotes/1": _types("3")}


def _check_ghost_placeholders(tmp_path):
    """U-N4 warns on a placeholder point on a filled slide only: a ghost slide holds placeholders by design."""
    placeholder = {"placeholder": True, "label": "Revenue"}
    ops = [{"op": "replace", "path": "/slides/1/status", "value": "ghost"},
           {"op": "replace", "path": "/slides/1/body/rows/0/1/point", "value": placeholder},
           {"op": "replace", "path": "/slides/6/body/rows/0/1/point", "value": placeholder}]
    assert _rule(_findings(_spec(tmp_path / "ghost", ops)), "U-N4") == [("warn", "/slides/6/body/rows/0/1/point")]


def _check_quantities_in_names(tmp_path):
    """U-N3 reads the section titles and the names of options, risks and levers for quantities, whose number belongs
    in a {token}. A lower-case name, a year, a {token} and a name that meta.names explains are no quantities."""
    ops = [{"op": "replace", "path": "/sections/0/title", "value": "Cut waste by 60% and save $81.9M"},
           {"op": "replace", "path": "/sections/1/title", "value": "Industry 4.0 pays back by 2030"},
           {"op": "replace", "path": "/sections/2/title", "value": "Close 2 ports, cut 300 jobs"},
           {"op": "replace", "path": "/registers/risks/0/name", "value": "Fuel rises 40 percent"},
           {"op": "replace", "path": "/registers/risks/1/name", "value": "Fares go up by 5 dollars"},
           {"op": "replace", "path": "/registers/risks/2/name", "value": "Tier 1 suppliers slow down"},
           {"op": "replace", "path": "/registers/risks/3/name", "value": "Phase 2 slips past the 2030 limits"},
           {"op": "replace", "path": "/registers/risks/4/name", "value": "Ferry C40 breaks down in 2027"},
           {"op": "replace", "path": "/registers/risks/5/name", "value": "Terminal 5 expansion"},
           {"op": "replace", "path": "/registers/levers/0/name", "value": "100-day plan"},
           {"op": "replace", "path": "/registers/options/1/name", "value": "Buy ferries for {elec_cost}"},
           {"op": "add", "path": "/meta/names", "value": [{"text": "Industry 4.0", "why": "Programme name"},
                                                          "Tier 1"]}]
    found = [f for f in _findings(_spec(tmp_path / "quantities", ops)) if f.rule == "U-N3"]
    said = "the name types %s, which reads as a quantity"
    assert [(f.level, f.pointer, f.message) for f in found] == [
        ("fail", "/registers/risks/0/name", said % "'40'"), ("fail", "/registers/risks/1/name", said % "'5'"),
        ("fail", "/registers/risks/5/name", said % "'5'"), ("fail", "/sections/0/title", said % "'60%', '$81.9M'"),
        ("fail", "/sections/2/title", said % "'2', '300'")]
    assert all("{token}" in f.fix and "meta.names" in f.fix for f in found)


def _check_scale_after_token(tmp_path):
    """D5 fails a scale word or a percent straight after a {token} that already prints one, and warns when the scale is
    only missing from the unit. It warns on a unit that types a number its excerpt does not hold."""
    ops = [{"op": "add", "path": "/slides/2/footnotes/-", "value": "It costs {lease_cost} million a year."},
           {"op": "add", "path": "/slides/2/footnotes/-", "value": "Fuel falls {fuel_cut} percent, or {fuel_cut}%."},
           {"op": "add", "path": "/slides/2/footnotes/-", "value": "They are {refit_life} million years old."},
           {"op": "add", "path": "/slides/2/footnotes/-", "value": "It costs {lease_cost} a year, not a million."},
           {"op": "replace", "path": "/data_points/5/unit", "value": "of 48 ports"},
           {"op": "replace", "path": "/data_points/9/unit", "value": "out of 100"},
           {"op": "replace", "path": "/data_points/9/excerpt", "value": "by 15 out of 100"},
           {"op": "replace", "path": "/data_points/3/unit", "value": "of 1,200 ports"},
           {"op": "replace", "path": "/data_points/3/excerpt", "value": "28 of 1200 ports"},
           {"op": "replace", "path": "/data_points/2/unit", "value": "out of 7"},
           {"op": "remove", "path": "/data_points/2/excerpt"},
           {"op": "add", "path": "/data_points/2/excerpt_from", "value": "image"},
           {"op": "replace", "path": "/data_points/2/locator", "value": "Exhibit 3"},
           {"op": "add", "path": "/data_points/8/basis", "value": "Built on {rev_25} million a year"},
           {"op": "add", "path": "/data_points/8/assumptions", "value": ["None.", "It stays at {fuel_cut} percent."]},
           {"op": "replace", "path": "/data_points/7/label", "value": "A bill of {rev_25} million"},
           {"op": "replace", "path": "/data_points/6/unit", "value": "of 60 ports"},
           {"op": "replace", "path": "/data_points/6/excerpt", "value": "41.0 ports, 60% of them, for $60 million"},
           TEAM, _derived("told", 5, "refit_life / 2"), _derived("made", 5, "refit_life / 2")]
    ops[-2]["value"]["unit"], ops[-1]["value"]["unit"] = "of 28 ports", "of 84 ports"  # age_old is 28
    found = [f for f in _findings(_spec(tmp_path / "scales", ops)) if f.rule == "D5"]
    assert [(f.level, f.pointer, f.message) for f in found] == [
        ("warn", "/data_points/5/unit",
         "the unit 'of 48 ports' of refit_life types 48, which its excerpt does not hold"),
        ("warn", "/data_points/6/unit",
         "the unit 'of 60 ports' of elec_cost types 60, which its excerpt does not hold"),
        ("warn", "/data_points/11/unit", "the unit 'of 84 ports' of made types 84, which no data point holds"),
        ("fail", "/data_points/7/label", "the text writes '{rev_25} million', but the token already prints $48.5M"),
        ("fail", "/data_points/8/basis", "the text writes '{rev_25} million', but the token already prints $48.5M"),
        ("fail", "/data_points/8/assumptions/1",
         "the text writes '{fuel_cut} percent', but the token already prints 35%"),
        ("fail", "/slides/2/footnotes/0", "the text writes '{lease_cost} million', but the token already prints $3.2M"),
        ("fail", "/slides/2/footnotes/1",
         "the text writes '{fuel_cut} percent', '{fuel_cut}%', but the token already prints 35%"),
        ("warn", "/slides/2/footnotes/2",
         "the text writes '{refit_life} million', but the token prints 10 of 48 ports")]


def test_refind_survives_pdf_text_quirks(tmp_path):
    from ucd.checks.rules_numbers import not_refound
    from ucd.extract.text import ExtractIndex
    page = ("Harbour Line could elec" + SOFT_HYPHEN + "\ntrify the short\nroutes:" + NO_BREAK + "$18.9" + NO_BREAK
            + "million over three years.")
    fares = "Fares rose in 2019" + EN_DASH + "2021 fares were frozen."
    index = ExtractIndex.from_texts({"in-1": page, "in-2": fares})
    assert index.contains("in-1", EXCERPT)
    assert index.contains("in-1", "electrify the short" + NO_BREAK + "routes:  $18.9\nmillion")
    assert index.contains("in-2", "2019-2021 fares")
    assert not index.contains("in-1", "electrify the long routes: $18.9 million")
    assert not index.contains("in-2", EXCERPT)
    assert not index.contains("in-9", EXCERPT)
    # an excerpt that begins or ends inside a number of the text is not re-found: the case says $12.0 million and
    # $41.0 million, so each of these drops a digit, a point or a decimal of a number it touches
    cells = "Revenue48.5Operating cost44.1"  # table cells run together, as a PDF reader may give them
    sentence = "Revenue48.5Operating cost was $44.1 million."
    case = ExtractIndex.from_texts({"in-1": _base_text(), "in-3": cells, "in-4": sentence})
    for clipped in ("2.0 million", "0 million", ".0 million", "a cost of $1", "electric ferries for $4", "for $41",
                    "for $41."):
        assert not case.contains("in-1", clipped), clipped
    assert case.contains("in-1", "at a cost of $12.0 million") and case.contains("in-1", "cost was $44.1 million.")
    assert case.contains("in-3", "Operating cost")  # an excerpt that begins and ends with letters may touch digits
    assert case.contains("in-4", "Operating cost was $44.1 million.")  # so may one that holds a figure inside
    # a point or comma is a number's edge only beside a digit of the excerpt, so a sentence's full stop is re-found
    # when the text glues an endnote digit after it, as pypdf gives a superscript
    endnote = _base_text().replace("$48.5 million. ", "$48.5 million.4 ")
    assert "million.4 Operating cost" in endnote
    glued = ExtractIndex.from_texts({"in-1": endnote, "in-2": "fares rose 15%.3",
                                     "in-3": "the fleet of 3 ferries,2 of them", "in-4": "rode 18,900, the most yet",
                                     "in-5": "year,revenue,cost\n2024,48.5,44.1\n"})
    assert glued.contains("in-1", "earned revenue of $48.5 million.")
    assert glued.contains("in-2", "fares rose 15%.") and glued.contains("in-3", "the fleet of 3 ferries,")
    assert glued.contains("in-4", ", the most yet")  # a comma before a space may follow a digit
    # a comma continues a number only before a group of exactly three digits, so a csv input's cells are re-found
    for cell in ("48.5", "2024,48.5", "48.5,44.1"):
        assert glued.contains("in-5", cell), cell
    # a figure grouped with no-break spaces is one number on both sides, as extract.py writes it into in-N.txt
    grouped = "fleet cost 48" + NO_BREAK + "500" + NO_BREAK + "000 in all"
    both = ExtractIndex.from_texts({"in-1": grouped, "in-2": "fleet cost 48500000 in all"})
    for input_id in ("in-1", "in-2"):
        assert both.contains(input_id, "cost 48500000 in") and both.contains(input_id, grouped), input_id
    # a word the page breaks at the end of a line is one word, whether its hyphen is part of it or only marks the break,
    # while a dash between words, a word of its own and a hyphen beside a digit stay as they are
    broken = ExtractIndex.from_texts({"in-1": "sales fell year-on-\nyear in all sub-\nstantial markets of 2019-20",
                                      "in-2": "the re sale of ferries - all of them - for 3- 4 years"})
    for found in ("year-on-year in all substantial markets", "year-on- year in all sub-stantial markets of 2019-20"):
        assert broken.contains("in-1", found), found
    for other in ("year on year in all", "markets of 201920", "in allsub-stantial"):
        assert not broken.contains("in-1", other), other
    assert broken.contains("in-2", "ferries - all of them - for") and not broken.contains("in-2", "the re-sale of")
    assert not broken.contains("in-2", "ferriesall of them") and not broken.contains("in-2", "for 34 years")
    # beside a digit the hyphen is always the word's own, so only the line end after it goes
    beside = ExtractIndex.from_texts({
        "in-1": "a 10-\nyear lease after COVID-\n19, in mid-\n2025, at caf\u00e9-\nteria"})
    for found in ("a 10-year lease", "after COVID-19,", "in mid-2025", "caf\u00e9teria"):
        assert beside.contains("in-1", found), found
    for other in ("a 10year lease", "a 10 year lease", "after COVID19", "in mid 2025"):
        assert not beside.contains("in-1", other), other
    # an excerpt that stops at a hyphen, as one line of the page may, is found as it stands
    edge = ExtractIndex.from_texts({
        "in-1": "up 4% year-on-\nyear, rated BBB- by two agencies in Europe" + chr(0x2014) + "its best"})
    for found in ("up 4% year-on-", "rated BBB-", "in Europe" + chr(0x2014), "up 4% year-on-year, rated"):
        assert edge.contains("in-1", found), found
    assert not edge.contains("in-1", "rated BBB+")
    split = ExtractIndex.from_texts({"in-1": "$12.0 million", "in-2": "$12.5 million",
                                     "in-3": "the fleet grew to 15.3 ships", "in-4": "rode 18,900 passengers"})
    for input_id, clipped in (("in-1", "2.0 million"), ("in-2", "5 million"), ("in-2", "$12"),
                              ("in-3", "the fleet grew to 15."), ("in-4", "rode 18,"), ("in-4", ",900 passengers"),
                              ("in-4", "rode 18"), ("in-4", "900 passengers")):
        assert not split.contains(input_id, clipped), clipped
    clipped = _spec(tmp_path / "clipped", [{"op": "replace", "path": "/data_points/4/value", "value": 2.0},
                                           {"op": "replace", "path": "/data_points/4/excerpt", "value": "2.0 million"}])
    assert not_refound(clipped, ExtractIndex.from_texts({"in-1": _base_text()})) == {"refit_cost"}
    # the same quirks inside the case text do not grade a base-case point down
    quirky = (BASE / "inputs" / "in-1.txt").read_text(encoding="utf-8").replace(
        "earned revenue of $48.5 million", "earned rev" + SOFT_HYPHEN + "\nenue of\n$48.5" + NO_BREAK + "million")
    assert "earned revenue of" not in quirky
    spec = _spec(tmp_path / "quirky", [], quirky)
    assert not_refound(spec, ExtractIndex.from_texts({"in-1": quirky})) == frozenset()
    assert [f for f in _findings(spec) if f.rule == "U-N2"] == []
    assert not_refound(spec, ExtractIndex.from_texts({"in-1": quirky.replace("$48.5", "$45.8")})) == {"rev_25"}
    # with no extracted text at all, one warning and nothing graded down, whether the caller passes no index (what
    # check.py passes when no input names a text_path) or an empty one (what the fixture harness builds)
    from ucd.checks import core
    bare = _spec(tmp_path / "bare", [{"op": "remove", "path": "/inputs/0/text_path"}])
    for extracted in (None, ExtractIndex.from_texts({})):
        found = core.run_checks(bare, core.CheckContext(extracted=extracted, only_slide=None)).findings
        assert [(f.level, f.pointer, f.message) for f in found if f.rule == "U-N2"] == [
            ("warn", "/inputs", "no input has extracted text; run extract.py so excerpts can be re-found")]
        assert not_refound(bare, extracted) == frozenset()
    # an input that names its text_path was extracted, so a caller that passes no index is not told to run extract.py
    found = core.run_checks(spec, core.CheckContext(extracted=None, only_slide=None)).findings
    assert [f for f in found if f.rule == "U-N2"] == []
    # the other pins on data points (U-N2, V-01, V-02, B-08) live in this test
    _check_refind_scope(tmp_path)
    _check_refind_per_input(tmp_path)
    _check_excerpt_required(tmp_path)
    _check_excerpt_figures(tmp_path)
    _check_excerpt_doubts(tmp_path)
    _check_other_currencies(tmp_path)
    _check_calc_tolerance(tmp_path)
    _check_worked_out(tmp_path)
    _check_calc_inputs(tmp_path)
    _check_calc_chains(tmp_path)


def test_label_literals_need_no_declaration(tmp_path):
    from ucd.spec.numbers import format_value, label_literals, name_literals
    assert label_literals("Q3 of FY26 and H1 2030: Phase 2 needs 2 vessels") == ("Q3", "FY26", "H1", "2030", "2")
    assert label_literals("Option 3, Wave 1, Step 12, Stage 2, FY2027, 1900 and 2100") == (
        "3", "1", "12", "2", "FY2027", "1900", "2100")
    assert label_literals("Q5, H3, FY202, 2101, 1899, Phase 100, 2.5% and 3 vessels") == ()
    assert label_literals("phase 2, option 3, PHASE 3 and stage 4") == ()  # the words as the shape rule writes them
    # not labels: a thousands separator (which must not raise), a sign, a suffix, lower-case letters, and a label
    # word inside a longer word
    assert label_literals("1,950 passengers, -2030, the 1990s, 2030%, q3, h1, fy26, SubStep 4 and MultiStage 2") == ()
    assert label_literals(format_value(18900, "passengers", 0)) == ()
    ops = [
        {"op": "replace", "path": "/storyline/next_steps/0",
         "value": "Ask lessors in Q3 of FY26 for a quote with a lease term that ends in 2029."},
        {"op": "replace", "path": "/storyline/next_steps/2",
         "value": "Bring the purchase back to the board in H1 FY2028, as Phase 2 of the plan."},
        {"op": "add", "path": "/slides/2/footnotes/-",
         "value": "Option 3 follows Wave 1, Step 4 and Stage 2, as the fleet did in 1999 and will in 2100."},
        {"op": "replace", "path": "/registers/levers/0/name", "value": "100-day plan"},
        {"op": "add", "path": "/slides/2/footnotes/-", "value": "The 100-day plan starts with the lease."},
        # an option name and a section title are names too, and a name that holds a shorter name is removed first
        {"op": "replace", "path": "/registers/options/1/name", "value": "Buy 2 electric ferries"},
        {"op": "replace", "path": "/sections/2/title", "value": "The 100-day plan"},
        {"op": "replace", "path": "/registers/levers/1/name", "value": "Extend the 100-day plan to 2 ports"},
        {"op": "add", "path": "/slides/1/footnotes/-", "value": "Buy 2 electric ferries is the costlier path."},
        {"op": "add", "path": "/slides/2/footnotes/-", "value": "Extend the 100-day plan to 2 ports if it works."},
    ]
    spec = _spec(tmp_path / "labels", ops)
    assert name_literals(spec) == frozenset({
        "100-day plan", "Emission limits tighten in 2030", "Buy 2 electric ferries", "The 100-day plan",
        "Extend the 100-day plan to 2 ports"})
    assert _d5(_findings(spec)) == {}
    # a name in meta.names, such as a product's, holds everywhere, in the storyline and the registers too, and only
    # as a whole: the 3 beside it is still a quantity
    product = [{"op": "add", "path": "/meta/names", "value": ["Pier 9", "MV7", "Harbour Line"]},
               {"op": "replace", "path": "/storyline/next_steps/0", "value": "Berth the MV7 at Pier 9 this season."},
               {"op": "replace", "path": "/registers/risks/0/evidence", "value": "Pier 9's lease ends."},
               {"op": "add", "path": "/slides/1/footnotes/-", "value": "The MV7 sails from Pier 9 and 3 others."}]
    spec = _spec(tmp_path / "product", product)
    assert {"Pier 9", "MV7"} < name_literals(spec) and "Harbour Line" not in name_literals(spec)
    found = _d5(_findings(spec))
    assert sorted(found) == ["/slides/1/footnotes/1"] and found["/slides/1/footnotes/1"].message == _types("3")
    # a name that reads as a quantity comes with a why, a name with no number adds nothing, and the finding points at
    # the entry that is no name, or at its missing why. A name covers its own number only: not one that a unit or a
    # scale word makes a quantity, nor the start or the end of a longer number, nor an amount with its currency sign
    # before it. A comma or a point before a name that starts with a letter is no part of a number, and a word that
    # only starts like a scale sign, after a space, scales nothing
    named = [{"op": "add", "path": "/meta/names",
              "value": ["Pier 9", {"text": "3M", "why": "Company name"}, "MV7", "MV8"]},
             {"op": "replace", "path": "/meta/title", "value": "What should 3M do next at Pier 9"},
             {"op": "add", "path": "/slides/1/footnotes/-", "value": "Pier 9% more, or MV7 million, or Pier 9 % less."},
             {"op": "add", "path": "/slides/1/footnotes/-", "value": "3M asks $3M or \u00a53M, not 9.3M or 2,3M."},
             {"op": "add", "path": "/slides/1/footnotes/-", "value": "Pier 9 \uc870\uc0ac, Pier 9 \uc870\uc6d0."},
             {"op": "add", "path": "/slides/1/footnotes/-", "value": "Pier 9\uc5b5\ub2ec\ub7ec, 9\u4e07\u672c."},
             {"op": "add", "path": "/slides/1/footnotes/-", "value": "Pier 9.5, Pier 9,500, then Pier 9, Pier 9. "
                                                                     "MV7,MV8 sail; in 2024,MV7,MV8 and 2025.MV8,MV7."}]
    spec = _spec(tmp_path / "named", named)
    assert {"Pier 9", "3M", "MV7"} < name_literals(spec)
    found = _findings(spec)
    assert [f for f in found if f.rule == "U-N3"] == []
    assert {pointer: finding.message for pointer, finding in _d5(found).items()} == {
        "/slides/1/footnotes/1": _types("9%", "MV7", "9"),
        "/slides/1/footnotes/2": _types("$3M", "\u00a53M", "9.3M", "2", "3M"),
        "/slides/1/footnotes/3": _types("9"), "/slides/1/footnotes/4": _types("9", "9"),
        "/slides/1/footnotes/5": _types("9.5", "9,500")}
    listed = [{"op": "add", "path": "/meta/names", "value": [
        "Pier 9", "2 ports", "MV7", {"text": "4K", "why": " "}, {"text": "3M"}]}]
    found = [f for f in _findings(_spec(tmp_path / "listed", listed)) if f.rule == "U-N3"]
    assert [(f.level, f.pointer) for f in found] == [
        ("fail", "/meta/names/1"), ("fail", "/meta/names/3/why"), ("fail", "/meta/names/4/why")]
    # a numeral is accepted only inside an occurrence of the whole name: "100-day plans" is not "100-day plan"
    partial = [{"op": "replace", "path": "/registers/levers/0/name", "value": "100-day plan"},
               {"op": "add", "path": "/slides/2/footnotes/-", "value": "Ports run 100-day plans each season."}]
    found = _d5(_findings(_spec(tmp_path / "partial", partial)))
    assert sorted(found) == ["/slides/2/footnotes/0"] and found["/slides/2/footnotes/0"].message == _types("100")


def test_quantities_are_never_label_literals(tmp_path):
    from ucd.spec.numbers import is_name, label_literals
    assert label_literals("3 vessels") == ()
    # nor is it a name, whatever currency, unit or scale sign it is written with, on either side; after a space, a scale
    # sign counts before a counter or a currency sign, or at the end of its word
    sales = "\u58f2\u4e0a 48"
    counters = "\u5186\u5143\u5713\u5706\uc6d0\u53f0\ub300\u4eba\uba85\u4e2a\uac1c\u4ef6\u7f8e"
    amounts = ("Sales 48 tn", "Sales 48 mn", "Sales 48 EUR", "Profit 48 $", "Rp 48", "Revenue usd 48", "Sales \u20ac48",
               sales + "\u5104\u30c9\u30eb", sales + "\u4e07\u8f86", sales + " \u5104")
    for amount in amounts + tuple(sales + " \u5104" + counter for counter in counters):
        assert not is_name(amount), amount
    for name in ("Route 9 TN", "Switch 2 \uc870\uc0ac", "PS5 Pro", "S&P 500 Index"):
        assert is_name(name), name
    typed = [
        {"op": "replace", "path": "/registers/levers/0/name", "value": "100-day plan"},
        {"op": "add", "path": "/slides/2/footnotes/-",
         "value": "Phase 2 of the 100-day plan brings 3 vessels and 2 crews within 100 days."},
        {"op": "replace", "path": "/storyline/next_steps/1", "value": "Name 3 vessels as standby for the season."},
    ]
    found = _d5(_findings(_spec(tmp_path / "typed", typed)))
    assert sorted(found) == ["/slides/2/footnotes/0", "/storyline/next_steps/1"]
    footnote = found["/slides/2/footnotes/0"]
    assert footnote.slide == "choice-verdict" and footnote.level == "fail"
    assert footnote.message == _types("3", "2", "100")  # Phase 2's 2 is a label, the second 2 a quantity
    assert found["/storyline/next_steps/1"].slide is None and found["/storyline/next_steps/1"].message == _types("3")
    declared = typed[:2] + [{"op": "add", "path": "/slides/2/literals", "value": [
        {"text": "3 vessels and 2 crews", "why": "The case counts the vessels and crews in words."},
        {"text": "within 100 days", "why": "The case gives the plan's length in words."}]}]
    found = _findings(_spec(tmp_path / "declared", declared))
    assert _d5(found) == {}
    assert _rule(found, "U-N3") == []  # 2 literals is the most a slide may declare, so exactly 2 passes
    asked = [
        {"op": "replace", "path": "/storyline/questions/0/text",
         "value": "Should Harbour Line buy 4 electric ferries?"},
        {"op": "replace", "path": "/slides/0/title", "value": "4 ferries"},
    ]
    found = _d5(_findings(_spec(tmp_path / "asked", asked)))
    assert sorted(found) == ["/slides/0/title", "/storyline/questions/0/text"]
    assert found["/slides/0/title"].slide == "choice-matrix"
    assert found["/storyline/questions/0/text"].slide is None
    # a quantity typed in full-width or Arabic-Indic digits is typed all the same
    for digit in (chr(0xFF14), chr(0x0664)):
        wide = [{"op": "replace", "path": "/storyline/next_steps/1", "value": "Name " + digit + " vessels as standby."}]
        found = _d5(_findings(_spec(tmp_path / ("wide-%x" % ord(digit)), wide)))
        assert sorted(found) == ["/storyline/next_steps/1"] and found["/storyline/next_steps/1"].message == _types("4")
    # so is one typed with a leading dot, straight after a dot, as a range or after a currency's letters
    beside = [{"op": "replace", "path": "/storyline/next_steps/0", "value": "Add .5 points and free approx.40% of it."},
              {"op": "replace", "path": "/storyline/next_steps/1", "value": "Save US$4M, 15%-35% or +/-7 crews."}]
    found = _d5(_findings(_spec(tmp_path / "beside", beside)))
    assert {pointer: f.message for pointer, f in found.items()} == {
        "/storyline/next_steps/0": _types(".5", "40%"),
        "/storyline/next_steps/1": _types("$4M", "15%", "35%", "7")}
    # a slide's source line is prose too: the chrome draws it, so its numerals are checked before render
    cited = [{"op": "replace", "path": "/slides/2/source", "value": "Source: Harbour Line case, page 12, Exhibit 3"}]
    found = _d5(_findings(_spec(tmp_path / "cited", cited)))
    assert sorted(found) == ["/slides/2/source"]
    assert found["/slides/2/source"].slide == "choice-verdict"
    assert found["/slides/2/source"].message == _types("12", "3")
    # the pins on where D5 looks, how far a declared literal reaches and U-N4's filled-only edge live in this test
    _check_prose_paths(tmp_path)
    _check_body_prose(tmp_path)
    _check_literal_scope(tmp_path)
    _check_removed_gap(tmp_path)
    _check_quantities_in_names(tmp_path)
    _check_scale_after_token(tmp_path)
    _check_ghost_placeholders(tmp_path)
