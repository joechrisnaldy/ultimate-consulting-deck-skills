"""What the modes other than case share with it and where they differ: the checks that run in each, the slides a deck
is made of, and the specs new_spec.py starts them from.

test_rule_fixtures.as_mode turns base-case into a deck of another mode, so the fixtures of a rule that runs in several
modes prove it in each of them.
"""
import json
import re
import shutil

import jsonpatch
import pytest

from build_helpers import REPO, TITLE_BOX, _at, _build, _slide_texts, _summary
from test_rule_fixtures import BASE, FIXTURES, _check, _load_patch, _load_patches, as_mode
from test_helpers import _last_json, _refused, _run
from test_workbook import _book, _records

STORYLINES = ("100-day-plan", "business-case", "competitive-analysis", "decision", "due-diligence", "go-to-market",
              "market-entry", "product-strategy", "proposal", "strategy")
WITH_OPTIONS = {"decision", "due-diligence", "market-entry"}  # the storylines that start with options to choose from
TEMPLATES = REPO / "skills" / "ultimate-consulting-deck" / "templates"
# the rules that guard a deck of any mode, and those that guard any deck but a quick one, each proved by its own fixture
EVERY_MODE = ("U-Q1", "U-Q2", "U-R1", "U-R3", "U-W1")
NOT_QUICK = ("U-C2", "U-R2", "U-T3")
OTHER_MODES = ("strategy", "quick", "deep", "restyle")
WEB_SOURCE = {"op": "add", "path": "/sources/-", "value": {
    "id": "src-web", "kind": "web", "name": "Harbour authority emission notice", "tier": "T1",
    "url": "https://example.org/harbour-emission-notice"}}


def _document() -> dict:
    from ucd.spec.load import read_document
    return read_document(BASE)


def _patched(*ops: dict) -> dict:
    return jsonpatch.apply_patch(_document(), list(ops))


def _found(folder, document: dict) -> list:
    """(rule, pointer, message) of every finding on the document, which must be sound enough for the rules to run."""
    result = _check(folder, document, [])
    assert result.rules_run > 0, result.findings
    return [(f.rule, f.pointer, f.message) for f in result.findings]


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
    document = as_mode(_document(), "quick")
    return {**document, "slides": document["slides"][:slides]}


def _no_dividers(document: dict) -> dict:
    return {**document, "meta": {**document["meta"], "dividers": False}}


def test_sound_strategy_deck_has_no_findings(tmp_path):
    assert _found(tmp_path / "strategy", as_mode(_document(), "strategy")) == []


@pytest.mark.parametrize("mode", OTHER_MODES)
@pytest.mark.parametrize("rule_id", EVERY_MODE + NOT_QUICK)
def test_rules_that_guard_every_mode(tmp_path, rule_id, mode):
    broken = jsonpatch.apply_patch(_document(), _load_patch(FIXTURES / "rules" / rule_id / "patch.json"))
    # U-Q2's fixture takes away checkpoint 2, which a quick deck does not have
    silent = mode == "quick" and rule_id in (*NOT_QUICK, "U-Q2")
    assert _rules(tmp_path / mode, as_mode(broken, mode)) == (set() if silent else {rule_id})


def _fixtures_for_every_mode() -> list:
    """The rules that say they run in every mode, whose own fixture must raise them in a strategy deck too."""
    from ucd.checks.core import REGISTRY
    from ucd.checks.rules_storyline import ALL_MODES
    return sorted(rule_id for rule_id, info in REGISTRY.items() if info.modes == ALL_MODES)


def test_number_and_link_rules_run_in_a_strategy_deck(tmp_path):
    rules = _fixtures_for_every_mode()
    assert {"A-07", "B-08", "D5", "U-L1", "U-N2", "U-W1", "V-01"} <= set(rules)
    for rule_id in rules:
        folder = FIXTURES / "rules" / rule_id
        extras = [path for path in folder.iterdir() if path.suffix != ".json"]
        broken = as_mode(jsonpatch.apply_patch(_document(), _load_patch(folder / "patch.json")), "strategy")
        assert {f.rule for f in _check(tmp_path / rule_id, broken, extras).findings} == {rule_id}, rule_id


@pytest.mark.parametrize("mode", ["strategy", "quick"])
def test_failed_verdicts_are_reported_in_every_mode(tmp_path, mode):
    failed = {"verdict": "fail", "note": "The chart carries two messages"}
    document = as_mode(_patched({"op": "replace", "path": "/qa/judged/G-05", "value": failed}), mode)
    told = _summary(_build(_written(tmp_path / mode, document), "--out", tmp_path / "out" / "deck.pptx"))
    assert told["judged_fails"] == [{"rule": "G-05", "note": failed["note"]}]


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
    # the options matrix marks the winner too, and there is one winner, not two
    for rule_id in ("U-C3", "U-C4"):
        for k, ops in enumerate(_load_patches(FIXTURES / "rules" / rule_id / "also.json")):
            broken = as_mode(jsonpatch.apply_patch(_document(), ops), "strategy")
            assert _rules(tmp_path / ("%s-%d" % (rule_id, k)), broken) == {rule_id}, (rule_id, ops)


def _matrices(document: dict) -> list:
    """The index of each content slide that holds an options matrix."""
    return [k for k, slide in enumerate(document["slides"])
            if slide["role"] == "content" and '"options_matrix"' in json.dumps(slide["body"])]


def test_an_options_matrix_is_a_choice_with_or_without_a_register(tmp_path):
    empty = as_mode(_patched({"op": "replace", "path": "/registers/options", "value": []}), "strategy")
    assert _matrices(empty)
    assert {"U-C3", "U-C4"} <= _rules(tmp_path / "matrix", empty)
    # with no matrix the deck compares nothing, so it needs no options
    rows = {"kind": "icon_rows", "items": [{"icon": "coins", "label": "Lease", "text": "Keeps cash free"}]}
    slides = [{**slide, "layout": "full", "highlight": "", "body": rows} if k in _matrices(empty) else slide
              for k, slide in enumerate(empty["slides"])]
    assert not {"U-C3", "U-C4", "SCHEMA"} & _rules(tmp_path / "none", {**empty, "slides": slides})


def test_the_fix_of_too_few_options_keeps_a_case_deck_inside_its_case(tmp_path):
    two = _patched({"op": "remove", "path": "/registers/options/1"})
    [case] = _check(tmp_path / "case", two, []).findings
    [strategy] = _check(tmp_path / "strategy", as_mode(two, "strategy"), []).findings
    assert "the case allows" in case.fix and "case" not in strategy.fix


def test_a_quote_from_the_users_file_is_looked_up_or_warned_about(tmp_path):
    own = _patched({"op": "replace", "path": "/sources/0/kind", "value": "user_provided"},
                   {"op": "remove", "path": "/sources/0/input_id"})
    for mode in ("strategy", "quick"):
        [(rule_id, pointer, message)] = _found(tmp_path / mode, as_mode(own, mode))
        assert (rule_id, pointer) == ("U-N2", "/sources/0/input_id") and "looked up" in message, mode
    assert _found(tmp_path / "case", own) == []  # a case deck is checked as version 0.1.0 checked it


def test_research_approval_counts_in_every_mode(tmp_path):
    approval = [{"source_id": "src-web", "note": "Yes on the first round"}]
    approved = _patched(WEB_SOURCE, {"op": "add", "path": "/meta/research_approvals", "value": approval})
    older = _patched(WEB_SOURCE, {"op": "add", "path": "/meta/outside_case_approvals", "value": approval})
    assert _found(tmp_path / "case", approved) == [] == _found(tmp_path / "older", older)
    assert _found(tmp_path / "strategy", as_mode(approved, "strategy")) == []
    assert _found(tmp_path / "older-strategy", as_mode(older, "strategy")) == []
    # a yes to one source is no yes to another
    other = {**WEB_SOURCE, "value": {**WEB_SOURCE["value"], "id": "src-other"}}
    two = jsonpatch.apply_patch(approved, [other])
    [(rule_id, _, message)] = _found(tmp_path / "two", as_mode(two, "strategy"))
    assert rule_id == "U-W1" and "src-other" in message
    # each mode is told the field that fits it
    [(_, _, case)] = _found(tmp_path / "case-no", _patched(WEB_SOURCE))
    [(_, _, strategy)] = _found(tmp_path / "strategy-no", as_mode(_patched(WEB_SOURCE), "strategy"))
    assert "outside_case_approvals" in case and "research_approvals" not in case
    assert "research_approvals" in strategy and "case" not in strategy
    [(_, _, quick)] = _found(tmp_path / "quick-no", as_mode(_patched(WEB_SOURCE), "quick"))
    assert quick == strategy


def test_quick_needs_two_checkpoints(tmp_path):
    from ucd.checks import judged
    assert _found(tmp_path / "quick", as_mode(_document(), "quick")) == []
    assert judged.checkpoints_for("quick") == ("cp1", "cp3")
    assert {judged.checkpoints_for(mode) for mode in ("case", "strategy", "deep", "restyle")} == {judged.CHECKPOINTS}
    no_storyline_stop = as_mode(_patched({"op": "remove", "path": "/qa/checkpoints/cp2"}), "quick")
    assert _found(tmp_path / "two", no_storyline_stop) == []
    not_delivered = as_mode(_patched({"op": "remove", "path": "/qa/checkpoints/cp3"}), "quick")
    assert _rules(tmp_path / "one", not_delivered) == {"U-Q2"}


def test_dividers_takes_true_or_false_and_no_text(tmp_path):
    said = {**_document(), "meta": {**_document()["meta"], "dividers": "false"}}
    assert [(f.rule, f.pointer) for f in _check(tmp_path / "text", said, []).findings] == [("SCHEMA", "/meta/dividers")]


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


def test_the_storylines_are_the_same_in_the_schema_and_the_templates():
    schema = json.loads((REPO / "skills/ultimate-consulting-deck/scripts/ucd/spec/schema/core.schema.json").read_text(
        encoding="utf-8"))
    assert tuple(schema["properties"]["storyline"]["properties"]["type"]["enum"]) == STORYLINES
    assert tuple(sorted(path.stem for path in (TEMPLATES / "strategy").glob("*.json"))) == STORYLINES


def _texts(node) -> list:
    """Every text in a JSON document, keys left out."""
    if isinstance(node, dict):
        return [text for value in node.values() for text in _texts(value)]
    if isinstance(node, list):
        return [text for value in node for text in _texts(value)]
    return [node] if isinstance(node, str) else []


def test_every_placeholder_of_a_template_is_one_the_check_finds():
    from ucd.checks.rules_storyline import PLACEHOLDER
    files = sorted(TEMPLATES.rglob("*.json"))
    assert len(files) > len(STORYLINES)
    for path in files:
        for text in _texts(json.loads(path.read_text(encoding="utf-8"))):
            assert text.count("[") == text.count(PLACEHOLDER), (path.name, text)


@pytest.mark.parametrize("name", STORYLINES)
def test_a_storyline_scaffold_leaves_no_text_that_could_pass_for_finished(tmp_path, name):
    from ucd.checks.rules_storyline import PLACEHOLDER
    from ucd.spec.load import read_document
    assert _run("new_spec.py", "--mode", "strategy", "--storyline", name, "--slug", "deck", "--dir",
                tmp_path).returncode == 0
    document = read_document(tmp_path / "deck")
    story = json.loads((TEMPLATES / "strategy" / (name + ".json")).read_text(encoding="utf-8"))
    rows = document["storyline"]["exec_rows"]
    assert [(row["label"], row["text"], row.get("section")) for row in rows] == [
        *((s["label"], s["text"], s["id"]) for s in story["sections"]), ("Bottom line", story["bottom_line"], None)]
    assert len({row["label"] for row in rows}) == len(rows)
    prose = [document["storyline"]["answer"], *(row["text"] for row in rows),
             *(option["name"] for option in document["registers"]["options"]),
             *(slide[key] for slide in document["slides"] for key in ("title", "source"))]
    assert [text for text in prose if PLACEHOLDER not in text] == []


@pytest.mark.parametrize("name", STORYLINES)
def test_every_storyline_scaffolds_and_builds(tmp_path, name):
    from ucd.spec.load import read_document
    run = _run("new_spec.py", "--mode", "strategy", "--storyline", name, "--slug", "deck", "--dir", tmp_path)
    assert run.returncode == 0, run.stderr
    summary = _last_json(run.stdout)
    root = tmp_path / "deck"
    document = read_document(root)
    assert summary == {"ok": True, "spec": str(root), "storyline": name, "sections": len(document["sections"]),
                       "slides": len(document["slides"])}
    assert document["storyline"]["type"] == name and document["meta"]["dividers"] is False
    assert 3 <= summary["sections"] <= 7 and 8 <= summary["slides"] <= 13
    assert {slide["status"] for slide in document["slides"]} == {"ghost"}
    assert bool(document["registers"]["options"]) == (name in WITH_OPTIONS)
    assert document["data_points"] == [] == document["sources"]  # a brief may give no numbers at all
    assert _last_json(_run("check.py", root).stdout)["warns"] == 0
    out = tmp_path / "out" / "deck.pptx"
    built = _build(root, "--out", out)
    assert built.returncode == 0, built.stderr
    told = _summary(built)
    assert told["ok"] is True and told["draft"] is False and told["fails"] == 0 == told["fit_warnings"], built.stderr
    assert told["ghosts"] == [slide["id"] for slide in document["slides"]]
    # the cover, the executive summary, the agenda, the slides and the end slide
    assert told["slides"] == len(document["slides"]) + 4 and out.with_name("deck-sources.xlsx").is_file()


def test_storyline_is_required_and_named(tmp_path):
    base = ("--mode", "strategy", "--slug", "deck", "--dir", tmp_path)
    _refused(_run("new_spec.py", *base), "--storyline", *STORYLINES)
    _refused(_run("new_spec.py", *base, "--storyline", "pitch"), "'pitch'", *STORYLINES)
    # an option of another mode is refused, not dropped without a word
    _refused(_run("new_spec.py", *base, "--storyline", "decision", "--questions", 3), "--questions", "--mode case")
    _refused(_run("new_spec.py", "--mode", "case", "--slug", "deck", "--questions", 1, "--storyline", "decision",
                  "--dir", tmp_path), "--storyline", "--mode strategy")
    assert list(tmp_path.iterdir()) == []


def _sections(count: int) -> dict:
    """base-case as a strategy deck of that many sections, each with one exec row and one of its slides."""
    document = as_mode(_document(), "strategy")
    ids = ["part-%d" % k for k in range(1, count + 1)]
    rows = [{"label": "Point", "text": "Each part has its own message.", "section": name} for name in ids]
    slides = [{**document["slides"][k % 9], "id": "slide-%d" % k, "section": name} for k, name in enumerate(ids)]
    return {**document, "sections": [{"id": name, "title": "A part of the story"} for name in ids], "slides": slides,
            "storyline": {**document["storyline"], "exec_rows": [*rows, document["storyline"]["exec_rows"][-1]]}}


def test_a_strategy_deck_has_three_to_seven_sections(tmp_path):
    for count, wrong in ((2, True), (3, False), (7, False), (8, True)):
        found = [entry for entry in _found(tmp_path / str(count), _sections(count)) if entry[0] == "U-S1"]
        assert [(pointer, "%d sections" % count in message) for _, pointer, message in found] == (
            [("/sections", True)] if wrong else []), (count, found)


def test_a_slide_of_a_section_that_is_gone_is_named(tmp_path):
    document = as_mode(_document(), "strategy")
    slides = [{**slide, "section": "gone"} if k == 1 else slide for k, slide in enumerate(document["slides"])]
    [found] = _check(tmp_path / "gone", {**document, "slides": slides}, []).findings
    assert (found.rule, found.pointer, found.slide) == ("U-S1", "/slides/1/section", slides[1]["id"])
    assert "'gone', which does not exist" in found.message
    ghost = {"id": "loose", "role": "content", "status": "ghost", "source": "Source: the team",
             "title": "A slide that nobody has given a section to is still a loose end"}
    with_ghost = {**document, "slides": [*document["slides"], ghost]}
    loose = [f for f in _check(tmp_path / "loose", with_ghost, []).findings if f.rule == "U-S1"]
    assert [(f.slide, f.pointer) for f in loose] == [("loose", "/slides/%d" % len(slides))]


def test_a_decision_deck_lists_its_options(tmp_path):
    document = as_mode(_patched({"op": "replace", "path": "/registers/options", "value": []}), "strategy")
    decision = {**document, "storyline": {**document["storyline"], "type": "decision"}}
    assert "/registers/options" in [pointer for rule_id, pointer, _ in _found(tmp_path / "decision", decision)
                                    if rule_id == "U-S1"]
    assert "U-S1" not in _rules(tmp_path / "strategy", document)


@pytest.mark.parametrize("slides", [1, 5])
def test_quick_scaffold_builds(tmp_path, slides):
    from ucd.spec.load import read_document
    # one slide is what the scaffold writes when it is not told how many
    asked = () if slides == 1 else ("--slides", slides)
    run = _run("new_spec.py", "--mode", "quick", "--slug", "deck", "--dir", tmp_path, *asked)
    assert run.returncode == 0, run.stderr
    root = tmp_path / "deck"
    assert _last_json(run.stdout) == {"ok": True, "spec": str(root), "slides": slides}
    document = read_document(root)
    assert document["meta"]["mode"] == "quick" and "sections" not in document
    assert document["storyline"] == {} and len({s["id"] for s in document["slides"]}) == slides
    assert _last_json(_run("check.py", root).stdout)["warns"] == 0
    built = _build(root, "--out", tmp_path / "out" / "deck.pptx")
    assert built.returncode == 0, built.stderr
    told = _summary(built)
    assert (told["ok"], told["draft"], told["fails"], told["slides"], len(told["ghosts"])) == (
        True, False, 0, slides, slides)


def test_quick_scaffold_takes_one_to_five_slides(tmp_path):
    base = ("--mode", "quick", "--slug", "deck", "--dir", tmp_path)
    for slides in (0, 6, -1):
        _refused(_run("new_spec.py", *base, "--slides", slides), "--slides must be 1 to 5", "--mode strategy")
    _refused(_run("new_spec.py", *base, "--storyline", "decision"), "--storyline", "--mode strategy")
    _refused(_run("new_spec.py", "--mode", "strategy", "--storyline", "decision", "--slides", 2, "--slug", "deck",
                  "--dir", tmp_path), "--slides", "--mode quick")
    assert list(tmp_path.iterdir()) == []


def test_a_quick_spec_copied_from_a_case_is_told_what_is_not_drawn(tmp_path):
    whole = _document()
    left = {**as_mode(whole, "quick"), "sections": [{"id": "s1", "title": "The choice"}],
            "storyline": {"exec_rows": whole["storyline"]["exec_rows"]}}
    found = [(pointer, message) for rule_id, pointer, message in _found(tmp_path / "left", left) if rule_id == "U-S2"]
    assert [pointer for pointer, _ in found] == ["/sections", "/storyline/exec_rows"]
    assert all("does not draw" in message for _, message in found)


REFERENCES = TEMPLATES.parent / "references"


def _rows(text: str) -> list:
    """The cells of each table row of a guide."""
    return [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in text.splitlines() if line.startswith("|")]


def test_guides_name_every_mode_that_works(monkeypatch):
    monkeypatch.syspath_prepend(str(TEMPLATES.parent / "scripts"))
    import new_spec
    skill = (TEMPLATES.parent / "SKILL.md").read_text(encoding="utf-8")
    status = {row[0].strip("*"): row[2] for row in _rows(skill) if row[0].startswith("**")}
    assert set(status) == set(new_spec.MODES)
    ready = {mode for mode, said in status.items() if said.startswith("Ready")}
    assert ready == set(new_spec.OWN_OPTIONS) == {path.stem for path in (REFERENCES / "modes").glob("*.md")}
    for mode in ready:
        assert "`references/modes/%s.md`" % mode in status[mode] and "new_spec.py --mode %s " % mode in skill, mode
    assert all("later version" in status[mode] for mode in set(status) - ready)


def _table(text: str, first: str) -> list:
    """The rows of the one table whose heading row starts with those cells, without its heading."""
    [start] = [k for k, line in enumerate(text.splitlines()) if line.startswith("| %s |" % first)]
    lines = text.splitlines()[start:]
    end = next((k for k, line in enumerate(lines) if not line.startswith("|")), len(lines))
    return _rows("\n".join(lines[:end]))[2:]


def _commands(text: str) -> list:
    """The options of each new_spec.py command in a guide, with a real value for each name in angle brackets."""
    found = re.findall(r"new_spec\.py (--mode [^`\n]+)", text)
    for name, value in (("<slug>", "deck"), ("<type>", "decision"), ("<N>", "2"), ("<folder>", "work"),
                        ("<old>", "old")):
        found = [command.replace(name, value) for command in found]
    return [re.sub(r"(\S+?)\|\S+", r"\1", command.replace("[", "").replace("]", "")).split() for command in found]


def test_every_scaffold_command_in_the_guides_is_one_the_script_takes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "old.pptx").touch()  # the old deck a restyle command names
    monkeypatch.syspath_prepend(str(TEMPLATES.parent / "scripts"))
    import new_spec
    guides = [TEMPLATES.parent / "SKILL.md", *sorted(REFERENCES.rglob("*.md"))]
    commands = [command for path in guides for command in _commands(path.read_text(encoding="utf-8"))]
    assert {command[1] for command in commands} == set(new_spec.OWN_OPTIONS)
    for command in commands:
        assert new_spec._problem(new_spec._parser().parse_args(command)) is None, command


def test_the_guides_describe_the_deck_each_mode_draws():
    guides = {path.stem: " ".join(path.read_text(encoding="utf-8").split()) for path in REFERENCES.rglob("*.md")}
    order = next(part for part in guides["visual-qa"].split(" - ") if part.startswith("The order is"))
    assert "`meta.dividers` is `false`" in order and "A quick deck" in order
    assert "G-04" in guides["quick"]
    assert "`old-deck.json`" in guides["restyle"] and "U-S4" in guides["restyle"]
    for name in ("strategy", "quick"):  # a source without it is never looked up
        assert "`input_id`" in guides[name], name
    from ucd.checks import rules_modes
    said = "%d to %d sections, each with %d to %d content slides" % (
        *rules_modes.STRATEGY_SECTIONS, *rules_modes.STRATEGY_SLIDES)
    assert said in guides["strategy"]


def test_the_component_named_for_each_job_exists():
    bodies = {path.stem.split(".")[0] for path in (TEMPLATES.parent / "scripts/ucd/spec/schema/body").glob("*.json")}
    guide = (REFERENCES / "modes" / "strategy.md").read_text(encoding="utf-8")
    named = {name for row in _table(guide, "The section is about") for name in re.findall(r"`(\w+)`", row[-1])}
    assert named and named <= bodies, named - bodies
    guide = (REFERENCES / "modes" / "restyle.md").read_text(encoding="utf-8")
    named = {name for row in _table(guide, "On the old slide") for name in re.findall(r"`(\w+)`", row[-1])}
    assert named and named <= bodies, named - bodies


def test_the_strategy_guide_lists_each_storyline_with_its_sections():
    guide = (REFERENCES / "modes" / "strategy.md").read_text(encoding="utf-8")
    listed = {row[0].strip("`"): row[-1] for row in _table(guide, "Type")}
    assert set(listed) == set(STORYLINES)
    for name, said in listed.items():
        story = json.loads((TEMPLATES / "strategy" / (name + ".json")).read_text(encoding="utf-8"))
        assert said == "; ".join(section["title"] for section in story["sections"]), name


def test_the_checks_guide_gives_the_modes_of_each_rule():
    from ucd.checks.core import REGISTRY
    from ucd.checks.rules_storyline import ALL_MODES
    rows = _table((REFERENCES / "checks.md").read_text(encoding="utf-8"), "Rule | Level")
    said = {row[0]: row[2] for row in rows}
    assert set(said) == set(REGISTRY)
    assert {row[0]: row[1] for row in rows} == {rule_id: info.level for rule_id, info in REGISTRY.items()}
    modes = {rule_id: info.modes for rule_id, info in REGISTRY.items()}
    prefix = {("case",): "case: ", ("case", "strategy"): "case, strategy: ", ("strategy",): "strategy: ",
              ("quick",): "quick: ", ("restyle",): "restyle: ", ("case", "strategy", "deep", "restyle"): "not quick: "}
    assert set(modes.values()) <= {ALL_MODES, *prefix}  # a new set of modes needs a prefix of its own
    for rule_id, text in said.items():
        started = [start for start in prefix.values() if text.startswith(start)]
        assert started == ([prefix[modes[rule_id]]] if modes[rule_id] in prefix else []), (rule_id, text)
