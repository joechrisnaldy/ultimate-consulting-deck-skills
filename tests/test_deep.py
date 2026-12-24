"""Deep mode: the issue tree as each slide draws it, and the spec new_spec.py starts a deep deck from.

test_rule_fixtures.as_mode turns base-case into a deep deck; its issue tree is registers.branches of base-case: three
branches with two claims each, and one that was cut.
"""
import dataclasses
import json
import re
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from build_helpers import REPO, _build, _slide_texts, _summary
from test_components import _bounds, _draw, _overlap, _text
from test_helpers import _last_json, _refused, _run
from test_modes import _document, _found, _written
from test_rule_fixtures import BASE, TREE_SLIDE, as_mode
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
    # seven rows joined to four branches, a line between two rows of a branch, and the question's own: one to the spine,
    # the spine, and one to each branch
    assert len([shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.LINE]) == 7 + 3 + 2 + 4


def test_a_verdict_has_its_colour(tmp_path):
    from ucd.draw.theme import load_theme
    slide, theme = _draw(tmp_path, "issue_tree", "filled")[3], load_theme("jc")
    drawn = {shape.text_frame.text: str(shape.fill.fore_color.rgb) for shape in slide.shapes
             if shape.has_text_frame and shape.text_frame.text in ("Holds", "Partly holds", "Fails")}
    assert drawn == {word: str(theme.rgb(role)) for word, role in (
        ("Holds", "wash_good"), ("Partly holds", "wash_caution"), ("Fails", "wash_bad"))}


def test_a_branch_is_as_tall_as_its_own_text(tmp_path):
    branches = _branches([2, 2, 2, 0])
    claim = "Harbour Line could raise its fares enough to pay for new ferries without losing the riders it has today"
    spec = _spec_with([*branches[:3], dict(branches[3], claim=claim)])
    deck, slide = _draw(tmp_path, "issue_tree", "filled", spec=spec)[2:4]
    top, bottom = _place(slide, claim)[1::2]
    assert deck.report.warnings == () and bottom - top > 0.6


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
        spec = _spec_with(_branches(shape))
        deck, slide = _draw(tmp_path, "issue_tree", "filled", freeze(_tree(show)), spec=spec)[2:4]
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
    # the text that makes the tree too tall is named, whichever column it stands in
    branches = _branches([2, 2, 2])
    branches[1]["leaves"][0]["finding"] = "Lenders asked for a guarantee from the city " * 24
    [told] = _draw(tmp_path, "issue_tree", "filled", spec=_spec_with(branches))[2].report.warnings
    assert "Lenders asked" in told.text
    # a finding with more letters than the claims, but on one line, is not what makes the tree too tall
    branches = _branches([3, 3, 2, 2], claim="Most members live closer to the new site")
    for branch in branches:
        for leaf in branch["leaves"]:
            leaf["finding"] = "All three offered terms that we could take up"
    [told] = _draw(tmp_path, "issue_tree", "filled", spec=_spec_with(branches))[2].report.warnings
    assert told.text == "Most members live closer to the new site"


def test_the_most_rows_the_rule_allows_is_what_the_slide_holds(tmp_path):
    from ucd.checks.rules_deep import TREE_ROWS

    def fits(shape) -> bool:
        leaf = {"id": "x", "claim": "C", "test": "T", "verdict": "holds", "finding": "D"}
        short = [{"id": "b", "claim": "A", **({"leaves": [leaf] * n} if n else {"cut": "B"})} for n in shape]
        return _draw(tmp_path, "issue_tree", "filled", spec=_spec_with(short))[2].report.warnings == ()
    assert TREE_ROWS == 13 and all(map(fits, ([4, 4, 4, 0], [3, 3, 3, 2, 2], [4, 3, 2, 2, 2], [4, 4, 3, 0, 0],
                                              [3, 3, 2, 2, 2, 0], [2] * 5 + [0] * 3, [2] * 3 + [0] * 7)))
    assert not any(map(fits, ([4, 4, 4, 2], [3, 3, 3, 3, 2])))


def test_texts_as_long_as_the_guide_allows_fit(tmp_path):
    from ucd.draw.geometry import BODY
    from ucd.spec.freeze import freeze
    guide = " ".join((REPO / "skills/ultimate-consulting-deck/references/modes/deep.md").read_text("utf-8").split())
    one, two = map(int, re.search(r"to about (\d+) characters.*? up to about (\d+)", guide).groups())
    said = ("Most of the members of the first site live closer to the second one and would move there within the year "
            "if the price stayed the same")

    def cut(length: int) -> str:
        return said[:length + 1].rsplit(" ", 1)[0]
    for shape, length in (([3, 3, 3, 2, 2], one), ([4, 4, 4, 0], one), ([3, 3, 2], two), ([2, 2, 2, 2], two)):
        branches = _branches(shape, claim=cut(length))
        for branch in branches:
            branch["claim"] = "Enough people nearby would use it"
            for leaf in branch.get("leaves", ()):
                leaf.update(test=cut(length), finding=cut(length))
        for show in ("tests", "verdicts"):
            deck, slide = _draw(tmp_path, "issue_tree", "filled", freeze(_tree(show)), spec=_spec_with(branches))[2:4]
            assert deck.report.warnings == (), (shape, show, deck.report.warnings)
            assert max(_bounds(shape)[3] for shape in slide.shapes) <= BODY.y + BODY.h + 0.01


def test_a_tree_that_does_not_fit_is_not_told_to_split(tmp_path):
    document = as_mode(_document(), "deep")
    document["registers"]["branches"][1]["leaves"][0]["finding"] = "Cover for the oldest ferries is running out " * 16
    run = _build(_written(tmp_path / "long", document), "--out", tmp_path / "out" / "long.pptx")
    advice = run.stderr.split("FAIL FIT ")[1].split("fix: ")[1].split("\n")[0]
    assert run.returncode == 1 and "merge claims" in advice and "split the slide" not in advice, run.stderr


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


@pytest.mark.parametrize("field", ["0/claim", "3/cut", "0/leaves/0/claim", "0/leaves/0/test", "0/leaves/0/finding"])
def test_a_typed_number_in_the_tree_is_found(tmp_path, field):
    document = as_mode(_document(), "deep")
    *path, name = field.split("/")
    entry = document["registers"]["branches"]
    for part in path:
        entry = entry[int(part)] if part.isdigit() else entry[part]
    entry[name] = "It saves $4.7M a year"
    assert [(rule, pointer) for rule, pointer, _ in _found(tmp_path / "typed", document)] == [
        ("D5", "/registers/branches/" + field)]


def test_the_count_word_of_a_tree_counts_what_its_title_can(tmp_path):
    """The branches that were kept, the claims, or the claims with one verdict: 3, 6, and 4 that hold."""
    document = as_mode(_document(), "deep")
    slide = document["slides"][TREE_SLIDE]
    for count in range(2, 8):
        slide["count_word"] = count
        told = [(rule, message) for rule, _, message in _found(tmp_path / str(count), document)]
        assert told == ([] if count in (3, 4, 6) else [
            ("A-04", "count_word is %d but the issue tree has 3 branches and 6 claims" % count)])
    # a tree of tests shows no verdict to count
    slide.update(body=_tree("tests"), count_word=4)
    assert "A-04" in {rule for rule, _, _ in _found(tmp_path / "frame", document)}


def _kept(document: dict) -> list:
    return document["registers"]["branches"][:3]


def _as_backup(slides: list) -> None:
    for slide in slides:
        slide["role"] = "backup"
        del slide["section"]


def _grown(document: dict, shape: list, cut: int = 0) -> None:
    """The tree of document with as many claims in each branch as shape says, and that many cut branches; no slide tests
    the added claims."""
    kept, dropped = _kept(document), document["registers"]["branches"][3]
    branches = [*kept, *(dict(kept[0], id="more-%d" % n) for n in range(3))]
    document["registers"]["branches"] = [
        dict(branch, leaves=(branch["leaves"] + [dict(branch["leaves"][0], id="%s-%d" % (branch["id"], n))
                                                 for n in range(count)])[:count])
        for branch, count in zip(branches, shape)] + [dict(dropped, id="cut-%d" % n) for n in range(cut)]


BROKEN = {  # what is wrong with a deep deck: how to break it so, the rule that says it and a part of its message
    "a verdict before the evidence": (lambda d: d["slides"][3].update(status="ghost"), "U-D2",
                                      "insured has a verdict, but"),
    "a blank finding": (lambda d: _kept(d)[0]["leaves"][0].update(finding=" "), "U-D2", "cheaper has a verdict and no"),
    "no slide shows the verdicts": (lambda d: d["slides"][TREE_SLIDE]["body"].update(show="tests"), "U-D2",
                                    "no content slide shows the verdicts"),
    "the verdicts in the backup": (lambda d: _as_backup([d["slides"][TREE_SLIDE]]), "U-D2",
                                   "no content slide shows the verdicts"),
    "a branch with no section": (lambda d: _kept(d)[2].update(id="money"), "U-D1", "branch money has no section"),
    "a branch with no slide": (lambda d: _as_backup(d["slides"][6:9]), "U-D1", "section s3 has no content slide"),
    "a cut branch with a section": (lambda d: (_kept(d)[2].pop("leaves"), _kept(d)[2].update(cut="No")), "U-D1",
                                    "branch s3 is cut, but it still has a section"),
    "a slide of no section": (lambda d: d["slides"][8].update(section="s9"), "U-D1", "names section 's9'"),
    "a blank branch": (lambda d: _kept(d)[1].update(claim="  "), "U-D1", "branch s2 has no claim"),
    "a blank claim": (lambda d: _kept(d)[1]["leaves"][0].update(claim=" "), "U-D1", "claim insured has no claim"),
    "a blank test": (lambda d: _kept(d)[1]["leaves"][0].update(test=" "), "U-D1", "claim insured has no test"),
    "a blank cut branch": (lambda d: d["registers"]["branches"][3].update(claim=" "), "U-D1", "fares has no claim"),
    "five claims": (lambda d: _grown(d, [5, 2, 2]), "U-D1", "branch s1 has 5 claims"),
    "six branches": (lambda d: _grown(d, [2] * 6), "U-D1", "keeps 6 branches"),
    "too many rows": (lambda d: _grown(d, [4, 4, 4, 2]), "U-D1", "the issue tree has 14 rows; its slide holds 13"),
    "too many rows with the cut ones": (lambda d: _grown(d, [4, 4, 4], cut=2), "U-D1", "the issue tree has 14 rows"),
}


@pytest.mark.parametrize("name", BROKEN)
def test_a_broken_deep_deck_is_told_what_is_wrong(tmp_path, name):
    document = json.loads(json.dumps(as_mode(_document(), "deep")))
    broken, rule_id, message = BROKEN[name]
    broken(document)
    found = _found(tmp_path / "broken", document)
    assert [rule for rule, _, told in found if message in told] == [rule_id], found


def test_the_fix_for_too_few_branches_is_not_to_cut_one(tmp_path):
    from ucd.checks import core
    from ucd.checks.core import CheckContext
    from ucd.spec.load import load_spec
    for shape, wanted in (([2, 2], "Add the branch"), ([2] * 6, "Merge")):
        document = json.loads(json.dumps(as_mode(_document(), "deep")))
        _grown(document, shape)
        spec = load_spec(_written(tmp_path / str(len(shape)), document))
        findings = core.run_checks(spec, CheckContext(extracted=None, only_slide=None)).findings
        [fix] = [finding.fix for finding in findings if "the issue tree keeps" in finding.message]
        assert fix.startswith(wanted), fix


def _fixes(folder: Path, document: dict) -> dict:
    """The fix of each finding of a deck, by its message."""
    from ucd.checks import core
    from ucd.checks.core import CheckContext
    from ucd.spec.load import load_spec
    found = core.run_checks(load_spec(_written(folder, document)), CheckContext(extracted=None, only_slide=None))
    return {finding.message: finding.fix for finding in found.findings}


def test_the_advice_can_be_followed(tmp_path):
    document = json.loads(json.dumps(as_mode(_document(), "deep")))
    _as_backup(document["slides"][6:9])
    [fix] = [fix for told, fix in _fixes(tmp_path / "empty", document).items() if "has no content slide" in told]
    assert fix.startswith("Add a slide that tests a claim of the branch to the section"), fix
    document = json.loads(json.dumps(as_mode(_document(), "deep")))
    for branch in _kept(document):
        for leaf in branch["leaves"]:
            leaf["finding"] = "Cover for the oldest ferries is running out " * 6
    [fix] = [fix for told, fix in _fixes(tmp_path / "crowded", document).items() if "reads as crowded" in told]
    assert "merge claims" in fix and "split" not in fix, fix


@pytest.mark.parametrize("pointer, value, told", [
    ("/slides/1/tests", '["cheaper"]', "no slide tests claim leave-early"),
    ("/slides/%d/body/show" % TREE_SLIDE, '"tests"', "no content slide shows the verdicts"),
    ("/slides/%d/body" % TREE_SLIDE, '{"kind": "band", "text": "Lease two ferries"}', "no content slide shows")])
def test_an_edit_the_whole_deck_depends_on_checks_all_of_it(tmp_path, pointer, value, told):
    deck = _written(tmp_path / "deep", as_mode(_document(), "deep")) / "deck.json"
    run = _run("spec_edit.py", deck, pointer, value)
    assert run.returncode == 1 and told in run.stderr, run.stderr


def test_the_guides_say_which_edits_check_the_whole_deck():
    import spec_edit
    guide = (REPO / "skills/ultimate-consulting-deck/references/workflow.md").read_text("utf-8")
    listed = re.search(r"or the whole deck's after a change of (.*?):\n", guide, re.S).group(1)
    assert re.findall(r"`(\w+)`", listed) == [*spec_edit.DECK_FIELDS, "issue_tree"], listed
    assert all(field in spec_edit.__doc__ for field in spec_edit.DECK_FIELDS)


def test_only_a_deep_deck_draws_an_issue_tree(tmp_path):
    document = as_mode(_document(), "strategy")
    slide = document["slides"][TREE_SLIDE]
    document["slides"][TREE_SLIDE] = {**{k: v for k, v in slide.items() if k != "layout"}, "body": _tree()}
    assert ("U-D2", "/slides/%d/body" % TREE_SLIDE) in {
        (rule, pointer) for rule, pointer, _ in _found(tmp_path / "strategy", document)}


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
    for count, fix in ((0, "add the branch"), (2, "add the branch"), (6, "merge branches")):
        _refused(_run("new_spec.py", "--mode", "deep", "--slug", "x", "--branches", count, "--dir", tmp_path),
                 "--branches must be 3 to 5, not %d; %s" % (count, fix))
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
    assert "The tree's slide holds %d rows" % rules_deep.TREE_ROWS in guide
    defaults = " ".join((path.parents[1] / "defaults.md").read_text(encoding="utf-8").split())
    whole = [SCAFFOLD[n] + n + 3 + 4 for n in (3, 5)]  # a divider for each section, and four slides around them
    assert "%d to %d content slides of the scaffold, %d to %d slides in all" % (
        SCAFFOLD[3], SCAFFOLD[5], *whole) in defaults
    assert set(VERDICTS) == set(re.findall(r"\| `(\w+)` \| ", guide.split("| Verdict | When |")[1]))
