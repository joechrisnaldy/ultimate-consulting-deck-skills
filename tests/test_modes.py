"""What the modes other than case share with it and where they differ: the checks that run in each, the slides a deck
is made of, and the specs new_spec.py starts them from.

as_mode turns base-case into a deck of another mode, so the fixtures of a rule that runs in several modes prove it in
each of them.
"""
import json
import shutil

import jsonpatch
import pytest

from build_helpers import TITLE_BOX, _at, _build, _slide_texts, _summary
from test_rule_fixtures import BASE, FIXTURES, _check, _load_patch
from test_workbook import _book, _records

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


def _written(folder, document: dict):
    """The document as a spec folder beside base-case's inputs."""
    folder.mkdir(parents=True)
    (folder / "deck.json").write_text(json.dumps(document), encoding="utf-8")
    shutil.copytree(BASE / "inputs", folder / "inputs")
    return folder


def _spec(folder, document: dict):
    from ucd.spec.load import load_spec
    return load_spec(_written(folder, document))


def _quick(slides: int) -> dict:
    """base-case's first slides as a quick deck: no sections, no executive summary."""
    document = as_mode(_document(), "quick")
    story = {key: value for key, value in document["storyline"].items() if key != "exec_rows"}
    kept = [{key: value for key, value in slide.items() if key != "section"} for slide in document["slides"][:slides]]
    return {**{key: value for key, value in document.items() if key != "sections"}, "storyline": story, "slides": kept}


def _no_dividers(document: dict) -> dict:
    return {**document, "meta": {**document["meta"], "dividers": False}}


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


def test_dividers_false_leaves_out_only_dividers(tmp_path):
    from ucd.compile.compiler import plan
    whole = plan(_spec(tmp_path / "with", _document()))
    said = plan(_spec(tmp_path / "true", {**_document(), "meta": {**_document()["meta"], "dividers": True}}))
    fewer = plan(_spec(tmp_path / "without", _no_dividers(_document())))

    def seen(planned) -> list:
        return [(entry.kind, (entry.slide or {}).get("id"), (entry.section or {}).get("id")) for entry in planned]
    assert seen(said) == seen(whole) and sum(1 for entry in whole if entry.kind == "divider") == 3
    assert seen(fewer) == [entry for entry in seen(whole) if entry[0] != "divider"]
    assert [entry.kind for entry in fewer[:4]] == ["cover", "exec_summary", "agenda", "content"]


def test_storyline_md_keeps_section_headings_without_dividers(tmp_path):
    from ucd.emit.storyline import storyline_md
    twins = _patched({"op": "replace", "path": "/sections/1/title", "value": "The choice"})  # two share a title
    loose = _patched({"op": "remove", "path": "/slides/8/section"},
                     {"op": "replace", "path": "/slides/2/role", "value": "backup"})
    for name, document in (("base", _document()), ("twins", twins), ("loose", loose)):
        whole = storyline_md(_spec(tmp_path / name / "with", document))
        assert whole.count("\n## ") >= 3, name
        assert storyline_md(_spec(tmp_path / name / "without", _no_dividers(document))) == whole, name


def test_quick_deck_is_only_its_slides(tmp_path):
    from ucd.compile.compiler import plan
    from pptx import Presentation
    assert [entry.kind for entry in plan(_spec(tmp_path / "three", _quick(3)))] == ["content"] * 3
    backed = jsonpatch.apply_patch(_quick(3), [{"op": "add", "path": "/slides/0/role", "value": "backup"}])
    order = [(entry.kind, entry.slide["id"]) for entry in plan(_spec(tmp_path / "backed", backed))]
    assert order == [("content", "choice-refit"), ("content", "choice-verdict"), ("backup", "choice-matrix")]
    out = tmp_path / "out" / "one.pptx"
    run = _build(_written(tmp_path / "one", _quick(1)), "--out", out)
    assert run.returncode == 0, run.stderr
    summary = _summary(run)
    assert summary["ok"] is True and summary["draft"] is False and summary["slides"] == 1
    [text] = _slide_texts(out)
    [title] = _at(Presentation(str(out)).slides[0], TITLE_BOX)
    assert "1" in text.splitlines()  # its page number
    told = (out.parent / "storyline.md").read_text(encoding="utf-8")
    assert "- " + title in told.splitlines() and "## " not in told


@pytest.mark.parametrize("name", ["no-dividers", "quick"])
def test_workbook_pages_are_the_pages_of_the_deck(tmp_path, name):
    from pptx import Presentation
    document = _quick(2) if name == "quick" else _no_dividers(_document())
    out = tmp_path / "out" / "deck.pptx"
    run = _build(_written(tmp_path / name, document), "--out", out)
    assert run.returncode == 0, run.stderr
    titles = {k: _at(slide, TITLE_BOX) for k, slide in enumerate(Presentation(str(out)).slides, start=1)}
    index = _records(_book(out.with_name("deck-sources.xlsx"))["Index"], "Page")
    assert len(index) == len(document["slides"])
    assert all(record["Title"] in titles[int(record["Page"])] for record in index), (index, titles)
