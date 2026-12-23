"""build.py: the base case builds a final file with generated navigation and running page numbers; a failed check, or
a fit warning on a slide without allow_fit, or an audit failure a post_build hook reports, leaves a DRAFT and exits 1;
a draft that waits only for its verdicts and checkpoint answers is audited;
chrome adds the team calculation footnote, the outside the case label and the placeholder sticker where they belong; the
default output follows OUTPUT_DIR; the last stdout line is the JSON summary; and nothing is written inside the skill
folder."""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from pptx import Presentation
from pptx.util import Emu

from build_helpers import (
    BASE, BODY_BOTTOM, BUILD_PY, CALC, DATA_STICKER, DRAFT_STICKER, EM_DASH, EN_DASH, FOOTNOTE_BOX, GAP, LONG_TEXT,
    LOWER_CONFIDENCE, NEAR, NOT_DRAWN, OUTSIDE_LABEL, OWN_NOTE, PAGE_BOX, SKILL, SOURCE_BOX, TEAM_CALCULATION,
    TITLE_BOX, TRACKER_BOX, WEB, _at, _base_copy, _build, _build_module, _contents, _cut, _ending_at, _holding,
    _hook, _inside, _inside_box, _patched, _set, _shown_title, _slide_texts, _summary, _titled,
)

WORKINGS = "Team calculation: the source workbook shows each figure and its formula."


def _check_nothing_of_the_users_is_lost(folder: Path) -> None:
    """A build replaces only files that builds of the same spec wrote and nobody changed since. Any other file at one
    of its names is kept beside the new one, under a name of its own, and both stderr and the last line say so."""
    spec_dir, out = _base_copy(folder / "harbour-line"), folder / "out" / "harbour.pptx"
    out.parent.mkdir()
    # the case itself under the deck's name, notes under the name of a document, and a draft someone else made
    mine = {"harbour.pptx": b"the case", "answers.md": b"my own answers", "harbour.DRAFT.pptx": b"my own draft"}
    for name, content in mine.items():
        (out.parent / name).write_bytes(content)
    run = _build(spec_dir, "--out", out)
    assert run.returncode == 0, run.stderr
    kept = {"harbour.kept-1.pptx": b"the case", "answers.kept-1.md": b"my own answers"}
    found = _contents(out.parent)
    assert {name: found.get(name) for name in kept} == kept and found["harbour.DRAFT.pptx"] == b"my own draft"
    assert _summary(run)["kept"] == [str(out.with_name(name)) for name in sorted(kept)]
    assert run.stderr.count("was not written by a build of this spec, or was changed since") == 2
    # a second build replaces its own files and keeps nothing more
    run = _build(spec_dir, "--out", out)
    assert run.returncode == 0 and _summary(run)["kept"] == [] and "changed since" not in run.stderr, run.stderr
    assert set(_contents(out.parent)) == set(found)
    # where the disk ignores case, the spec folder in another case is the same spec
    from ucd.places import kept_name
    for name in ("harbour-line", "Harbour-Line"):
        cache = spec_dir.with_name(name) / ".ucd-cache"
        assert not cache.exists() or kept_name(out, cache) is None, name
    # a deck edited after it was built is kept too, and so is what stands at the name of the draft
    with zipfile.ZipFile(out, "a") as archive:
        archive.writestr("edited.txt", "a change made in PowerPoint")
    edited = out.read_bytes()
    run = _build(spec_dir, "--out", out)
    assert run.returncode == 0 and _summary(run)["kept"] == [str(out.with_name("harbour.kept-2.pptx"))], run.stderr
    assert out.with_name("harbour.kept-2.pptx").read_bytes() == edited != out.read_bytes()
    failing = _patched(folder / "failing", [_set("/slides/1/title", "Too short")])
    run = _build(failing, "--out", out)
    assert run.returncode == 1 and _summary(run)["kept"] == [str(out.with_name("harbour.DRAFT.kept-1.pptx"))]
    assert out.with_name("harbour.DRAFT.kept-1.pptx").read_bytes() == b"my own draft"
    # the same content is kept once, however often another deck's build meets it
    for content in (b"theirs", b"theirs"):
        out.with_name("answers.md").write_bytes(content)
        assert _build(spec_dir, "--out", out).returncode == 0
    assert sorted(path.name for path in out.parent.glob("answers.*")) == ["answers.kept-1.md", "answers.kept-2.md",
                                                                          "answers.md"]
    # a link to a kept file, in the place of the deck, never costs the file it leads to, and nor does the kept name
    # being itself a link to the file that stands there
    out.unlink()
    out.symlink_to("harbour.kept-2.pptx")
    out.with_name("answers.md").write_bytes(b"linked")
    out.with_name("answers.kept-3.md").symlink_to("answers.md")
    run = _build(spec_dir, "--out", out)
    assert run.returncode == 0 and not out.is_symlink(), run.stderr
    assert out.with_name("harbour.kept-2.pptx").read_bytes() == edited
    assert out.with_name("answers.kept-4.md").read_bytes() == b"linked"
    # a build that cannot write its deck leaves every file as it was, one that was kept before included
    out.with_name("answers.md").write_bytes(b"theirs")
    out.unlink()
    out.mkdir()
    before = sorted(path.name for path in out.parent.iterdir())
    assert _build(spec_dir, "--out", out).returncode == 2
    assert sorted(path.name for path in out.parent.iterdir()) == before
    # a copied spec folder brings the record of what the first one's builds wrote, and that makes none of it its own;
    # and what stands in the way may be no file at all, such as a pipe that would never end
    first = folder / "first" / "long.pptx"
    first.parent.mkdir()
    assert _build(spec_dir, "--out", first).returncode == 0
    told = first.with_name("answers.md").read_bytes()
    os.mkfifo(first.with_name("short.pptx"))
    shutil.copytree(spec_dir, folder / "copy")
    deck = json.loads((folder / "copy" / "deck.json").read_text(encoding="utf-8"))
    deck["meta"]["title"] = "The short version"
    (folder / "copy" / "deck.json").write_text(json.dumps(deck), encoding="utf-8")
    run = _build(folder / "copy", "--out", first.with_name("short.pptx"))
    assert run.returncode == 0, run.stderr
    assert first.with_name("answers.kept-1.md").read_bytes() == told != first.with_name("answers.md").read_bytes()
    assert sorted(Path(name).name for name in _summary(run)["kept"]) == ["answers.kept-1.md", "short.kept-1.pptx",
                                                                         "storyline.kept-1.md"]


def test_base_case_builds_final_file(tmp_path, monkeypatch, capsys):
    from ucd.compile.layouts import LAYOUTS
    from ucd.draw.geometry import BODY
    from ucd.spec.load import load_spec
    from ucd.spec.numbers import render_text
    spec_dir = _base_copy(tmp_path / "harbour-line")
    out = tmp_path / "out" / "harbour.pptx"
    run = _build(spec_dir, "--out", out)
    assert run.returncode == 0, run.stderr
    assert sorted(p.name for p in out.parent.iterdir()) == ["answers.md", "harbour-sources.xlsx", "harbour.pptx",
                                                           "storyline.md"]
    spec = load_spec(BASE)
    sections = spec.deck["sections"]
    content = [slide for slide in spec.slides if slide.get("role") == "content"]
    nav = 3 + len(sections) + 1  # cover, exec summary, agenda, one divider per section, end
    slides = list(Presentation(str(out)).slides)
    assert len(slides) == nav + len(content) == 16
    numbers = [(k, _at(slide, PAGE_BOX)) for k, slide in enumerate(slides, start=1)]
    assert numbers[0] == (1, []) and numbers[-1] == (len(slides), [])  # the cover and end slide carry no number
    assert all(found == [str(k)] for k, found in numbers[1:-1]), numbers
    texts, storyline = _slide_texts(out), spec.deck["storyline"]
    questions = {question["id"]: question["text"] for question in storyline["questions"]}
    expected, k = [], 4
    for section in sections:
        mine = [slide for slide in content if slide["section"] == section["id"]]
        assert section["title"] in _at(slides[k - 1], (0.61, 1.87))  # the divider names its section and its question
        assert [text for text in questions.values() if text in texts[k - 1]] == [questions[section["question"]]]
        expected += [(k + 1 + j, render_text(slide["title"], spec.points), section["title"], slide["source"])
                     for j, slide in enumerate(mine)]
        k += 1 + len(mine)
    for position, title, tracker, source in expected:
        assert _at(slides[position - 1], TITLE_BOX) == [title], (position, title)
        assert _at(slides[position - 1], TRACKER_BOX) == [tracker], (position, tracker)  # the tracker is the section
        assert _at(slides[position - 1], SOURCE_BOX) == [source], (position, source)
    assert spec.deck["meta"]["title"] in texts[0].split("\n")
    answer = render_text(storyline["answer"], spec.points)
    assert _at(slides[1], TITLE_BOX) == ["Executive summary: " + answer]
    assert _at(slides[1], SOURCE_BOX) == ["Source: Harbour Line case summary"]
    # each row of the executive summary sits beside its label, the rows from the top down in the storyline's order
    middle = {shape.text_frame.text: Emu(shape.top + shape.height // 2).inches for shape in slides[1].shapes
              if shape.has_text_frame}
    rows = [(middle[row["label"]], middle[render_text(row["text"], spec.points)]) for row in storyline["exec_rows"]]
    assert all(abs(label - text) <= NEAR for label, text in rows) and rows == sorted(rows) and len(rows) == 4
    assert all(section["title"] in texts[2] for section in sections)
    assert _holding(out, LOWER_CONFIDENCE) == []  # a case number whose excerpt was re-found earns no such note
    # the file's properties name the deck and nobody: neither the author nor the dates of the library's own template
    core = Presentation(str(out)).core_properties
    assert (core.title, core.author, core.last_modified_by) == (spec.deck["meta"]["title"], "", "")
    assert core.created is None and core.modified is None
    assert [path.parent for path in tmp_path.rglob(".ucd-cache")] == [spec_dir]
    # backup slides follow the end slide in spec order with the next page numbers and no tracker, as they are in no
    # section; the executive summary names each source its numbers come from; and no meta.theme draws with jc
    build = _build_module(monkeypatch)
    run = _inside(build, capsys, tmp_path / "backup", [
        _set("/slides/2/role", "backup"), _set("/slides/5/role", "backup"), _cut("/meta/theme"),
        _set("/sources/-", {"id": "src-books", "kind": "case", "name": "Annual accounts", "input_id": "in-1"}),
        _set("/data_points/0/source_id", "src-books")])
    assert run.code == 0, run.err
    slides = list(Presentation(str(run.out)).slides)
    assert len(slides) == 16
    assert [_at(slide, TITLE_BOX) for slide in slides[-2:]] == [[_shown_title(2)], [_shown_title(5)]]
    assert [_at(slide, PAGE_BOX) for slide in slides[-3:]] == [[], ["15"], ["16"]]  # the end slide comes before them
    assert all(_at(slide, TRACKER_BOX) == [] for slide in slides[-2:])
    assert _at(slides[1], SOURCE_BOX) == ["Source: Harbour Line case summary; Annual accounts"]
    # the layout presets: their slots by name, side by side from the left inside the body box, none over another, in
    # the shares each preset gives, and the band under both halves
    boxes = {name: layout(BODY) for name, layout in LAYOUTS.items()}
    halves = {"split_50": 0.5, "split_55": 0.55, "split_60": 0.6, "split_band": 0.5}
    panels = {"panels_%d" % count: ["p%d" % (k + 1) for k in range(count)] for count in (2, 3, 4)}
    assert {name: list(slots) for name, slots in boxes.items()} == {
        "full": ["main"], **{name: ["left", "right"] for name in halves}, "split_band": ["left", "right", "band"],
        **panels}
    band = boxes["split_band"]["band"]
    assert boxes["full"]["main"] == BODY and band.w == BODY.w and band.y + band.h == pytest.approx(BODY.y + BODY.h)
    for name, slots in boxes.items():
        row = [box for slot, box in slots.items() if slot != "band"]
        share = halves.get(name, 1 / len(row))
        assert row[0].w / sum(box.w for box in row) == pytest.approx(share), name
        assert all(box.w == pytest.approx(row[-1].w) for box in row[1:]), name
        assert row[0].x == BODY.x and row[-1].x + row[-1].w == pytest.approx(BODY.x + BODY.w), name
        assert all(right.x - (left.x + left.w) > 0.2 for left, right in zip(row, row[1:])), name
        floor = band.y - 0.2 if name == "split_band" else BODY.y + BODY.h + NEAR
        assert all(box.y == BODY.y and BODY.h / 2 < box.h and box.y + box.h < floor for box in row), name

    def part(text: str) -> dict:
        return {"kind": "table", "columns": ["Item"], "rows": [[{"kind": "bold", "text": text}]]}
    slotted = {"left": part("Shown at the left"), "right": part("Shown at the right"),
               "band": {"kind": "band", "text": "Shown along the bottom"}}
    three = {slot: part("Shown " + place) for slot, place in zip(panels["panels_3"], ("first", "second", "third"))}
    run = _inside(build, capsys, tmp_path / "slotted", [
        _set("/slides/1/layout", "split_band"), _set("/slides/1/body", {"slots": slotted}),
        _set("/slides/6/layout", "panels_3"), _set("/slides/6/body", {"slots": three})])
    assert run.code == 0, run.err
    slides = list(Presentation(str(run.out)).slides)
    for position, layout, bodies in ((6, "split_band", slotted), (13, "panels_3", three)):
        for slot, body in bodies.items():
            text = body["text"] if slot == "band" else body["rows"][0][0]["text"]
            assert _inside_box(slides[position - 1], text, boxes[layout][slot]), (layout, slot)


def test_failed_check_writes_draft_and_exits_1(tmp_path, monkeypatch, capsys):
    from ucd.compile import chrome
    from ucd.compile.compiler import compile_deck
    from ucd.components.base import BodyError
    from ucd.draw.theme import load_theme
    from ucd.spec.load import load_spec
    lost = _set("/data_points/8/excerpt", "a lease of about $3.2 million each year")  # a point's excerpt not re-found
    spec_dir = _patched(tmp_path / "harbour-line", [
        _cut("/slides/0/source"), lost, _set("/slides/3/id", "risk" + EN_DASH + "insurance"),
        _set("/slides/3/highlight", "cost " + EM_DASH + " high")])
    out = tmp_path / "out" / "harbour.pptx"
    run = _build(spec_dir, "--out", out)
    assert run.returncode == 1, run.stderr
    # a finding is one line that names the rule and the slide, a dash it quotes written as a hyphen, then its fix
    findings = run.stderr.splitlines()
    [at] = [k for k, line in enumerate(findings) if line.startswith("FAIL U-P3 choice-matrix /slides/0")]
    assert findings[at + 1].startswith("  fix: ") and len(findings[at + 1]) > 20
    assert "risk-insurance /slides/3" in run.stderr and "'cost - high'" in run.stderr
    assert EM_DASH not in run.stderr and EN_DASH not in run.stderr
    assert sorted(p.name for p in out.parent.iterdir()) == ["harbour.DRAFT.pptx"]
    summary = _summary(run)
    assert summary["ok"] is False and summary["draft"] is True and summary["fails"] >= 1 and summary["warns"] >= 1
    assert summary["pptx"] == str(out.parent / "harbour.DRAFT.pptx")
    texts = _slide_texts(out.parent / "harbour.DRAFT.pptx")
    assert len(texts) == 16
    assert all(DRAFT_STICKER in text for text in texts)
    # a spec the schema rejects is still drawn as a draft, and a point whose excerpt is not re-found in the input's
    # text keeps its lower-confidence note there
    out = tmp_path / "schema" / "harbour.pptx"
    run = _build(_patched(tmp_path / "schema-harbour-line", [_set("/meta/colour", "red"), lost]), "--out", out)
    assert run.returncode == 1, run.stderr
    assert "SCHEMA" in run.stderr
    draft = out.parent / "harbour.DRAFT.pptx"
    assert sorted(p.name for p in out.parent.iterdir()) == [draft.name]
    texts = _slide_texts(draft)
    assert all(DRAFT_STICKER in text for text in texts)
    [position] = _titled(draft, _shown_title(8))
    assert LOWER_CONFIDENCE + ": Lease cost of two diesel ferries" in texts[position - 1]
    # so is a spec the compiler cannot draw: a slide it cannot draw is a note that says why, on its own page. error and
    # a FAIL BODY line name the slide when the checks had passed, and a schema finding names it when they had not
    build = _build_module(monkeypatch)
    cells = "cells needs one row per criterion (3) and one cell per option (3) in each row"
    required = "missing required: "
    for name, patch, position, error, finding in (
            ("cells", [_cut("/slides/0/body/cells/0/2")], 5, "slide choice-matrix: " + cells, None),
            ("no-body", [_cut("/slides/2/body")], 7, "slide choice-verdict: a filled slide needs a body", None),
            ("rows", [_set("/slides/1/body/rows", "none")], 6, None, "FAIL SCHEMA choice-refit /slides/1/body"),
            ("excerpt", [_set("/data_points/8/excerpt", 5)], None, None, "FAIL SCHEMA - /data_points/8/excerpt"),
            ("no-value", [_set("/data_points/-", {"id": "gap", "label": "Gap", "unit": "$M", "source_id": "src-case"}),
                          _set("/meta/title", "Close the {gap}"), _set("/meta/footer", "Close the {gap}")], 1, None,
             "FAIL SCHEMA - /data_points/10: %svalue" % required),
            ("status", [_cut("/slides/2/status")], None, None,
             "FAIL SCHEMA choice-verdict /slides/2: %sstatus" % required),
            ("role", [_cut("/slides/2/role"), _cut("/slides/2/source")], None, None,
             "FAIL SCHEMA choice-verdict /slides/2: %srole" % required)):
        run = _inside(build, capsys, tmp_path / name, patch)
        assert run.code == 1 and [path.name for path in run.out.parent.iterdir()] == [run.draft.name], (name, run.err)
        texts = _slide_texts(run.draft)
        assert len(texts) == 16 and all(DRAFT_STICKER in text for text in texts), name
        assert [k for k, text in enumerate(texts, start=1) if NOT_DRAWN in text] == ([position] if position else [])
        assert run.summary["draft"] is True and run.summary["pptx"] == str(run.draft), name
        assert (run.summary["error"] or "").startswith(error or "") and bool(run.summary["error"]) == bool(error), name
        assert ("FAIL BODY " + error if error else finding) in run.err, (name, run.err)
        assert not error or error in texts[position - 1], name
    # an error of any other kind while a slide is drawn, a file error too, still gives the draft and names the slide in
    # error; stderr calls it a BUILD failure, a fault in the skill and not in the slide's body, with the traceback
    content_page = chrome.content_page
    for error in (KeyError("ink"), OSError(2, "No such file", "icon.png")):
        def broken(deck, spec, slide_spec, *args):
            if slide_spec["id"] == "risk-standby":
                raise error
            return content_page(deck, spec, slide_spec, *args)
        with monkeypatch.context() as patched:
            patched.setattr(chrome, "content_page", broken)
            run = _inside(build, capsys, tmp_path / type(error).__name__, [])
        assert run.code == 1 and [path.name for path in run.out.parent.iterdir()] == [run.draft.name], run.err
        why = "slide 11 (risk-standby): %s: %s" % (type(error).__name__, error)
        assert run.summary["error"] == why and "FAIL BUILD " + why in run.err and "Traceback" in run.err
        assert "FAIL BODY" not in run.err, run.err
        assert _holding(run.draft, NOT_DRAWN) == [11]
    # the other ways a body's parts do not agree, each refused with the slide's id
    for k, (patch, why) in enumerate((
            ([_cut("/slides/0/body/overall/2")], "choice-matrix: overall needs one verdict per option (3), not 2"),
            ([_set("/slides/0/body/win", "opt-x")], "choice-matrix: win 'opt-x' is not one of the options opt-a, "),
            ([_cut("/slides/1/body/rows/1/2")], "choice-refit: table rows 2 need one cell per column (3)"),
            ([_cut("/slides/1/body/aligns/2")], "choice-refit: aligns needs one entry per column (3), not 2"),
            ([_set("/slides/2/layout", "split_50")], "choice-verdict: one body fills the body box, so its layout is"),
            ([_set("/slides/2/layout", "split_50"), _set("/slides/2/body", {"slots": {}})],
             "choice-verdict: a filled slide needs a body"),
            ([_set("/slides/2/layout", "split_50"), _set("/slides/2/body", {"slots": {
                "middle": {"kind": "band", "text": "Lease now"}}})],
             "choice-verdict: layout split_50 has the slots left, right, not middle"))):
        spec = load_spec(_patched(tmp_path / ("refused-%d" % k), patch))
        with pytest.raises(BodyError) as refused:
            compile_deck(spec, load_theme("jc"), tmp_path / "refused.pptx", tmp_path / "cache", draft=False)
        assert str(refused.value).startswith("slide " + why), (k, str(refused.value))
    # a ghost slide needs no body yet, and a deck title too long for a file property is cut to what one holds
    ghost = load_spec(_patched(tmp_path / "ghost", [_set("/slides/2/status", "ghost"), _cut("/slides/2/body"),
                                                    _set("/meta/title", "Harbour" * 40)]))
    compile_deck(ghost, load_theme("jc"), tmp_path / "ghost.pptx", tmp_path / "cache", draft=False)
    assert _titled(tmp_path / "ghost.pptx", _shown_title(2)) == [7]
    assert Presentation(str(tmp_path / "ghost.pptx")).core_properties.title == ("Harbour" * 40)[:255]


def test_draft_waiting_for_verdicts_and_checkpoints_is_audited(tmp_path, monkeypatch, capsys):
    build = _build_module(monkeypatch)
    waiting = [_cut("/qa/checkpoints/cp3"), _cut("/qa/judged/G-03")]
    source, saving = CALC
    typed = [source, _set("/data_points/-", {**saving["value"], "label": "Cash kept by leasing 7 ferries"}),
             _set("/slides/8/body/text", "Leasing keeps {lease_saving} of cash free in the first year")]
    # the audits find in the draft what they find once the verdicts and the checkpoint are recorded, a typed 7 and
    # slides that are half empty, and the draft is still the only file written
    recorded = _inside(build, capsys, tmp_path / "recorded", typed)
    others: list = []
    with monkeypatch.context() as patched:  # the audits are the one hook it runs
        patched.setattr(build, "POST_BUILD_HOOKS", (_hook(others, tmp_path / "waiting", fails=0),))
        run = _inside(build, capsys, tmp_path / "waiting", typed + waiting)
    assert others == []
    assert recorded.code == run.code == 1, run.err
    assert recorded.summary["audit_fails"] == 1 and "'7'" in recorded.summary["audits"][0], recorded.summary
    assert "FAIL N-01 money-lease" in recorded.err and "WARN L-HALF choice-verdict" in recorded.err, recorded.err
    assert run.err.endswith(recorded.err) and run.err.count("FAIL U-Q") == 2, run.err
    # the draft that waits for its verdicts and checkpoints lists what the user must hear at checkpoint 3
    limits = ("allowed_fits", "image_numbers", "estimates", "literals", "placeholders", "judged_fails")
    assert run.summary == {**recorded.summary, "fails": 2, "pptx": str(run.draft)}, run.summary
    assert [run.summary[key] for key in limits] == [[], 0, [], 0, [], []], run.summary
    guess = {"id": "idle_cost", "label": "Cost of an idle day", "value": 0.1, "unit": "$M", "decimals": 1,
             "source_id": "src-calc", "estimate": True, "calc": "0.1", "assumptions": ["A full ferry"],
             "basis": "a day of fares."}
    told = [_set("/data_points/2/excerpt_from", "image"), _set("/meta/names", ["Pier 9"]),
            _set("/slides/4/allow_fit", {"reason": "Reference list"}), source, _set("/data_points/-", guess),
            _set("/slides/8/footnotes", ["An idle day costs {idle_cost}."]),
            _set("/qa/judged/B-01", {"verdict": "fail", "note": "Slide 9 keeps its point in the body"}),
            {"op": "replace", "path": "/slides/6/body/rows/2/1",
             "value": {"kind": "bold", "point": {"placeholder": True, "label": "Fares"}}}]
    run = _inside(build, capsys, tmp_path / "limits", told + waiting)
    assert [run.summary[key] for key in limits] == [
        [{"slide": "risk-levers", "reason": "Reference list"}], 1,
        [{"label": "Cost of an idle day", "basis": "a day of fares"}], 1,
        [{"slide": "money-earnings", "label": "Fares"}],
        [{"rule": "B-01", "note": "Slide 9 keeps its point in the body"}]], run.summary
    assert _holding(run.draft, "Estimate: Cost of an idle day, a day of fares.") == [15]
    assert [path.name for path in run.out.parent.iterdir()] == [run.draft.name]
    assert all(DRAFT_STICKER in text for text in _slide_texts(run.draft))
    # a deck that passes the audits gets no finding for being a draft, and its summary says that they ran
    final, run = (_inside(build, capsys, tmp_path / name, ops) for name, ops in (("final", []), ("draft", waiting[:1])))
    assert (final.code, run.code, run.summary["audit_fails"], run.summary["audits"]) == (0, 1, 0, []), run.summary
    assert run.err.endswith(final.err) and len(run.err.splitlines()) == len(final.err.splitlines()) + 2, run.err
    # a body that cannot be drawn is told on stderr and in error, not only on its slide, and stops the audits
    run = _inside(build, capsys, tmp_path / "body", typed + waiting + [_cut("/slides/0/body/cells/0/2")])
    assert run.code == 1 and run.summary["error"].startswith("slide choice-matrix: cells needs one row"), run.summary
    assert "FAIL BODY " + run.summary["error"] in run.err and _holding(run.draft, NOT_DRAWN) == [5], run.err
    assert "audit_fails" not in run.summary and "N-01" not in run.err, run.err
    # nor do the audits run while any other rule fails or a fit warning blocks
    rows = [[{"kind": "bold", "text": "Lever"}, {"kind": "txt", "text": LONG_TEXT}] for _ in range(9)]
    for name, patch, told in (("rule", _cut("/slides/0/source"), "FAIL U-P3 choice-matrix"),
                              ("fit", _set("/slides/4/body/rows", rows), "FAIL FIT slide 10 (risk-levers)")):
        run = _inside(build, capsys, tmp_path / name, typed + waiting + [patch])
        assert run.code == 1 and told in run.err and "N-01" not in run.err, (name, run.err)
        assert not {"audit_fails", "audits", *limits} & set(run.summary), (name, run.summary)


def test_fit_warning_makes_draft_unless_allow_fit(tmp_path, monkeypatch, capsys):
    rows = [[{"kind": "bold", "text": "Lever"}, {"kind": "txt", "text": LONG_TEXT}] for _ in range(9)]
    overflow = [{"op": "replace", "path": "/slides/4/body/rows", "value": rows}]
    out = tmp_path / "out" / "harbour.pptx"
    run = _build(_patched(tmp_path / "crowded", overflow), "--out", out)
    assert run.returncode == 1, run.stderr
    assert "risk-levers" in run.stderr and "cut about" in run.stderr
    assert sorted(p.name for p in out.parent.iterdir()) == ["harbour.DRAFT.pptx"]
    summary = _summary(run)
    assert summary["ok"] is False and summary["draft"] is True and summary["fails"] == 0
    assert summary["fit_blocking"] >= 1
    assert all(DRAFT_STICKER in text for text in _slide_texts(out.parent / "harbour.DRAFT.pptx"))
    allowed = overflow + [{"op": "add", "path": "/slides/4/allow_fit", "value": {"reason": "Reference list"}}]
    out = tmp_path / "allowed" / "harbour.pptx"
    run = _build(_patched(tmp_path / "crowded-allowed", allowed), "--out", out)
    assert run.returncode == 0, run.stderr
    assert sorted(p.name for p in out.parent.iterdir()) == ["answers.md", "harbour-sources.xlsx", "harbour.pptx",
                                                           "storyline.md"]
    summary = _summary(run)
    assert summary["ok"] is True and summary["draft"] is False and summary["fit_blocking"] == 0
    assert "WARN FIT slide 10 (risk-levers)" in run.stderr and "DRAFT" not in run.stderr
    assert not any(DRAFT_STICKER in text for text in _slide_texts(out))
    # a rebuild that ends as a draft leaves the last final file as it was
    kept = out.read_bytes()
    run = _build(_patched(tmp_path / "crowded-again", overflow), "--out", out)
    assert run.returncode == 1, run.stderr
    assert sorted(p.name for p in out.parent.iterdir()) == ["answers.md", "harbour-sources.xlsx", "harbour.DRAFT.pptx",
                                                           "harbour.pptx", "storyline.md"]
    assert out.read_bytes() == kept
    # a rebuild that passes again leaves that draft, and says on stderr that it is not the deck
    build = _build_module(monkeypatch)
    run = _inside(build, capsys, tmp_path / "passes-again", allowed, out)
    assert run.code == 0 and run.draft.is_file()
    assert [line for line in run.err.splitlines() if "DRAFT" in line] == [
        "build.py: %s is the draft of an earlier run, not this deck" % run.draft]
    # only a fit warning blocks, on any slide without an allow_fit that gives a reason, and before any hook runs; a
    # character the fonts lack is a warning a final deck still prints
    criteria = [_set("/slides/0/body/criteria", ["Upfront cost"] * 14),
                _set("/slides/0/body/cells", [[{"rating": "Fair"}] * 3] * 14)]
    for name, patch, blocked in (
            ("blank-reason", overflow + [_set("/slides/4/allow_fit", {"reason": "  "})],
             "FAIL FIT slide 10 (risk-levers) table: Lever: cut about"),
            ("exec-row", [_set("/storyline/exec_rows/1/text", " ".join([LONG_TEXT] * 3))],
             "FAIL FIT slide 2 (exec summary)"),
            ("criteria", criteria, "FAIL FIT slide 5 (choice-matrix) options_matrix: Upfront cost: cut about"),
            ("glyph", [_set("/slides/5/footnotes", ["The crew calls it " + chr(0x5E02)])], None)):
        hooks = []
        with monkeypatch.context() as patched:
            patched.setattr(build, "POST_BUILD_HOOKS", (_hook(hooks, out, fails=0),))
            run = _inside(build, capsys, tmp_path / name, patch)
        assert (run.code, len(hooks)) == ((1, 0) if blocked else (0, 1)), (name, run.err)
        assert bool(run.summary["fit_blocking"]) == bool(blocked) and (blocked or "") in run.err, (name, run.err)
        glyphs = [line for line in run.err.splitlines() if "MISSING_GLYPH" in line]
        assert [line.split(")")[0] for line in glyphs] == (
            [] if blocked else ["WARN MISSING_GLYPH slide 11 (risk-standby"]), (name, run.err)
    # a benchmark line across a value cannot be cured by cutting text, so the advice is about the chart
    half = {"id": "half_refit", "label": "Half a refit", "value": 6.0, "unit": "$M", "decimals": 1,
            "source_id": "src-calc", "calc": "refit_cost / 2", "derived_from": ["refit_cost"]}
    chart = {"kind": "column_bar", "unit": "$M", "categories": ["Refit", "Electric", "Lease"],
             "points": [{"data_ref": ref} for ref in ("refit_cost", "elec_cost", "lease_cost")], "highlight": "Lease",
             "benchmark": {"label": "Half a refit", "point": {"data_ref": "half_refit"}}}
    chart_fix = ("  fix: give the chart a larger slot or show fewer columns; if the warning stays, leave benchmark or "
                 "cagr out and state that number in the text, or give the slide allow_fit with a reason")
    for name, unit, value in (("benchmark", "$M", "$3.2M"),
                              ("long-unit", "million dollars a year, all costs in", "3.2 mill")):
        run = _inside(build, capsys, tmp_path / name, CALC[:1] + [
            *(_set("/data_points/%d/unit" % k, unit) for k in (4, 6, 8)), _set("/data_points/-", dict(half, unit=unit)),
            _set("/slides/4/body", chart), _set("/slides/4/highlight", "Lease")])
        assert run.code == 1 and "column_bar: on the benchmark line: " + value in run.err, (name, run.err)
        assert chart_fix in run.err.splitlines(), (name, run.err)
    # nor can a CAGR arrow too short for its rate, but a placeholder's name on the arrow can be cut
    names = ["Refit", "Electric", "Lease", *("Lease %s" % letter for letter in "BCDEFG")]
    rising = {"kind": "column_bar", "unit": "$M", "categories": names, "highlight": "Lease",
              "points": [{"data_ref": ref} for ref in ["refit_cost", "elec_cost"] + ["lease_cost"] * 7]}
    for name, point, cut in (("rate", {"data_ref": "half_refit"}, False),
                             ("rate-missing", {"placeholder": True, "label": "Growth"}, True)):
        body = dict(rising, cagr={"from": "Refit", "to": "Electric", "point": point})
        run = _inside(build, capsys, tmp_path / name, CALC[:1] + [
            _set("/data_points/-", half), _set("/slides/4/body", body), _set("/slides/4/highlight", "Lease")])
        assert run.code == 1 and " CAGR from Refit to Electric" in run.err, (name, run.err)
        assert (chart_fix in run.err.splitlines()) is not cut, (name, run.err)
    # an audit failure a post_build hook reports keeps the build a draft too: the hooks read the compiled deck under
    # its own name before any final file exists, and what a hook writes beside it goes only where the deck goes
    failed, seen = tmp_path / "audit-failed" / "harbour.pptx", []
    monkeypatch.setattr(build, "POST_BUILD_HOOKS", (_hook(seen, failed, fails=1),))
    assert build.main([str(tmp_path / "crowded-allowed"), "--out", str(failed)]) == 1
    summary = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert seen == [("harbour.pptx", True, False)]
    assert sorted(p.name for p in failed.parent.iterdir()) == ["harbour.DRAFT.pptx"]
    assert summary["ok"] is False and summary["draft"] is True and summary["audit_fails"] == 1
    passed, seen = tmp_path / "audit-passed" / "harbour.pptx", []
    monkeypatch.setattr(build, "POST_BUILD_HOOKS", (_hook(seen, passed, fails=0),))
    assert build.main([str(tmp_path / "crowded-allowed"), "--out", str(passed)]) == 0
    summary = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert seen == [("harbour.pptx", True, False)]
    assert sorted(p.name for p in passed.parent.iterdir()) == ["harbour-sources.xlsx", "harbour.pptx"]
    assert summary["ok"] is True and summary["pptx"] == str(passed) and summary["audit_fails"] == 0


def test_derived_point_adds_team_calculation_footnote(tmp_path, monkeypatch, capsys):
    from ucd.spec.grade import NOT_REFOUND
    ops = CALC + [_set("/slides/8/body/text", "Leasing keeps {lease_saving} of cash free in the first year"),
                  _set("/slides/8/footnotes", [OWN_NOTE])]
    out = tmp_path / "out" / "harbour.pptx"
    run = _build(_patched(tmp_path / "harbour-line", ops), "--out", out)
    assert run.returncode == 0, run.stderr  # notes of two lines fit below the body box and keep the file final
    assert "FAIL" not in run.stderr
    texts = _slide_texts(out)
    [position] = _titled(out, _shown_title(8))
    assert "$8.8M" in texts[position - 1]
    assert _holding(out, OUTSIDE_LABEL) == []  # a calculation from case points stays inside the case
    assert [k for k, text in enumerate(texts, start=1) if TEAM_CALCULATION in text] == [position]
    from pptx.enum.text import MSO_ANCHOR
    from ucd.compile.chrome import FOOTNOTE_PT, FOOTNOTE_W
    from ucd.draw import measure
    [shape] = _ending_at(Presentation(str(out)).slides[position - 1], FOOTNOTE_BOX)
    footnote = shape.text_frame.text
    assert footnote.startswith(OWN_NOTE) and TEAM_CALCULATION in footnote
    assert measure.line_count(OWN_NOTE, FOOTNOTE_W, FOOTNOTE_PT) == 1
    assert measure.line_count(footnote, FOOTNOTE_W, FOOTNOTE_PT) == 2
    # the two lines grow upward from the footnote line's bottom edge, clear of the rule at 7.06 and of the source line
    # and page number at 7.11, in a box that holds them and stays below the body box
    assert shape.text_frame.vertical_anchor == MSO_ANCHOR.BOTTOM
    assert Emu(shape.top).inches >= BODY_BOTTOM - NEAR
    assert Emu(shape.height).inches >= measure.height_in(footnote, FOOTNOTE_W, FOOTNOTE_PT) - NEAR
    # a footnote line that needs more room than the gap below the body box is a fit warning naming the slide, which
    # keeps the file a draft
    crowded = ops[:3] + [{"op": "replace", "path": "/slides/8/footnotes", "value": [OWN_NOTE] * 3}]
    out = tmp_path / "crowded" / "harbour.pptx"
    run = _build(_patched(tmp_path / "crowded-notes", crowded), "--out", out)
    assert run.returncode == 1, run.stderr
    assert "FAIL FIT slide %d (money-lease) footnote:" % position in run.stderr and "cut about" in run.stderr
    # the one calculation is shorter than the sentence that would stand in for it, so it stays; the advice names what is
    # left to cut, and never a caveat
    assert _holding(out.parent / "harbour.DRAFT.pptx",
                    OWN_NOTE + " Team calculation: Cash kept by leasing in the first year.") == [position]
    [advice] = [line for line in run.stderr.splitlines() if line.startswith("  fix: shorten")]
    assert all(word in advice for word in ("own footnotes", "label and basis", "Team calculation", "Estimate",
                                           "Lower confidence", "never drop a caveat", "another slide", "allow_fit"))
    assert "split" not in advice, advice
    summary = _summary(run)
    assert summary["fails"] == 0 and summary["fit_blocking"] == 1
    assert sorted(p.name for p in out.parent.iterdir()) == ["harbour.DRAFT.pptx"]
    # a derived number shown through deck text earns the note on every slide that draws it: a section title on the
    # agenda, on its divider and in its slides' tracker, the kicker on the cover and the end slide, and an exec row
    build = _build_module(monkeypatch)
    for name, patch, expected in (
            ("deck-text", [_set("/sections/0/title", "The choice that keeps {lease_saving}"),
                           _set("/meta/kicker", "Fleet renewal that keeps {lease_saving}")], [1, 3, 4, 5, 6, 7, 16]),
            ("exec-row", [_set("/storyline/exec_rows/0/text", "Leasing keeps {lease_saving} free")], [2])):
        run = _inside(build, capsys, tmp_path / name, CALC + patch)
        assert run.code == 0, (name, run.err)
        assert _holding(run.out, "$8.8M") == _holding(run.out, TEAM_CALCULATION) == expected, name
    # one note names every calculation on the slide, by its id when its label is blank. A point whose excerpt was not
    # re-found earns the lower-confidence note, with the reason, on each slide that shows it, in the workbook and on a
    # final deck; a derived number its label holds is shown there too, so it earns its own note. An estimate earns a
    # note of its own, with its basis, in place of the calculation's: a number its basis holds is on the slide too
    lost = _set("/data_points/8/excerpt", "a lease of about $3.2 million each year")
    guess = {"id": "idle_days", "label": "Idle days", "value": 12, "unit": "days", "source_id": "src-case",
             "estimate": True, "calc": "12", "assumptions": ["One idle day a month"],
             "basis": "one idle day a month on ferries {age_old} old."}
    hunch = dict(guess, id="idle_cost", label="Cost of an idle day", value=0.1, unit="$M", decimals=1, calc="0.1",
                 source_id="src-calc", basis="a day of fares")
    note = LOWER_CONFIDENCE + ": %s (" + NOT_REFOUND + ")"
    label = "Lease cost of two diesel ferries"
    run = _inside(build, capsys, tmp_path / "notes", CALC + [
        lost, _set("/data_points/-", GAP), _set("/data_points/-", guess), _set("/data_points/-", hunch),
        _set("/slides/5/footnotes", ["{lease_saving}, {lease_gap}, {idle_days} and {idle_cost}"])])
    assert run.code == 0, run.err
    texts = _slide_texts(run.out)
    assert _holding(run.out, note % label) == _holding(run.out, LOWER_CONFIDENCE + ": " + label) == [2, 5, 6, 7, 15]
    assert "%s: Cash kept by leasing in the first year; lease_gap." % TEAM_CALCULATION in texts[10]
    assert ("lease_gap. Estimate: Idle days, one idle day a month on ferries 28 years old; Cost of an idle day, a day "
            "of fares.") in texts[10]
    assert _holding(run.out, "Estimate: ") == [11] and texts[10].count("Cost of an idle day") == 1
    # a basis left blank, which the checks fail, adds nothing after the label on the draft
    from ucd.compile.chrome import notes_for
    from ucd.spec.load import load_spec
    blank = load_spec(_patched(tmp_path / "blank", CALC + [_set("/data_points/-", dict(hunch, basis=" "))]))
    assert notes_for(blank, None, ["idle_cost"], frozenset()) == ["Estimate: Cost of an idle day."]
    # the full stop that ends an abbreviation stays inside the note, which ends in one full stop
    abroad = dict(hunch, label="Cost of a day in the U.S.", basis="fares, fuel, etc.")
    spec = load_spec(_patched(tmp_path / "abroad", CALC + [
        _set("/data_points/-", abroad), _set("/data_points/-", dict(abroad, id="idle_rate", basis=""))]))
    assert notes_for(spec, None, ["idle_cost", "idle_rate"], frozenset()) == [
        "Estimate: Cost of a day in the U.S., fares, fuel, etc; Cost of a day in the U.S."]
    # the executive summary names the source of a number that only an estimate's basis shows, and a note that is too
    # long there is told to be cut: that slide can be neither split nor given allow_fit
    rows = [dict(row, text="Lease two diesel ferries") for row in load_spec(BASE).deck["storyline"]["exec_rows"]]
    rows[0]["text"] = "Each idle day costs {idle_cost}"
    for basis, code in (("a tenth of {lease_cost}", 0), (LONG_TEXT + ", " + LONG_TEXT + ", " + LONG_TEXT, 1)):
        summed = _inside(build, capsys, tmp_path / ("exec-%d" % code), CALC + [
            _set("/data_points/-", dict(hunch, basis=basis)), _set("/storyline/exec_rows", rows)])
        assert summed.code == code, summed.err
        if code == 0:
            assert "Source: Calculations; Harbour Line case summary" in _slide_texts(summed.out)[1]
        else:
            [advice] = [line for line in summed.err.splitlines() if line.startswith("  fix: shorten")]
            assert "FAIL FIT slide 2 (exec summary) footnote" in summed.err
            assert "split" not in advice and "allow_fit" not in advice and "basis" in advice, advice
            assert _holding(summed.draft, WORKINGS) == []  # the slide shows no calculation
    # it names the sources of the quoted numbers that a calculated one rests on too, here two steps away, after the
    # sources of the numbers it shows, and not the calculations between them. Where the line has no room for them all in
    # its two rows, a pointer to the workbook ends it, and where even that has none the first ones stand alone. A loop,
    # an id no point has and one that is not text lead nowhere, and the draft still names the rest
    rows[0]["text"] = "Leasing keeps {week_saving} free each week"
    week = dict(CALC[1]["value"], id="week_saving", label="Cash kept in a week", value=0.17,
                calc="lease_saving / 52", derived_from=["lease_saving"])
    books = [_set("/sources/-", {"id": "src-books", "kind": "case", "name": "Annual accounts", "input_id": "in-1"}),
             _set("/data_points/4/source_id", "src-books"), _set("/storyline/exec_rows", rows)]
    loop = [_set("/data_points/10/derived_from", ["week_saving", "nobody", 7, "refit_cost", "lease_cost"])]
    model = [_set("/sources/-", {"id": "src-model", "kind": "derived", "name": "Fleet model"}),
             _set("/data_points/10/source_id", "src-model")]
    fits, over, far = (" of the ferry fleet" * k for k in (18, 19, 20))  # the most two rows hold after two names, more
    for name, patch, code, line in (
            ("rests", [], 0, "Calculations; Annual accounts; Harbour Line case summary"),
            ("between", model, 0, "Calculations; Annual accounts; Harbour Line case summary"),
            ("two", [_set("/sources/0/name", "Case" + fits)], 0, "Calculations; Annual accounts; Case" + fits),
            ("three", [_set("/sources/0/name", "Case" + over)], 0,
             "Calculations; Annual accounts; others in the source workbook"),
            ("first", [_set("/sources/2/name", "Accounts" + far)], 0,
             "Calculations; others in the source workbook"),
            ("alone", [_set("/sources/1/name", "Sums" + far)], 0, "Sums" + far),
            ("shown", [_set("/storyline/exec_rows/1/text", "The lease costs {lease_cost}"),
                       _set("/sources/0/name", "Case" + over)], 0, "Calculations; Case" + over),
            ("loop", loop, 1, "Calculations; Annual accounts; Harbour Line case summary")):
        summed = _inside(build, capsys, tmp_path / name, CALC + [_set("/data_points/-", week)] + books + patch)
        assert summed.code == code, (name, summed.err)
        shown = _at(Presentation(str(summed.draft if code else summed.out)).slides[1], SOURCE_BOX)
        assert shown == ["Source: " + line], name
    with zipfile.ZipFile(run.out.with_name("harbour-sources.xlsx")) as book:
        assert "<t>%s</t>" % NOT_REFOUND in book.read("xl/sharedStrings.xml").decode("utf-8")
    run = _inside(build, capsys, tmp_path / "label", CALC + [
        lost, _set("/data_points/8/label", "Lease cost, which leaves {lease_saving}")])
    assert run.code == 0, run.err
    assert (_holding(run.out, note % "Lease cost, which leaves $8.8M") == _holding(run.out, "$8.8M")
            == _holding(run.out, TEAM_CALCULATION + ": Cash kept by leasing in the first year.") == [2, 5, 6, 7, 15])


def test_long_calculation_list_gives_way_to_own_footnotes(tmp_path, monkeypatch, capsys):
    # the list names each calculation's label, which may hold another number, until the whole footnote needs a third
    # line. Then one sentence stands in for the list alone: the slide's own footnotes, the estimate and the
    # lower-confidence note stay whole, and the deck is final
    from ucd.spec.grade import NOT_REFOUND
    own = ["Costs are before any financing.", "The lease ends with the season."]
    guess = {"id": "idle_cost", "label": "Cost of an idle day", "value": 0.1, "unit": "$M", "decimals": 1,
             "source_id": "src-calc", "estimate": True, "calc": "0.1", "assumptions": ["A full ferry"],
             "basis": "a day of fares"}
    rest = "Estimate: Cost of an idle day, a day of fares. %s: Premium rise on the oldest vessels (%s)." % (
        LOWER_CONFIDENCE, NOT_REFOUND)
    build = _build_module(monkeypatch)
    for name, label, listed in (
            ("short", "Cash kept for {pax_25} riders", "Team calculation: Cash kept for 3.2M riders."),
            ("long", LONG_TEXT + ", for {pax_25} riders", WORKINGS)):
        run = _inside(build, capsys, tmp_path / name, [
            CALC[0], _set("/data_points/-", dict(CALC[1]["value"], label=label)), _set("/data_points/-", guess),
            _set("/data_points/9/excerpt", "a rise of some 15 percent"), _set("/slides/8/footnotes", own),
            _set("/slides/8/body/text", "Leasing keeps {lease_saving} free as premiums rise {ins_up} and an idle day "
                                        "costs {idle_cost}")])
        assert run.code == 0 and "FIT" not in run.err, (name, run.err)
        [shape] = _ending_at(Presentation(str(run.out)).slides[14], FOOTNOTE_BOX)
        assert shape.text_frame.text == " ".join([*own, listed, rest]), name
    # the workbook has no formula for a number without a calc, such as a yearly growth rate, or with a blank one, so the
    # note still names it
    growth = {"id": "lease_growth", "label": "Yearly growth of the lease cost", "value": 4, "unit": "%",
              "source_id": "src-calc", "derived_from": ["lease_cost"]}
    for name, point in (("bare", growth), ("blank", dict(growth, calc="  "))):
        run = _inside(build, capsys, tmp_path / name, [
            CALC[0], _set("/data_points/-", dict(CALC[1]["value"], label=LONG_TEXT)), _set("/data_points/-", point),
            _set("/slides/8/footnotes", [OWN_NOTE]),
            _set("/slides/8/body/text", "Leasing keeps {lease_saving} free, and its cost grows {lease_growth} a year")])
        assert run.code == 0 and "FIT" not in run.err, (name, run.err)
        [shape] = _ending_at(Presentation(str(run.out)).slides[14], FOOTNOTE_BOX)
        assert shape.text_frame.text == OWN_NOTE + (" Team calculation: Yearly growth of the lease cost; for the rest, "
                                                    "the source workbook shows each figure and its formula."), name
    # a number that only a label left out holds is not on the slide, so it earns no note there
    from ucd.compile.chrome import notes_for
    from ucd.spec.load import load_spec
    held = load_spec(_patched(tmp_path / "held", [
        CALC[0], _set("/data_points/-", dict(CALC[1]["value"], label=LONG_TEXT + ", for {pax_25} riders"))]))
    assert notes_for(held, [OWN_NOTE], ["lease_saving"], frozenset(["pax_25"])) == [OWN_NOTE, WORKINGS]


def test_calculation_built_on_an_estimate_prints_the_estimate(tmp_path, monkeypatch, capsys):
    # the calculation stays in its own list, and each estimate it rests on, two and three steps down here, is named once
    # with its basis, whether or not the slide shows one of them too; a number that such a label or basis holds is on
    # the slide, so the ink audit passes it
    crew = {"id": "crew_day", "label": "Crew cost of a day after a {ins_up} rise", "value": 0.05, "unit": "$M",
            "decimals": 2, "source_id": "src-calc", "estimate": True, "calc": "0.05",
            "assumptions": ["A full ferry"], "basis": "the crew rate"}
    day = dict(crew, id="idle_day", label="Cost of an idle day", value=0.1, decimals=1, calc="crew_day * 2",
               derived_from=["crew_day"], basis="a day of fares on ferries {age_old} old")
    week = {"id": "idle_week", "label": "Cost of an idle week", "value": 0.7, "unit": "$M", "decimals": 1,
            "source_id": "src-calc", "calc": "idle_day * 7", "derived_from": ["idle_day"]}
    left = dict(week, id="lease_left", label="Lease cost beyond an idle week", value=2.5,
                calc="lease_cost - idle_week", derived_from=["lease_cost", "idle_week"])
    points = [_set("/data_points/-", point) for point in (crew, day, week, left)]
    both = ("Estimate: Cost of an idle day, a day of fares on ferries 28 years old; "
            "Crew cost of a day after a 15% rise, the crew rate.")
    build = _build_module(monkeypatch)
    for name, text, listed in (
            ("hidden", "A lease costs {lease_left} more than an idle week", "Lease cost beyond an idle week"),
            ("shown", "An idle day costs {idle_day}, an idle week {idle_week} and a lease {lease_left} more",
             "Cost of an idle week; Lease cost beyond an idle week")):
        run = _inside(build, capsys, tmp_path / name, CALC[:1] + points + [_set("/slides/5/body/text", text)])
        assert run.code == 0, (name, run.err)
        [shape] = _ending_at(Presentation(str(run.out)).slides[10], FOOTNOTE_BOX)
        assert shape.text_frame.text == "%s: %s. %s" % (TEAM_CALCULATION, listed, both), name
    # an estimate shown alone names the estimate it is built on too. A point the case states rests on its source, as its
    # grade does, whatever its derived_from lists
    from ucd.compile.chrome import notes_for
    from ucd.spec.load import load_spec
    stated = load_spec(_patched(tmp_path / "stated", CALC[:1] + points + [
        _set("/data_points/8/derived_from", ["idle_day"])]))
    assert notes_for(stated, None, ["idle_day"], frozenset()) == [both]
    assert notes_for(stated, None, ["lease_cost"], frozenset()) == []
    # a draft of a spec the checks fail reads what it can: inputs that lead back to the point, an id no point has,
    # inputs that are not a list and a source_id that is not text add nothing
    broken = load_spec(_patched(tmp_path / "broken", CALC[:1] + [_set("/data_points/-", point) for point in (
        dict(crew, source_id={}), dict(day, derived_from=7),
        dict(week, derived_from=["lease_left", "nowhere", "idle_day", "crew_day"]), left)]))
    assert notes_for(broken, None, ["lease_left"], frozenset()) == [
        "Team calculation: Lease cost beyond an idle week.", both]


def test_many_estimates_behind_a_figure_give_way_to_the_workbook(tmp_path, monkeypatch, capsys):
    # a figure built on ten estimates stays on the executive summary, which takes no allow_fit: one sentence that points
    # to the workbook stands in for the estimates behind it, while an estimate the slide shows itself keeps its basis.
    # Each basis names the next estimate, and the last a number whose excerpt was not re-found and a calculation: what
    # only a basis left out holds is not on the slide, so it earns no note there. The calculation, which fits once the
    # estimates have given way, keeps its name, though that is longer than the sentence that could stand in for it
    behind = "the source workbook lists every estimate these figures rest on, with its basis."
    names = ("fuel", "crew", "berth", "repair", "paint", "insurance", "food", "uniform", "radio", "tug")
    ids = ["guess_%s" % name for name in names]
    guesses = [{"id": "guess_%s" % name, "label": "Yearly %s cost of a leased ferry" % name, "value": 0.1, "unit": "$M",
                "decimals": 1, "source_id": "src-calc", "estimate": True, "calc": "0.1",
                "assumptions": ["A full ferry"], "basis": "scaled from %s" % scale}
               for name, scale in zip(names, [*("the {%s} beside it" % ref for ref in ids[1:]),
                                              "{lease_saving} on ferries {age_old} old"])]
    whole = "Value of leasing for the whole season, before any financing"
    worth = {"id": "worth", "label": whole, "value": 1.0, "unit": "$M", "decimals": 1,
             "source_id": "src-calc", "calc": " + ".join(ids), "derived_from": ids}
    points = [_set("/data_points/-", point) for point in (*guesses, worth)]
    build = _build_module(monkeypatch)
    run = _inside(build, capsys, tmp_path / "harbour-line", CALC + points + [
        _set("/data_points/3/excerpt", "are some 28 years old"),
        _set("/storyline/exec_rows/0/text", "Leasing is worth {worth}"),
        _set("/slides/5/body/text", "Fuel is {guess_fuel} of the {worth} a lease is worth")])
    assert run.code == 0 and "FIT" not in run.err, run.err
    footnotes = [_ending_at(Presentation(str(run.out)).slides[k], FOOTNOTE_BOX)[0].text_frame.text for k in (1, 10)]
    assert footnotes == ["Team calculation: %s. Estimate: %s" % (whole, listed) for listed in (
        behind, "Yearly fuel cost of a leased ferry, scaled from the $0.1M beside it; " + behind)]
    with zipfile.ZipFile(run.out.with_name("harbour-sources.xlsx")) as book:
        listed = book.read("xl/sharedStrings.xml").decode("utf-8")
    assert all("<t>%s</t>" % guess["label"] in listed for guess in guesses)
    # an estimate shorter than that sentence keeps its name on a line that overruns for another reason
    from ucd.compile.chrome import notes_for
    from ucd.spec.load import load_spec
    fuel = dict(guesses[0], label="Fuel", basis="a guess")
    tenfold = dict(worth, label="Value of leasing", calc="guess_fuel * 10", derived_from=ids[:1])
    short = load_spec(_patched(tmp_path / "short", CALC[:1] + [_set("/data_points/-", p) for p in (fuel, tenfold)]))
    assert notes_for(short, [OWN_NOTE] * 3, ["worth"], frozenset())[3:] == [
        "Team calculation: Value of leasing.", "Estimate: Fuel, a guess."]
    # and it gives way when its basis names an estimate that does not fit
    long = load_spec(_patched(tmp_path / "long", CALC[:1] + [_set("/data_points/-", p) for p in (
        dict(fuel, basis="half of {guess_crew}"), dict(guesses[1], basis=", ".join([LONG_TEXT] * 3)), tenfold)]))
    assert notes_for(long, None, ["worth"], frozenset()) == ["Team calculation: Value of leasing.",
                                                             "Estimate: " + behind]


def test_outside_case_label_drawn_for_approved_web_source(tmp_path, monkeypatch, capsys):
    from ucd.spec.grade import on_web
    ops = WEB + [_set("/slides/5/body/text",
                      "Keep one older ferry on standby while the limit tightens by {limit_cut}")]
    out = tmp_path / "out" / "harbour.pptx"
    run = _build(_patched(tmp_path / "harbour-line", ops), "--out", out)
    assert run.returncode == 0, run.stderr
    texts = _slide_texts(out)
    [position] = _titled(out, _shown_title(5))
    assert "20%" in texts[position - 1]
    assert [k for k, text in enumerate(texts, start=1) if OUTSIDE_LABEL in text] == [position]
    # a case deck made from public sources alone has no case for a number to be outside of
    build = _build_module(monkeypatch)
    public = {"id": "src-case", "kind": "web", "name": "Harbour Line yearbook", "tier": "T1", "input_id": "in-1",
              "url": "https://example.org/yearbook"}
    run = _inside(build, capsys, tmp_path / "public", ops + [
        _set("/sources/0", public), _cut("/sources/1"),
        _set("/meta/outside_case_approvals/-", {"source_id": "src-case"})])
    assert run.code == 0 and _holding(run.out, "20%") == [position], run.err
    assert _holding(run.out, OUTSIDE_LABEL) == [], run.err
    # a number shown through deck text earns the label on every slide that draws it: an option's name on the options
    # matrices that list the option, a section title on the agenda, on its divider and in its slides' tracker, the
    # kicker on the cover and the end slide, the footer on every slide that carries one, the title on the cover, a
    # question on its divider, the answer or a row on the executive summary, and a source line or a footnote
    cut = "the {limit_cut} cut"
    narrow = [_cut("/slides/7/body/" + at) for at in ("options/0", "cells/0/0", "cells/1/0", "overall/0")]
    # so does one shown only in the label a note prints, here the label of a number that such a label shows in turn,
    # and one shown in the name of a source that the executive summary lists
    labels = [CALC[0], _set("/data_points/-", {**CALC[1]["value"], "label": "Cash kept, not the {lease_gap}"}),
              _set("/data_points/-", {**GAP, "label": "Price gap before " + cut}),
              _set("/slides/8/body/text", "Leasing keeps {lease_saving} free"),
              _set("/sources/0/name", "Harbour Line case summary, before " + cut)]
    for name, patch, expected in (
            ("deck-text", [_set("/registers/options/0/name", "Refit before " + cut),
                           _set("/sections/1/title", "The risks of " + cut),
                           _set("/meta/kicker", "Fleet renewal for " + cut)], [1, 3, 5, 8, 9, 10, 11, 14, 16]),
            ("footer", [_set("/meta/footer", "Harbour Line case, with " + cut)], list(range(2, 16))),
            ("places", [_set("/meta/title", "Harbour Line before " + cut),
                        _set("/storyline/exec_rows/1/text", "A short lease ends before " + cut),
                        _set("/storyline/questions/1/text", "What could go wrong before " + cut + "?"),
                        _set("/slides/5/source", "Source: Harbour Line case, before " + cut)], [1, 2, 8, 11]),
            ("answer", [_set("/storyline/answer", "Lease two ferries now, then decide on a purchase before " + cut),
                        _set("/slides/5/footnotes", ["The season ends before " + cut]),
                        _set("/registers/options/0/name", "Refit before " + cut), *narrow], [2, 5, 11]),
            ("labels", labels, [2, 15])):
        run = _inside(build, capsys, tmp_path / name, WEB + patch)
        assert run.code == 0, (name, run.err)
        assert _holding(run.out, "20%") == _holding(run.out, OUTSIDE_LABEL) == expected, name
    # a number calculated from the web number rests on outside data too, here two steps away and listed after a case
    # point, so its own slide earns the label (grade.on_web walks every input of derived_from)
    chain = ops + [
        {"op": "add", "path": "/sources/-", "value": {"id": "src-calc", "kind": "derived", "name": "Calculations"}},
        {"op": "add", "path": "/data_points/-", "value": {
            "id": "cut_margin", "label": "Fuel cut beyond the cut in the emission limit", "value": 15, "unit": "%",
            "decimals": 0, "period": "2030", "source_id": "src-calc", "calc": "fuel_cut - limit_cut",
            "derived_from": ["fuel_cut", "limit_cut"]}},
        {"op": "add", "path": "/data_points/-", "value": {
            "id": "margin_third", "label": "A third of that margin", "value": 5, "unit": "%",
            "decimals": 0, "period": "2030", "source_id": "src-calc", "calc": "cut_margin / 3",
            "derived_from": ["cut_margin"]}},
        {"op": "replace", "path": "/slides/8/body/text",
         "value": "Leasing covers the first {margin_third} of the cut"},
        _set("/storyline/exec_rows/1/text", "A short lease leaves {margin_third} to find")]
    out = tmp_path / "chain" / "harbour.pptx"
    run = _build(_patched(tmp_path / "chain-deck", chain), "--out", out)
    assert run.returncode == 0, run.stderr
    [lease] = _titled(out, _shown_title(8))
    assert "Leasing covers the first 5% of the cut" in _slide_texts(out)[lease - 1]
    assert _holding(out, OUTSIDE_LABEL) == sorted([2, position, lease])
    # the executive summary, which shows that number, names the web source it carries the label for
    assert _at(Presentation(str(out)).slides[1], SOURCE_BOX) == [
        "Source: Harbour Line case summary; Calculations; Harbour authority emission notice"]
    # on_web visits each point once, so calculations that name each other end; it follows derived_from whatever the
    # point's own source; and only a web source is outside the case
    def point(source: str, *inputs: str) -> dict:
        return {"source_id": source, "derived_from": list(inputs)}

    def too_long(signum, frame):
        raise TimeoutError("on_web does not end on points that name each other")
    spec = SimpleNamespace(
        sources={kind: {"id": kind, "kind": kind} for kind in ("case", "user_provided", "web", "derived")},
        points={"notice": point("web"), "own": point("user_provided"), "case_a": point("derived", "case_b"),
                "case_b": point("derived", "case_a"), "web_a": point("derived", "web_b"),
                "web_b": point("derived", "web_a", "notice"), "adjusted": point("case", "notice")})
    before = signal.signal(signal.SIGALRM, too_long)
    signal.alarm(10)
    try:
        found = {ref: on_web(spec, ref) for ref in (*spec.points, "nobody")}
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)
    assert found == {"notice": True, "own": False, "case_a": False, "case_b": False, "web_a": True, "web_b": True,
                     "adjusted": True, "nobody": False}


def test_default_out_uses_output_dir_env(tmp_path):
    spec_dir = _base_copy(tmp_path / "harbour-line")
    output_dir = tmp_path / "output-dir"
    # a SOURCE_DATE_EPOCH that no ZIP file can hold, which some shells export, stops no build
    run = _build(spec_dir, env={"OUTPUT_DIR": str(output_dir), "SOURCE_DATE_EPOCH": "0"})
    assert run.returncode == 0, run.stderr
    assert sorted(p.name for p in output_dir.iterdir()) == ["answers.md", "harbour-line-sources.xlsx",
                                                            "harbour-line.pptx", "storyline.md"]
    assert _summary(run)["pptx"] == str(output_dir / "harbour-line.pptx")
    single = _patched(tmp_path / "single-file", [])
    run = _build(single / "deck.json", env={"OUTPUT_DIR": str(output_dir)})
    assert run.returncode == 0, run.stderr
    # the two decks have the same storyline and answers, so nothing is lost and nothing is kept
    assert sorted(p.name for p in output_dir.iterdir()) == ["answers.md", "harbour-line-sources.xlsx",
                                                            "harbour-line.pptx", "single-file-sources.xlsx",
                                                            "single-file.pptx", "storyline.md"]
    here = tmp_path / "cwd"
    here.mkdir()
    run = _build(spec_dir, cwd=here)
    assert run.returncode == 0, run.stderr
    assert sorted(p.name for p in here.iterdir()) == ["answers.md", "harbour-line-sources.xlsx", "harbour-line.pptx",
                                                      "storyline.md"]
    _check_nothing_of_the_users_is_lost(tmp_path / "users")
    # a spec named by a relative path, . inside its folder or deck.json beside it, takes the name of the folder that
    # path names as its slug, never an empty one that would write a hidden .pptx
    run = _build(".", cwd=spec_dir)
    assert run.returncode == 0, run.stderr
    assert sorted(name for name in os.listdir(spec_dir) if name.endswith(".pptx")) == ["harbour-line.pptx"]
    relative = tmp_path / "relative"
    run = _build("deck.json", cwd=single, env={"OUTPUT_DIR": str(relative)})
    assert run.returncode == 0, run.stderr
    assert sorted(p.name for p in relative.iterdir()) == ["answers.md", "single-file-sources.xlsx", "single-file.pptx",
                                                          "storyline.md"]
    assert _summary(run)["pptx"] == str(relative / "single-file.pptx")


def test_last_stdout_line_is_json_summary(tmp_path, monkeypatch, capsys):
    spec_dir = _base_copy(tmp_path / "harbour-line")
    out = tmp_path / "out" / "harbour.pptx"
    run = _build(spec_dir, "--out", out)
    assert run.returncode == 0, run.stderr
    assert len(run.stdout.splitlines()) == 1, run.stdout
    summary = _summary(run)
    assert summary["ok"] is True and summary["draft"] is False and summary["error"] is None
    assert summary["pptx"] == str(out) and out.is_file()
    assert summary["slides"] == 16 and summary["fails"] == 0 and summary["fit_blocking"] == 0
    # an input error exits 2, writes no deck and still ends stdout with the summary, its error set: an unknown theme
    # from --theme or from meta.theme, a spec that cannot be read, an --out that is not a .pptx, and a command line
    # argparse rejects
    themed = _patched(tmp_path / "themed", [{"op": "replace", "path": "/meta/theme", "value": "nosuch"}])
    bad = tmp_path / "bad" / "harbour.pptx"
    cases = [((spec_dir, "--theme", "nosuch", "--out", bad), "nosuch"),
             ((themed, "--out", bad), "nosuch"),
             ((tmp_path / "missing", "--out", bad), "missing"),
             ((spec_dir, "--out", bad.with_suffix(".ppt")), "--out"),
             ((), "spec")]
    for args, named in cases:
        run = _build(*args)
        assert run.returncode == 2, (args, run.stderr)
        summary = _summary(run)
        assert summary["ok"] is False and summary["draft"] is False and summary["pptx"] is None, (args, summary)
        assert summary["error"] and named in summary["error"], (args, summary)
        assert not bad.parent.exists(), args
    assert sorted(p.name for p in out.parent.iterdir()) == ["answers.md", "harbour-sources.xlsx", "harbour.pptx",
                                                           "storyline.md"]
    # a package that is not there, as when another Python runs the script, is an input error too, never a traceback
    bare = subprocess.run([sys.executable, "-I", "-S", str(BUILD_PY), str(spec_dir), "--out", str(bad)],
                          capture_output=True, text=True, timeout=60)
    assert bare.returncode == 2 and "Traceback" not in bare.stderr, bare.stderr
    assert "the package pptx does not import; run check_env.py" in _summary(bare)["error"]
    # --help prints the usage on stdout and exits 0
    run = _build("--help")
    assert run.returncode == 0, run.stderr
    assert run.stdout.startswith("usage: build.py"), run.stdout
    # the files of a build move out together, the deck last, or not at all: when one is in the way, every file that
    # stood there stays as it was, a first build leaves none, and the error names the one that could not be written,
    # in a folder whose name holds the deck's, as a staging folder's does, too
    build = _build_module(monkeypatch)
    earlier, replace, changed = _contents(out.parent), os.replace, [_set("/meta/title", "Harbour Line, a second look")]
    fresh = tmp_path / "my.harbour.files" / out.name
    fresh.parent.mkdir()
    for name, deck in [(name, out) for name in sorted(earlier)] + [("storyline.md", fresh), (None, out)]:
        moved, before = [], _contents(deck.parent)

        def locked(source, target):
            if name and deck.with_name(name) in (Path(source), Path(target)):
                raise PermissionError(1, "Operation not permitted", str(source), None, str(target))
            replace(source, target)
            moved.append(Path(target))
        with monkeypatch.context() as patched:
            patched.setattr(os, "replace", locked)
            run = _inside(build, capsys, tmp_path / ("locked-%s-%d" % (name, len(before))), changed, deck)
        if name:
            assert run.code == 2 and _contents(deck.parent) == before, name
            assert run.summary["error"] == "build.py: cannot write %s: Operation not permitted" % deck.with_name(name)
    assert run.code == 0 and moved[-1] == out
    after = _contents(out.parent)
    kept = {name: "%s.kept-1%s" % (Path(name).stem, Path(name).suffix) for name in earlier}  # another spec wrote them
    assert {name: after[place] for name, place in kept.items()} == earlier
    assert set(after) == {*earlier, *kept.values()} and all(after[name] != earlier[name] for name in earlier)
    # a move that is stopped, as by SIGTERM or Ctrl-C, puts every earlier file back too, here at the last file, the deck
    earlier = _contents(out.parent)
    for stop in (SystemExit(143), KeyboardInterrupt()):
        stopped = []

        def interrupted(source, target):
            if Path(target) == out and not stopped:
                stopped.append(source)
                raise stop
            replace(source, target)
        with monkeypatch.context() as patched, pytest.raises(type(stop)):
            patched.setattr(os, "replace", interrupted)
            _inside(build, capsys, tmp_path / type(stop).__name__, [_set("/meta/title", "A third look")], out)
        assert stopped and _contents(out.parent) == earlier, stop
    # a file that cannot be written while it is still staged is named by the deck's own name, for a relative --out too
    def unwritable(result, spec):
        raise PermissionError(13, "Permission denied", str(result.pptx.with_name("storyline.md")))
    with monkeypatch.context() as patched:
        patched.chdir(tmp_path)
        patched.setattr(build, "POST_BUILD_HOOKS", (unwritable,))
        run = _inside(build, capsys, tmp_path / "staged", [], Path("relative") / out.name)
    assert run.code == 2 and run.summary["error"] == "build.py: cannot write %s: Permission denied" % run.out
    # a folder where the deck should go, a link that leads back to itself, and a folder that cannot be written to
    blocked = tmp_path / "blocked" / "harbour.pptx"
    blocked.mkdir(parents=True)
    run = _inside(build, capsys, tmp_path / "folder", [], blocked)
    assert run.code == 2 and run.summary["error"] == "build.py: cannot write %s: Is a directory" % blocked
    assert [path.name for path in blocked.parent.iterdir()] == ["harbour.pptx"] and blocked.is_dir()
    loop = tmp_path / "loop"
    loop.symlink_to(tmp_path / "loop-back")
    loop.with_name("loop-back").symlink_to(loop)
    run = _inside(build, capsys, tmp_path / "looped", [], loop / out.name)
    assert run.code == 2 and run.summary["error"] == "build.py: cannot write %s: File exists" % loop
    if os.geteuid() != 0:  # root writes anywhere
        blocked.parent.chmod(0o555)
        run = _inside(build, capsys, tmp_path / "read-only", [], blocked.with_name("other.pptx"))
        blocked.parent.chmod(0o755)
        assert run.code == 2 and run.summary["error"] == "build.py: cannot write %s: Permission denied" % run.out
        # moves are not undone by guesswork: with a staging folder that may not be searched, no file is deleted
        staging = tmp_path / "unsearchable"
        staging.mkdir()
        before = _contents(out.parent)
        staging.chmod(0)
        with pytest.raises(PermissionError):
            build._move_back([out.name], staging, {}, out.parent)
        staging.chmod(0o755)
        assert out.name in before and _contents(out.parent) == before
        # a link into a locked folder is not replaced; one at the draft's name does not stop the final deck
        vault, linked = tmp_path / "vault", tmp_path / "linked" / "harbour.pptx"
        draft = tmp_path / "linked-draft" / "harbour.DRAFT.pptx"
        for link in (vault / "old.pptx", linked, draft):
            link.parent.mkdir()
        linked.symlink_to(vault / "old.pptx")
        draft.symlink_to(vault / "old.pptx")
        vault.chmod(0)
        run = _inside(build, capsys, tmp_path / "onto-link", [], linked)
        beside = _inside(build, capsys, tmp_path / "beside-link", [], draft.with_name("harbour.pptx"))
        vault.chmod(0o755)
        assert run.code == 2 and run.summary["error"] == "build.py: cannot write %s: Permission denied" % linked
        assert [path.name for path in linked.parent.iterdir()] == ["harbour.pptx"] and linked.is_symlink()
        assert beside.code == 0 and beside.summary["pptx"] == str(beside.out), beside.err
        assert "build.py: %s is the draft of an earlier run" % draft in beside.err, beside.err
    # a spec folder that cannot hold the cache, read-only or with a file in the cache's place: the error names what
    # could not be written, no slide is blamed for it, and no deck is left
    for name, spoil, unwritten in (
            ("read-only-spec", lambda folder: folder.chmod(0o555), ".ucd-cache: Permission denied"),
            ("cache-file", lambda folder: (folder / ".ucd-cache").touch(), ".ucd-cache/icons: Not a directory")):
        if name == "read-only-spec" and os.geteuid() == 0:
            continue
        uncached, kept = _patched(tmp_path / name, []), tmp_path / (name + "-out")
        spoil(uncached)
        run = _build(uncached, "--out", kept / "harbour.pptx")
        uncached.chmod(0o755)
        assert run.returncode == 2 and list(kept.iterdir()) == [], (name, run.stderr)
        assert _summary(run)["error"] == "build.py: cannot write %s/%s" % (uncached, unwritten)
        assert "FAIL" not in run.stderr and "Traceback" not in run.stderr, run.stderr
    # a bug that stops the draft too: exit 1, the traceback on stderr and the summary still the last line; one that
    # stops only the final compile, after the slides are drawn, leaves the draft
    def broken(result, spec):
        raise RuntimeError("no hook")
    with monkeypatch.context() as patched:
        patched.setattr(build, "POST_BUILD_HOOKS", (broken,))
        run = _inside(build, capsys, tmp_path / "hook", [])
        assert run.code == 1 and run.draft.is_file() and run.summary["error"] == "RuntimeError: no hook"
        assert "FAIL BUILD RuntimeError: no hook" in run.err and "Traceback" in run.err
        patched.setattr(build, "compile_deck", lambda *args, **kwargs: broken(None, None))
        run = _inside(build, capsys, tmp_path / "crash", [])
    assert run.code == 1 and list(run.out.parent.iterdir()) == [] and "Traceback" in run.err
    assert run.summary["error"] == "build.py crashed: RuntimeError: no hook" and run.summary["ok"] is False
    # half of a surrogate pair, U+FFFE and U+FFFF, which no XML file can hold, are left out of what is written
    title = json.loads((BASE / "slides" / "02.json").read_text(encoding="utf-8"))["title"]
    odd = [_set("/meta/title", "Harbour Line" + chr(0xD83D)), _set("/slides/0/id", "choice-" + chr(0xD83D)),
           _set("/slides/1/title", title + chr(0xDE00)), _set("/slides/1/source", "Source: case" + chr(0xFFFF)),
           _set("/slides/1/body/rows/2/2/text", "Term" + chr(0xFFFE) + " ends first"),
           _set("/storyline/questions/0/text", "Which" + chr(0xD83D) + " option?"), _cut("/sections/0/question")]
    out = tmp_path / "odd" / "harbour.pptx"
    run = _build(_patched(tmp_path / "odd-deck", odd), "--out", out)
    assert run.returncode == 0 and _summary(run)["ok"] is True, run.stderr
    slide = Presentation(str(out)).slides[5]
    assert _at(slide, TITLE_BOX) == [_shown_title(1)] and _at(slide, SOURCE_BOX) == ["Source: case"]
    assert "Term ends first" in _slide_texts(out)[5]
    answers = out.with_name("answers.md").read_text(encoding="utf-8")
    assert "## 1. Which option?" in answers and "Slides: choice-, choice-refit, " in answers
    # a run stopped by SIGTERM, as by a tool's time limit, takes its staging folder with it and says so
    out = tmp_path / "stopped" / "harbour.pptx"
    child = subprocess.Popen([sys.executable, "-I", str(BUILD_PY), str(spec_dir), "--out", str(out)],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    while child.poll() is None and not list(out.parent.glob(".harbour.pptx.*")):
        time.sleep(0.002)
    child.terminate()
    told, _ = child.communicate(timeout=60)
    assert child.returncode == 143 and list(out.parent.iterdir()) == []
    assert json.loads(told.splitlines()[-1])["error"] == "build.py was stopped before it finished"


def test_placeholder_slide_gets_sticker(tmp_path):
    from ucd.compile.compiler import compile_deck
    from ucd.draw.theme import load_theme
    from ucd.spec.load import load_spec
    cell = {"kind": "bold", "point": {"placeholder": True, "label": "Passengers carried"}}
    ops = [{"op": "replace", "path": "/slides/6/body/rows/2/1", "value": cell}]
    out = tmp_path / "out" / "harbour.pptx"
    run = _build(_patched(tmp_path / "harbour-line", ops), "--out", out)
    assert run.returncode == 0, run.stderr
    texts = _slide_texts(out)
    [position] = _titled(out, _shown_title(6))
    assert "[Passengers carried]" in texts[position - 1]
    assert [k for k, text in enumerate(texts, start=1) if DATA_STICKER in text] == [position]
    # a slide that shows a web number too carries both tags, side by side, each in the fill of its role; in a deck that
    # is no case deck, a web number earns none
    both = _patched(tmp_path / "both", ops + WEB + [_set("/slides/6/footnotes", ["Limits fall by {limit_cut}"])])
    run = _build(both, "--out", out)
    assert run.returncode == 0, run.stderr
    [data, outside] = [shape for text in (DATA_STICKER, OUTSIDE_LABEL)
                       for shape in Presentation(str(out)).slides[position - 1].shapes
                       if shape.has_text_frame and shape.text_frame.text == text]
    assert data.top == outside.top and 0 < Emu(outside.left - data.left - data.width).inches < 0.3
    theme = load_theme("jc")
    assert [shape.fill.fore_color.rgb for shape in (data, outside)] == [theme.rgb("caution"), theme.rgb("ghost")]
    spec = load_spec(_patched(tmp_path / "strategy", WEB + [
        _set("/meta/mode", "strategy"), _set("/slides/6/footnotes", ["Limits fall by {limit_cut}"])]))
    compile_deck(spec, theme, out, tmp_path / "cache", draft=False)
    assert _holding(out, "20%") == [position] and _holding(out, OUTSIDE_LABEL) == []
    # the guide's own placeholder builds as final in every kind that takes a point. Its name is written small where the
    # number would go, on as many lines as it needs, and the numbers beside it keep their size
    guide = (SKILL / "references" / "spec-guide.md").read_text(encoding="utf-8")
    gap = json.loads(next(row for row in guide.splitlines() if row.startswith('{"placeholder"')))
    for kind, path, name, sizes in (
            ("stat_rows", "items/1/point", "[%s]", {10, 30}), ("slope", "lines/0/from", "[%s]", {10, 11}),
            ("slope", "lines/0/to", "[%s]  Harbour Line", {10, 11}), ("waterfall", "steps/1/point", "[%s]", {10}),
            ("column_bar", "points/1", "[%s]", {10, 11}), ("table", "rows/0/2/point", None, set())):
        body = json.loads((SKILL / "scripts/ucd/components/examples" / (kind + ".json")).read_text(encoding="utf-8"))
        folder = tmp_path / (kind + path.replace("/", "-"))
        run = _build(_patched(folder / "harbour-line", [_set("/slides/6/layout", "full"), _set("/slides/6/body", body),
                                                        {
                                                            "op": "replace", "path": "/slides/6/body/" + path,
                                                            "value": gap}]), "--out", out)
        assert run.returncode == 0, (kind, path, run.stderr)
        slide = Presentation(str(out)).slides[position - 1]
        if name is not None:
            [box] = [shape for shape in slide.shapes if shape.has_text_frame
                     and shape.text_frame.text == name % gap["label"]]
            assert box.text_frame.paragraphs[0].runs[0].font.size.pt == 10, kind
            runs = [run for shape in slide.shapes if shape.has_text_frame
                    for paragraph in shape.text_frame.paragraphs for run in paragraph.runs]
            runs += [run for shape in slide.shapes if getattr(shape, "has_chart", False) and kind == "column_bar"
                     for run in [shape.chart.plots[0].series[0].points[0].data_label.text_frame.paragraphs[0].runs[0]]]
            assert sizes <= {run.font.size.pt for run in runs}, kind
        if kind in ("column_bar", "waterfall"):
            # over the middle of its own column's share of the plot: on the axis, or level with the running total
            [frame] = [shape for shape in slide.shapes if getattr(shape, "has_chart", False)]
            x, y, w, h = (float(frame.chart._chartSpace.xpath("c:chart/c:plotArea/c:layout/c:manualLayout/c:%s/@val"
                                                              % side)[0]) for side in "xywh")
            share = 48.5 / frame.chart.value_axis.maximum_scale if kind == "waterfall" else 0
            level = frame.top + frame.height * (y + h * (1 - share))
            assert Emu(int(abs(box.left + box.width / 2 - frame.left - frame.width * (x + w / 2)))).inches < NEAR, kind
            under = Emu(int(level - box.top - box.height / (2 if kind == "waterfall" else 1))).inches
            assert (abs(under) < NEAR) if kind == "waterfall" else (0 < under < 0.1), (kind, under)
    # a CAGR's arrow runs clear above a name taller than the columns beside it
    lease = {"data_ref": "lease_cost"}
    body = {"kind": "column_bar", "unit": "$M", "categories": ["Revenue", "Lease", "Yard", "Renewal"],
            "highlight": "Revenue", "cagr": {"from": "Lease", "to": "Renewal", "point": {"data_ref": "fuel_cut"}},
            "points": [{"data_ref": "rev_25"}, lease, dict(gap, label=LONG_TEXT), lease]}
    run = _build(_patched(tmp_path / "rising" / "harbour-line", [_set("/slides/6/layout", "full"),
                                                                 _set("/slides/6/body", body)]), "--out", out)
    assert run.returncode == 0, run.stderr


def test_build_never_writes_into_skill_folder(tmp_path):
    skill = tmp_path / "skill"
    shutil.copytree(SKILL, skill, ignore=shutil.ignore_patterns("__pycache__"))
    kept_inside = _base_copy(skill / "my-spec")
    before = sorted(path.relative_to(skill).as_posix() for path in skill.rglob("*"))
    out = tmp_path / "out" / "harbour.pptx"
    spec_dir, script = _base_copy(tmp_path / "harbour-line"), skill / "scripts" / "build.py"
    run = _build(spec_dir, "--out", out, script=script)
    assert run.returncode == 0, run.stderr
    assert out.is_file()
    # an output that would land there, by default from inside the folder or by name, is refused before any work
    for args, cwd in (((spec_dir,), skill), ((spec_dir, "--out", "../skill/scripts/deck.pptx"), out.parent)):
        run = _build(*args, cwd=cwd, script=script)
        assert run.returncode == 2 and "inside the skill folder" in _summary(run)["error"], (cwd, run.stderr)
        assert "--out" in _summary(run)["error"]
    # so is a spec kept there, since its cache would be written into it, wherever the deck goes
    run = _build(kept_inside, "--out", out, script=script)
    assert run.returncode == 2 and "keep the spec outside the skill folder" in _summary(run)["error"], run.stderr
    # on a disk that ignores case, as on macOS, the folder is the same however the output or the script spells it
    other_case = skill.with_name("SKILL")
    if other_case.exists():
        for folder, build_py in ((other_case, script), (skill, other_case / "scripts" / "build.py")):
            run = _build(spec_dir, "--out", folder / "x-out" / "deck.pptx", script=build_py)
            assert run.returncode == 2 and "inside the skill folder" in _summary(run)["error"], (folder, run.stderr)
    assert sorted(path.relative_to(skill).as_posix() for path in skill.rglob("*")) == before
