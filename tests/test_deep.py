"""Deep mode: the issue tree as each slide draws it, and the spec new_spec.py starts a deep deck from.

test_rule_fixtures.as_mode turns base-case into a deep deck; its issue tree is registers.branches of base-case: three
branches with two claims each, and one that was cut.
"""
import dataclasses
import json
import re

import pytest
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from build_helpers import REPO, _build, _slide_texts, _summary
from test_components import _bounds, _draw, _overlap, _text
from test_helpers import _last_json, _refused, _run
from test_modes import _document, _found, _written
from test_rule_fixtures import BASE, as_mode
from test_workbook import _book, _by_label, _page

QUESTION = "Which ferries should Harbour Line run next?"
CUT = "Not pursued: The city sets the fares"
SCAFFOLD = {3: 12, 4: 14, 5: 16}  # the content slides of a new deep spec, by its branches


def _tree(show="verdicts") -> dict:
    return {"kind": "issue_tree", "question": QUESTION, "show": show}


def _spec_with(branches: list):
    """base-case with these branches as its issue tree."""
    from ucd.spec.freeze import freeze
    from ucd.spec.load import load_spec
    base = load_spec(BASE)
    registers = dict(base.deck["registers"], branches=branches)
    return dataclasses.replace(base, deck=freeze(dict(base.deck, registers=registers)))


def _branches(shape: list, claim="Buyers of ferries will wait a year") -> list:
    """Branches with as many claims as shape says, 0 for a branch that was cut."""
    leaf = {"claim": claim, "test": "Ask five buyers", "verdict": "holds", "finding": "Four of the five will"}
    return [{"id": "b%d" % k, "claim": "Branch %d is worth a look" % k,
             **({"leaves": [dict(leaf, id="b%d-%d" % (k, n)) for n in range(count)]} if count else
                {"cut": "Nobody at Harbour Line can move it"})} for k, count in enumerate(shape)]


def _place(slide, text: str) -> tuple:
    [found] = [_bounds(shape) for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text == text]
    return found


def test_the_tree_shows_the_tests_first_and_the_verdicts_later(tmp_path):
    _, _, deck, slide, ledger = _draw(tmp_path, "issue_tree", "filled")
    lines = _text(slide).split("\n")
    assert deck.report.warnings == () and ledger.highlights == ()
    assert {QUESTION, "A lease beats a refit and a purchase", "Insurers will cover older ferries", "Fails",
            "Partly holds", "Holds", CUT, "$3.2M a year against $12.0M at once"} <= set(lines)
    assert "Ask three insurers for terms" not in lines
    from ucd.spec.freeze import freeze
    lines = _text(_draw(tmp_path, "issue_tree", "filled", freeze(_tree("tests")))[3]).split("\n")
    assert {"Ask three insurers for terms", CUT} <= set(lines)
    assert not {"Holds", "Fails", "Lessors agree only when asked at the start"} & set(lines)


def test_each_claim_stands_beside_its_branch(tmp_path):
    slide = _draw(tmp_path, "issue_tree", "filled")[3]
    question, branch = _place(slide, QUESTION), _place(slide, "Harbour Line can handle the risks")
    claims = [_place(slide, "Insurers will cover older ferries"), _place(slide, "A standby vessel is within reach")]
    assert question[2] < branch[0] and all(branch[2] < claim[0] for claim in claims)
    assert branch[1] <= claims[0][1] and claims[1][3] <= branch[3] + 0.1
    boxes = [_bounds(shape) for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text]
    assert not [(a, b) for k, a in enumerate(boxes) for b in boxes[k + 1:] if _overlap(a, b)]
    assert len([shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.LINE]) > 10


def test_an_open_claim_and_a_ghost_tree(tmp_path):
    [branch, *others] = _branches([2, 2, 2])
    leaf = {key: value for key, value in branch["leaves"][0].items() if key not in ("verdict", "finding")}
    spec = _spec_with([dict(branch, leaves=[leaf, branch["leaves"][1]]), *others])
    assert "Open" in _text(_draw(tmp_path, "issue_tree", "filled", spec=spec)[3]).split("\n")
    ghost = _text(_draw(tmp_path, "issue_tree", "ghost")[3])
    assert "Issue tree" in ghost and "Harbour Line can handle the risks" in ghost and QUESTION in ghost


@pytest.mark.parametrize("shape", [[2, 2, 2], [2, 2, 2, 0], [3, 2, 2, 2], [3, 2, 2, 2, 2], [4, 3, 3, 0, 0]])
def test_trees_that_fit(tmp_path, shape):
    from ucd.spec.freeze import freeze
    from ucd.draw.geometry import BODY
    for show in ("tests", "verdicts"):
        deck, slide = _draw(tmp_path, "issue_tree", "filled", freeze(_tree(show)), spec=_spec_with(_branches(shape)))[2:4]
        assert deck.report.warnings == (), (show, deck.report.warnings)
        assert max(_bounds(shape)[3] for shape in slide.shapes) <= BODY.y + BODY.h + 0.01


def test_a_tree_too_large_says_so_and_stays_in_its_box(tmp_path):
    from ucd.draw.geometry import BODY
    deck, slide = _draw(tmp_path, "issue_tree", "filled", spec=_spec_with(_branches([4, 4, 4, 4, 4])))[2:4]
    told = [warning for warning in deck.report.warnings if warning.label == "issue_tree:"]
    assert len(told) == 1 and "20 rows" in told[0].text and told[0].cut_pct > 10, deck.report.warnings
    assert max(_bounds(shape)[3] for shape in slide.shapes) <= BODY.y + BODY.h + 0.01
    long = _spec_with(_branches([3, 3, 3], claim="Buyers of ferries will wait for the new limits " * 5))
    told = [warning for warning in _draw(tmp_path, "issue_tree", "filled", spec=long)[2].report.warnings
            if warning.label == "issue_tree:"]
    assert len(told) == 1 and "Buyers of ferries" in told[0].text


def test_a_word_wider_than_its_column_is_reported(tmp_path):
    for claim, question in (("Donaudampfschifffahrtsgesellschaft", QUESTION), ("Short", "Rechtsschutzversicherung")):
        from ucd.spec.freeze import freeze
        deck = _draw(tmp_path, "issue_tree", "filled", freeze({**_tree(), "question": question}),
                     spec=_spec_with(_branches([2, 2, 2], claim=claim)))[2]
        assert {warning.kind for warning in deck.report.warnings} == {"word_too_wide"}, (claim, deck.report.warnings)


def test_a_tree_needs_branches_and_a_full_slide(tmp_path):
    from ucd.components.base import BodyError
    from ucd.draw.geometry import BODY, Box
    with pytest.raises(BodyError, match="registers.branches"):
        _draw(tmp_path, "issue_tree", "filled", spec=_spec_with([]))
    with pytest.raises(BodyError, match="layout to full"):
        _draw(tmp_path, "issue_tree", "filled", box=Box(BODY.x, BODY.y, 6.0, BODY.h))


def test_a_deep_deck_has_no_findings_and_builds(tmp_path):
    document = as_mode(_document(), "deep")
    assert _found(tmp_path / "checked", document) == []
    run = _build(_written(tmp_path / "deep", document), "--out", tmp_path / "out" / "deep.pptx")
    told = _summary(run)
    assert run.returncode == 0 and told["draft"] is False, run.stderr
    texts = _slide_texts(tmp_path / "out" / "deep.pptx")
    assert any(CUT in text and "Fails" in text for text in texts)
    # the numbers in the findings the tree draws are traced like any other: they are on the sheet of its page
    from ucd.spec.load import load_spec
    spec = load_spec(BASE)
    labels = {spec.points[point]["label"] for point in ("lease_cost", "refit_cost", "rev_25", "cost_25", "elec_cost")}
    assert labels <= set(_by_label(_page(_book(tmp_path / "out" / "deep-sources.xlsx"), "choice-verdict")))


def test_a_typed_number_in_a_claim_is_found(tmp_path):
    document = as_mode(_document(), "deep")
    document["registers"]["branches"][0]["leaves"][0]["finding"] = "It saves $4.7M a year"
    assert [(rule, pointer) for rule, pointer, _ in _found(tmp_path / "typed", document)] == [
        ("D5", "/registers/branches/0/leaves/0/finding")]


def test_the_count_word_counts_the_branches_that_were_kept(tmp_path):
    document = as_mode(_document(), "deep")
    [slide] = [slide for slide in document["slides"] if (slide.get("body") or {}).get("kind") == "issue_tree"]
    slide["count_word"] = 3
    assert _found(tmp_path / "three", document) == []
    slide["count_word"] = 4
    assert [rule for rule, _, _ in _found(tmp_path / "four", document)] == ["A-04"]


def test_deep_options_need_three_and_one_winner(tmp_path):
    document = as_mode(_document(), "deep")
    document["registers"]["options"] = document["registers"]["options"][1:]
    assert "U-C3" in {rule for rule, _, _ in _found(tmp_path / "two", document)}


@pytest.mark.parametrize("branches", SCAFFOLD)
def test_deep_scaffold_passes_and_builds(tmp_path, branches):
    given = [] if branches == 3 else ["--branches", branches]
    run = _run("new_spec.py", "--mode", "deep", "--slug", "harbour", *given, "--dir", tmp_path)
    told = _last_json(run.stdout)
    assert run.returncode == 0 and told["ok"] and told["branches"] == branches, run.stderr
    assert told["slides"] == SCAFFOLD[branches] and told["sections"] == branches + 3
    checked = _run("check.py", tmp_path / "harbour")
    assert checked.returncode == 0 and _last_json(checked.stdout)["warns"] == 0, checked.stderr
    built = _build(tmp_path / "harbour", "--out", tmp_path / "out" / "harbour.pptx")
    assert built.returncode == 0, built.stderr
    assert len(Presentation(str(tmp_path / "out" / "harbour.pptx")).slides) == SCAFFOLD[branches] + branches + 3 + 4
    deck = json.loads((tmp_path / "harbour" / "deck.json").read_text(encoding="utf-8"))
    assert [branch["id"] for branch in deck["registers"]["branches"]] == [s["id"] for s in deck["sections"]][1:-2]


def test_deep_options_are_refused_where_they_do_not_belong(tmp_path):
    for count in (0, 2, 6):
        _refused(_run("new_spec.py", "--mode", "deep", "--slug", "x", "--branches", count, "--dir", tmp_path),
                 "--branches must be 3 to 5")
    _refused(_run("new_spec.py", "--mode", "quick", "--slug", "x", "--branches", 3, "--dir", tmp_path),
             "--branches is an option of --mode deep")
    _refused(_run("new_spec.py", "--mode", "deep", "--slug", "x", "--questions", 3, "--dir", tmp_path),
             "--questions is an option of --mode case")
    assert not (tmp_path / "x").exists() and REPO.is_dir()


def test_the_deep_guide_gives_the_numbers_the_code_uses(monkeypatch):
    from ucd.checks import rules_deep
    from ucd.spec.registers import VERDICTS
    monkeypatch.syspath_prepend(str(REPO / "skills" / "ultimate-consulting-deck" / "scripts"))
    import new_spec
    path = REPO / "skills" / "ultimate-consulting-deck" / "references" / "modes" / "deep.md"
    guide = " ".join(path.read_text(encoding="utf-8").split())
    words = ("one", "two", "three", "four", "five")
    fewest, most, few, many = (words[n - 1] for n in (*rules_deep.KEPT_BRANCHES, *rules_deep.LEAVES))
    assert new_spec.BRANCHES == rules_deep.KEPT_BRANCHES
    assert "**%s to %s branches, %s to %s claims each.**" % (fewest.capitalize(), most, few, many) in guide
    assert "%d content slides with three branches, %d with five" % (SCAFFOLD[3], SCAFFOLD[5]) in guide
    assert set(VERDICTS) == set(re.findall(r"\| `(\w+)` \| ", guide.split("| Verdict | When |")[1]))
