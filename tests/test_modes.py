"""What the modes other than case share with it and where they differ: the checks that run in each, the slides a deck
is made of, and the specs new_spec.py starts them from.

as_mode turns base-case into a deck of another mode, so the fixtures of a rule that runs in several modes prove it in
each of them.
"""
import jsonpatch
import pytest

from test_rule_fixtures import BASE, FIXTURES, _check, _load_patch

# the rules that run in strategy mode as in case mode and whose own fixture proves it there
SHARED_RULES = ("U-C2", "U-Q1", "U-Q2", "U-R1", "U-R2", "U-R3", "U-T3", "U-W1")
WEB_SOURCE = {"op": "add", "path": "/sources/-", "value": {
    "id": "src-web", "kind": "web", "name": "Harbour authority emission notice", "tier": "T1",
    "url": "https://example.org/harbour-emission-notice"}}


def _document() -> dict:
    from ucd.spec.load import read_document
    return read_document(BASE)


def _patched(*ops: dict) -> dict:
    return jsonpatch.apply_patch(_document(), list(ops))


def as_mode(document: dict, mode: str) -> dict:
    """document in that mode, with neither the case questions nor the sections' links to them."""
    story = {key: value for key, value in document["storyline"].items() if key != "questions"}
    sections = [{key: value for key, value in section.items() if key != "question"} for section in document["sections"]]
    return {**document, "meta": {**document["meta"], "mode": mode}, "storyline": story, "sections": sections}


def _found(folder, document: dict) -> list:
    """(rule, pointer, message) of every finding on the document."""
    return [(f.rule, f.pointer, f.message) for f in _check(folder, document, []).findings]


def _rules(folder, document: dict) -> set:
    return {rule_id for rule_id, _, _ in _found(folder, document)}


def test_sound_strategy_deck_has_no_findings(tmp_path):
    assert _found(tmp_path / "strategy", as_mode(_document(), "strategy")) == []


@pytest.mark.parametrize("rule_id", SHARED_RULES)
def test_rules_that_guard_every_mode(tmp_path, rule_id):
    broken = jsonpatch.apply_patch(_document(), _load_patch(FIXTURES / "rules" / rule_id / "patch.json"))
    assert _rules(tmp_path / "strategy", as_mode(broken, "strategy")) == {rule_id}


def test_strategy_options_need_three_and_one_winner(tmp_path):
    two = _patched({"op": "remove", "path": "/registers/options/1"})
    [(rule_id, pointer, message)] = _found(tmp_path / "two", as_mode(two, "strategy"))
    assert (rule_id, pointer) == ("U-C3", "/registers/options") and "2 options" in message
    assert "question" not in message  # a strategy deck has none
    undecided = _patched({"op": "remove", "path": "/registers/options/2/winner"})
    [(rule_id, pointer, message)] = _found(tmp_path / "undecided", as_mode(undecided, "strategy"))
    assert (rule_id, pointer) == ("U-C4", "/registers/options") and "0 options marked winner" in message
    assert "question" not in message
    unnamed = _patched({"op": "replace", "path": "/storyline/exec_rows/3/text", "value": "Revisit the fleet by 2030."})
    assert _rules(tmp_path / "unnamed", as_mode(unnamed, "strategy")) == {"U-C4"}
    # a deck that compares no options needs none; its slides must not name any either, so the matrix goes too
    kept = [{"op": "replace", "path": "/registers/options", "value": []},
            {"op": "replace", "path": "/slides/0/body", "value": {
                "kind": "icon_rows", "rows": [{"icon": "ship", "head": "Lease", "desc": "Keeps cash free"}]}}]
    assert not {"U-C3", "U-C4"} & _rules(tmp_path / "none", as_mode(_patched(*kept), "strategy"))


def test_research_approval_counts_in_every_mode(tmp_path):
    approval = [{"source_id": "src-web", "note": "Yes on the first round"}]
    approved = _patched(WEB_SOURCE, {"op": "add", "path": "/meta/research_approvals", "value": approval})
    older = _patched(WEB_SOURCE, {"op": "add", "path": "/meta/outside_case_approvals", "value": approval})
    assert _found(tmp_path / "case", approved) == [] == _found(tmp_path / "older", older)
    assert _found(tmp_path / "strategy", as_mode(approved, "strategy")) == []
    # each mode is told the field that fits it
    [(_, _, case)] = _found(tmp_path / "case-no", _patched(WEB_SOURCE))
    [(_, _, strategy)] = _found(tmp_path / "strategy-no", as_mode(_patched(WEB_SOURCE), "strategy"))
    assert "outside_case_approvals" in case and "research_approvals" not in case
    assert "research_approvals" in strategy and "case" not in strategy


def test_quick_needs_two_checkpoints(tmp_path):
    from ucd.checks import judged
    assert judged.checkpoints_for("quick") == ("cp1", "cp3")
    assert {judged.checkpoints_for(mode) for mode in ("case", "strategy", "deep", "restyle")} == {judged.CHECKPOINTS}
    no_storyline_stop = as_mode(_patched({"op": "remove", "path": "/qa/checkpoints/cp2"}), "quick")
    assert "U-Q2" not in _rules(tmp_path / "two", no_storyline_stop)
    not_delivered = as_mode(_patched({"op": "remove", "path": "/qa/checkpoints/cp3"}), "quick")
    assert "U-Q2" in _rules(tmp_path / "one", not_delivered)
