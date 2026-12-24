"""The rule fixture harness: every rule has a fixture, each fixture raises exactly its rule, base-case raises none.

A folder fixtures/rules/<ID>/ holds patch.json, one patch that must raise exactly <ID>, and any extra input files that
patch needs. It may also hold also.json, a list of patches that must each raise exactly <ID>, and clean.json, a list
of patches that must each raise no finding at all; those two are applied to base-case with base-case's own inputs.
The fixtures of a rule that runs in one mode other than case are applied to base-case turned into that mode by as_mode.
"""
import json
import shutil
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures"
BASE = FIXTURES / "base-case"
RULE_FIXTURES = sorted((FIXTURES / "rules").glob("*/patch.json"))
PATCH_FILES = ("patch.json", "also.json", "clean.json")  # every other file of a rule folder is an input for patch.json
# A JSON fixture never holds a dash in any spelling, so it writes a marker instead
DASH_MARKERS = {"<EM DASH>": chr(0x2014), "<EN DASH>": chr(0x2013)}
# The level of each rule, as the rule tables give it
LEVELS = {
    "A-01": "fail", "A-02": "fail", "A-04": "warn", "A-05": "warn", "A-07": "fail", "A-09": "warn", "A-12": "warn",
    "B-04": "fail", "U-T1": "fail", "U-T2": "fail", "U-T3": "fail", "U-P1": "fail", "U-P2": "fail", "U-P3": "fail",
    "U-C1": "fail", "U-C2": "fail", "U-C3": "fail", "U-C4": "fail", "U-R1": "fail", "U-R2": "fail", "U-R3": "fail",
    "U-W1": "fail", "U-Q1": "fail", "U-Q2": "fail", "U-L1": "fail", "U-S1": "fail", "U-S2": "fail",
    "U-I1": "fail", "U-S3": "fail", "U-S4": "fail",
    "V-01": "fail", "V-02": "warn", "B-08": "fail", "D5": "fail", "U-N1": "fail", "U-N2": "warn", "U-N3": "fail",
    "U-N4": "warn", "U-D1": "fail", "U-D2": "fail",
}

# The rules that never run in case mode, each with the mode its fixtures are checked in
MODE_OF = {"U-S1": "strategy", "U-S2": "quick", "U-S3": "restyle", "U-S4": "restyle", "U-D1": "deep", "U-D2": "deep"}
QUICK_SLIDES = 3  # how many of its slides base-case keeps as a quick deck


def _restyled(document):
    """What a restyled base-case has beside another deck: the old deck among its inputs, and the map."""
    first, second = (slide["id"] for slide in document["slides"][:2])
    return {"inputs": [*document["inputs"], {"id": "in-2", "file": "old.pptx", "kind": "pptx",
                                             "text_path": "inputs/in-2.txt"}],
            "restyle": {"input_id": "in-2", "old_slides": 3, "slides": [
                {"from": 1, "to": [], "why": "the old cover"},
                {"from": 2, "to": [first, second], "dropped": [{"text": "58%", "why": "the refit cost shows it"}]},
                {"from": 3, "to": [second], "dropped": [{"text": "71.123", "why": "older year"},
                                                        {"text": "66.5", "why": "older year"}]}]}}


# the claims of base-case's issue tree that each slide of a deep base-case tests, by the slide's place
TESTS = {1: ["cheaper", "leave-early"], 3: ["insured"], 5: ["standby"], 6: ["earnings"], 7: ["borrow"]}
TREE = {"kind": "issue_tree", "question": "Which ferries should Harbour Line run next?", "show": "verdicts"}
TREE_SLIDE = 2


def _deepened(document):
    """The slides of a deep base-case: some name the claims they test, and one draws the issue tree."""
    slides = [{**slide, "tests": TESTS[k]} if k in TESTS else slide for k, slide in enumerate(document["slides"])]
    slides[TREE_SLIDE] = {**{key: value for key, value in slides[TREE_SLIDE].items() if key != "layout"}, "body": TREE,
                          "highlight": "Partly holds"}
    return {"slides": slides}


def as_mode(document, mode):
    """document in that mode, with neither the case questions nor the sections' links to them; a strategy deck names
    its storyline, a quick deck keeps its first slides alone, with no sections and no executive summary, a restyled one
    maps the three slides of an old deck, inputs/in-2.txt, to its first two, and a deep one tests the claims of the
    issue tree."""
    story = {key: value for key, value in document["storyline"].items() if key != "questions"}
    if mode == "quick":
        kept = [{key: value for key, value in slide.items() if key != "section"}
                for slide in document["slides"][:QUICK_SLIDES]]
        return {**{key: value for key, value in document.items() if key != "sections"},
                "meta": {**document["meta"], "mode": mode}, "slides": kept,
                "storyline": {key: value for key, value in story.items() if key != "exec_rows"}}
    story = {**story, "type": "strategy"} if mode == "strategy" else story
    own = {"restyle": _restyled, "deep": _deepened}.get(mode, lambda _: {})(document)
    sections = [{key: value for key, value in section.items() if key != "question"} for section in document["sections"]]
    return {**document, "meta": {**document["meta"], "mode": mode}, "storyline": story, "sections": sections, **own}


def _with_dashes(value):
    """value with every dash marker in every string, object keys included, swapped for its character."""
    if isinstance(value, str):
        for marker, dash in DASH_MARKERS.items():
            value = value.replace(marker, dash)
        return value
    if isinstance(value, dict):
        return {_with_dashes(key): _with_dashes(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_with_dashes(item) for item in value]
    return value


def _swap_ops(ops):
    return [dict(op, value=_with_dashes(op["value"])) if "value" in op else op for op in ops]


def _load_patch(path):
    import jsonpatch
    return _swap_ops(jsonpatch.load_patch(path))


def _load_patches(path):
    """The patches of an also.json or clean.json, or none when the file is absent."""
    import jsonpatch
    return [_swap_ops(ops) for ops in jsonpatch.load_patch(path)] if path.is_file() else []


def _core():
    from ucd.checks import core
    return core


def _context(spec):
    """The context check.py builds: ExtractIndex.for_spec(spec), an index of the text extracted from each input that
    has a text_path, or None when none has one."""
    from ucd.extract.text import ExtractIndex
    return _core().CheckContext(extracted=ExtractIndex.for_spec(spec), only_slide=None)


def _check(folder, document, extras):
    """Write document into folder with base-case's inputs, the extra files copied over them, and check it."""
    from ucd.spec.load import load_spec
    folder.mkdir()
    (folder / "deck.json").write_text(json.dumps(document), encoding="utf-8")
    for kept in ("inputs", "media"):
        shutil.copytree(BASE / kept, folder / kept)
    for extra in extras:
        shutil.copyfile(extra, folder / "inputs" / extra.name)
    spec = load_spec(folder / "deck.json")
    return _core().run_checks(spec, _context(spec))


def test_every_rule_has_a_fixture():
    registry = _core().REGISTRY
    assert len(registry) >= 1
    assert set(registry) == set(LEVELS)
    assert {rule_id: info.level for rule_id, info in registry.items()} == LEVELS
    missing = sorted(rule_id for rule_id in registry if not (FIXTURES / "rules" / rule_id / "patch.json").is_file())
    assert missing == []


@pytest.mark.parametrize("patch_path", RULE_FIXTURES, ids=lambda path: path.parent.name)
def test_rule_fixture_raises_exactly_its_rule(tmp_path, patch_path):
    import jsonpatch
    from ucd.spec.load import read_document
    folder, rule_id = patch_path.parent, patch_path.parent.name
    base = read_document(BASE)
    base = as_mode(base, MODE_OF[rule_id]) if rule_id in MODE_OF else base
    extras = [path for path in sorted(folder.iterdir()) if path.is_file() and path.name not in PATCH_FILES]
    cases = [("patch", _load_patch(patch_path), extras, {rule_id})]
    cases += [("also-%d" % k, ops, [], {rule_id}) for k, ops in enumerate(_load_patches(folder / "also.json"))]
    cases += [("clean-%d" % k, ops, [], set()) for k, ops in enumerate(_load_patches(folder / "clean.json"))]
    for name, ops, files, expected in cases:
        result = _check(tmp_path / name, jsonpatch.apply_patch(base, ops), files)
        seen = [(f.rule, f.level, f.pointer, f.message) for f in result.findings]
        assert {f.rule for f in result.findings} == expected, (name, seen)
        assert all(f.level == LEVELS[rule_id] for f in result.findings), (name, seen)


def test_a_deck_with_no_slides_is_not_a_finished_one(tmp_path):
    from ucd.spec.load import read_document
    document = read_document(BASE)
    document = {**document, "slides": [], "storyline": {**document["storyline"], "next_steps": ["[Insert a step]"]}}
    assert "U-P2" not in {f.rule for f in _check(tmp_path / "empty", document, []).findings}


def test_missing_verdicts_and_notes_make_one_finding(tmp_path):
    import jsonpatch
    from ucd.checks.judged import JUDGED_RULES
    from ucd.spec.load import read_document
    base = read_document(BASE)
    unnoted = [{"op": "remove", "path": "/qa/judged/B-01"}, {"op": "remove", "path": "/qa/judged/G-03"},
               {"op": "replace", "path": "/qa/judged/B-02", "value": {"verdict": "pass"}},
               {"op": "replace", "path": "/qa/judged/G-05", "value": {"verdict": "n/a", "note": " "}}]
    for name, ops, verdicts, notes in (
            ("both", unnoted, ["B-01", "G-03"], ["B-02", "G-05"]), ("verdicts", unnoted[:2], ["B-01", "G-03"], []),
            ("notes", unnoted[2:], [], ["B-02", "G-05"]),
            ("none", [{"op": "replace", "path": "/qa/judged", "value": {}}], list(JUDGED_RULES), [])):
        [finding] = _check(tmp_path / name, jsonpatch.apply_patch(base, ops), []).findings
        assert (finding.rule, finding.pointer) == ("U-Q1", "/qa/judged"), name
        said = [part for part, ids in (("no verdict for " + ", ".join(verdicts), verdicts),
                                       ("no note for " + ", ".join(notes), notes)) if ids]
        assert finding.message == "the filled deck has " + "; ".join(said), name
        assert all(word in finding.fix for word in ("Read the deck against each", "pass, fail or n/a", "note")), name


def test_base_case_has_no_findings(tmp_path):
    import jsonpatch
    from ucd.checks import judged, rules_storyline
    from ucd.spec.load import load_spec, read_document
    assert judged.JUDGED_RULES == ("B-01", "B-02", "B-03", "B-07", "B-11", "G-01", "G-02", "G-03", "G-04", "G-05",
                                   "TITLES-ONLY", "V-02-JUDGED")
    assert judged.CHECKPOINTS == ("cp1", "cp2", "cp3")
    with pytest.raises(TypeError):  # read-only, so nothing can change which ids A-07 resolves
        rules_storyline.ID_KEYS["source_id"] = "source"
    core = _core()
    spec = load_spec(BASE)
    result = core.run_checks(spec, _context(spec))
    assert result.findings == ()
    assert result.ok and result.crashed == ()
    assert result.rules_run + result.rules_skipped == len(core.REGISTRY)
    assert len(core.REGISTRY) == len(LEVELS)
    # a case deck: every rule but another mode's runs on it
    assert result.rules_run == sum("case" in info.modes for info in core.REGISTRY.values())
    assert set(MODE_OF) - {"U-D2"} == {rule_id for rule_id, info in core.REGISTRY.items() if "case" not in info.modes}
    # the estimate of A-07's clean.json rests on its assumptions alone, so it lists no inputs. Built on a data point it
    # must list that point: A-07 finds no list, and B-08 the point the calc names
    [[source, estimate]] = _load_patches(FIXTURES / "rules" / "A-07" / "clean.json")
    built_on = dict(estimate, value=dict(estimate["value"], calc="lease_cost * 312.5"))
    found = _check(tmp_path / "estimate", jsonpatch.apply_patch(read_document(BASE), [source, built_on]), []).findings
    assert sorted((f.rule, f.pointer) for f in found) == [
        (rule_id, "/data_points/%d/derived_from" % len(spec.points)) for rule_id in ("A-07", "B-08")], found
