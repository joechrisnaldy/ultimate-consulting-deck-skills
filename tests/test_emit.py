"""The documents build.py writes beside a final deck, and its last stdout line: storyline.md lists every slide title in
deck order under its section's heading, the answer first; answers.md gives each question its bottom-line answer, the
exec row of its section, and the ids of the slides that support it; and the summary carries every key, counts the
fit warnings, ink failures, numbers read from images and declared literals, and lists the estimates, the slides that
carry allow_fit, the placeholders still open, the defaults applied at the checkpoints and the judged rules left at
fail."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BUILD_PY = REPO / "skills" / "ultimate-consulting-deck" / "scripts" / "build.py"
BASE = Path(__file__).resolve().parent / "fixtures" / "base-case"
SUMMARY_KEYS = {"ok", "draft", "pptx", "xlsx", "storyline", "answers", "slides", "fit_warnings", "allowed_fits",
                "wide_words", "ink_failures", "image_numbers", "estimates", "literals", "placeholders", "ghosts",
                "pictures", "dropped", "defaults_applied", "judged_fails", "pptx_mb"}
EN_DASH = chr(0x2013)
EM_DASH = chr(0x2014)
LONG_TEXT = ("Shore charging removes berth idling on every short crossing and lets the crew plan each turnaround "
             "around the tide, the timetable, the weather, the cargo and the passengers who board at the last "
             "minute from the town quay")  # 40 words, no numerals
SECTION_SLIDES = {"s1": ["choice-matrix", "choice-refit", "choice-verdict"],
                  "s2": ["risk-insurance", "risk-levers", "risk-standby"],
                  "s3": ["money-earnings", "money-electric", "money-lease"]}


def _document(ops: list) -> dict:
    import jsonpatch
    from ucd.spec.load import read_document
    return jsonpatch.apply_patch(read_document(BASE), ops)


def _spec(tmp_path: Path, ops: list, name: str = "deck"):
    """base-case with the JSON patch ops applied, written as a deck.json alone in its folder and loaded."""
    from ucd.spec.load import load_spec
    folder = tmp_path / name
    folder.mkdir()
    (folder / "deck.json").write_text(json.dumps(_document(ops)), encoding="utf-8")
    return load_spec(folder)


def _patched(folder: Path, ops: list) -> Path:
    """base-case with the ops applied, as a deck.json alone in folder beside base-case's inputs, for build.py."""
    folder.mkdir(parents=True)
    (folder / "deck.json").write_text(json.dumps(_document(ops)), encoding="utf-8")
    shutil.copytree(BASE / "inputs", folder / "inputs")
    return folder


def _build(*args) -> subprocess.CompletedProcess:
    """Run build.py as the skill runs it, with OUTPUT_DIR unset."""
    env = {key: value for key, value in os.environ.items() if key != "OUTPUT_DIR"}
    return subprocess.run([sys.executable, "-I", str(BUILD_PY), *map(str, args)], cwd=REPO, env=env,
                          capture_output=True, text=True, timeout=300)


def _last_line(run: subprocess.CompletedProcess) -> dict:
    lines = run.stdout.splitlines()
    assert lines, "no stdout; stderr: %s" % run.stderr
    return json.loads(lines[-1])


def _result(tmp_path: Path, spec, size: int = 1_250_000, draft: bool = False, warnings: tuple = ()):
    """A BuildResult for spec whose deck is a file of size bytes in its own folder, with the warnings reported."""
    from ucd.compile.compiler import BuildResult, plan
    from ucd.components.base import Ledger
    from ucd.draw.report import Report
    report = Report()
    for warning in warnings:
        report.add(warning)
    pptx = tmp_path / "out" / "deck.pptx"
    pptx.parent.mkdir(parents=True, exist_ok=True)
    pptx.write_bytes(b"\0" * size)
    return BuildResult(pptx=pptx, ledgers=tuple(Ledger() for _ in plan(spec)), report=report, draft=draft,
                       not_refound=frozenset())


def _shown(spec, text: str) -> str:
    from ucd.spec.numbers import render_text
    return render_text(text, spec.points).replace(EN_DASH, "-").replace(EM_DASH, "-")


def test_storyline_md_lists_every_title_in_order(tmp_path):
    from ucd.emit.storyline import storyline_md
    dashed = ("Three levers bring every high risk " + EN_DASH + " and " + EM_DASH
              + " down while the fleet earns {rev_25}")
    ops = [{"op": "replace", "path": "/slides/2/role", "value": "backup"},  # choice-verdict follows the end slide
           {"op": "remove", "path": "/slides/8/section"},  # money-lease is in no section
           {"op": "replace", "path": "/slides/4/title", "value": dashed},
           # a line break in a title, and half of a surrogate pair, which no UTF-8 file can hold
           {"op": "replace", "path": "/slides/3/title", "value": "Insurance costs more" + chr(0xD83D) + "\neach year"}]
    spec = _spec(tmp_path, ops)
    titles = {slide["id"]: _shown(spec, slide["title"]) for slide in spec.slides}
    titles["risk-insurance"] = "Insurance costs more each year"
    text = storyline_md(spec)
    lines = [line for line in text.splitlines() if line.strip()]
    expected = ["# Harbour Line fleet decision", _shown(spec, spec.deck["storyline"]["answer"]),
                "## The choice", "- " + titles["choice-matrix"], "- " + titles["choice-refit"],
                "## The risks", "- " + titles["risk-insurance"], "- " + titles["risk-levers"],
                "- " + titles["risk-standby"],
                "## The economics", "- " + titles["money-earnings"], "- " + titles["money-electric"],
                "## Other slides", "- " + titles["money-lease"],
                "## Backup", "- " + titles["choice-verdict"]]
    assert lines == expected, text
    # tokens are written as their values, and the dashes the user typed as hyphens
    assert "- Three levers bring every high risk - and - down while the fleet earns $48.5M" in lines
    assert "{" not in text and EN_DASH not in text and EM_DASH not in text
    assert "$3.2M" in titles["choice-matrix"] and "- " + titles["choice-matrix"] in lines
    # the base case: one line per content slide, every section a heading, nothing for the generated slides
    base = [line for line in storyline_md(_spec(tmp_path, [], name="base")).splitlines() if line.strip()]
    assert [line for line in base if line.startswith("## ")] == ["## The choice", "## The risks", "## The economics"]
    assert sum(1 for line in base if line.startswith("- ")) == 9
    # two sections that share a title each keep a heading of their own
    twins = _spec(tmp_path, [{"op": "replace", "path": "/sections/1/title", "value": "The choice"}], name="twins")
    assert [line for line in storyline_md(twins).splitlines() if line.startswith("## ")] == [
        "## The choice", "## The choice", "## The economics"]
    assert base[1] == _shown(spec, spec.deck["storyline"]["answer"])


def test_answers_md_names_bottom_line_per_question(tmp_path):
    from ucd.emit.answers import answers_md
    spec = _spec(tmp_path, [])
    storyline = spec.deck["storyline"]
    rows = {row.get("section"): _shown(spec, row["text"]) for row in storyline["exec_rows"]}
    parts = ["# Answers: Harbour Line fleet decision"]
    for k, question in enumerate(storyline["questions"], start=1):
        parts += ["## %d. %s" % (k, question["text"]), "Answer: " + rows[question["section"]],
                  "Slides: " + ", ".join(SECTION_SLIDES[question["section"]])]
    assert answers_md(spec) == "\n\n".join(parts) + "\n"
    assert "$3.2M" in rows["s1"] and "$12.0M" in rows["s1"]  # the answer's tokens are written as their values
    # a question maps to the section whose question field names it when its own section field is empty; a backup
    # slide in the section supports it too, after the content slides though the spec lists it first; a section with no
    # exec row has no answer yet; the Bottom line row never answers a question; and a token in a question is its value
    ops = [{"op": "remove", "path": "/storyline/questions/1/section"},
           {"op": "remove", "path": "/storyline/exec_rows/2"},
           {"op": "add", "path": "/slides/3", "value": {"id": "risk-extra", "role": "backup", "section": "s2",
                                                         "status": "filled", "title": "Spare risk detail"}},
           {"op": "replace", "path": "/storyline/questions/0/text", "value": "Is {rev_25} enough?" + chr(0xD83D)},
           {"op": "add", "path": "/storyline/questions/-", "value": {"id": "q4", "text": "Who runs the lease?"}}]
    text = answers_md(_spec(tmp_path, ops, name="edited"))
    blocks = text.split("\n## ")[1:]
    assert [block.splitlines()[0] for block in blocks] == [
        "1. Is $48.5M enough?", "2. " + storyline["questions"][1]["text"],
        "3. " + storyline["questions"][2]["text"], "4. Who runs the lease?"]
    assert "Answer: " + rows["s2"] in blocks[1]
    assert "Slides: risk-insurance, risk-levers, risk-standby, risk-extra" in blocks[1]
    assert "Answer: none yet; the executive summary has no row for section s3" in blocks[2]
    assert "Slides: " + ", ".join(SECTION_SLIDES["s3"]) in blocks[2]
    assert "Answer: none yet; the question names no section" in blocks[3] and "Slides: none" in blocks[3]
    bottom = _shown(spec, storyline["exec_rows"][-1]["text"])
    assert bottom not in text


def test_summary_has_every_key(tmp_path):
    # a real build: the last stdout line carries every key, and storyline.md and answers.md sit beside the deck
    from ucd.emit.answers import answers_md
    from ucd.emit.storyline import storyline_md
    from ucd.spec.load import load_spec
    spec_dir = tmp_path / "harbour-line"
    shutil.copytree(BASE, spec_dir, ignore=shutil.ignore_patterns(".ucd-cache"))
    out = tmp_path / "out" / "harbour.pptx"
    run = _build(spec_dir, "--out", out)
    assert run.returncode == 0, run.stderr
    summary = _last_line(run)
    assert set(summary) >= SUMMARY_KEYS, sorted(SUMMARY_KEYS - set(summary))
    assert sorted(p.name for p in out.parent.iterdir()) == ["answers.md", "harbour-sources.xlsx", "harbour.pptx",
                                                           "storyline.md"]
    assert summary["ok"] is True and summary["draft"] is False and summary["pptx"] == str(out)
    assert summary["xlsx"] == str(out.parent / "harbour-sources.xlsx")
    assert summary["storyline"] == str(out.parent / "storyline.md")
    assert summary["answers"] == str(out.parent / "answers.md")
    spec = load_spec(spec_dir)
    assert (out.parent / "storyline.md").read_text(encoding="utf-8") == storyline_md(spec)
    assert (out.parent / "answers.md").read_text(encoding="utf-8") == answers_md(spec)
    assert summary["slides"] == 16 and summary["pptx_mb"] == round(out.stat().st_size / 1_000_000, 2)
    assert summary["pptx_mb"] > 0
    assert (summary["fit_warnings"], summary["allowed_fits"], summary["ink_failures"]) == (0, [], 0)
    assert (summary["image_numbers"], summary["literals"], summary["placeholders"]) == (0, 0, [])
    assert (summary["ghosts"], summary["wide_words"]) == ([], 0)
    # a deck with one slide still a ghost builds, as the storyline needs, but it never passes for a finished one
    ghost = json.loads((spec_dir / "slides" / "02.json").read_text(encoding="utf-8"))
    (spec_dir / "slides" / "02.json").write_text(json.dumps({**ghost, "status": "ghost"}), encoding="utf-8")
    run = _build(spec_dir, "--out", out)
    assert run.returncode == 0 and _last_line(run)["ghosts"] == [ghost["id"]], run.stderr
    assert "1 slide is still a ghost: " + ghost["id"] in run.stderr
    shutil.copy(BASE / "slides" / "02.json", spec_dir / "slides" / "02.json")
    run = _build(spec_dir, "--out", out)
    assert run.returncode == 0, run.stderr
    assert summary["defaults_applied"] == summary["judged_fails"] == summary["estimates"] == []
    # called directly, summary gives exactly its keys: a draft's, with no workbook or documents beside it
    from ucd.checks.core import Finding
    from ucd.draw.report import BuildWarning
    from ucd.emit.summary import summary as make_summary
    cell = {"kind": "bold", "point": {"placeholder": True, "label": "Fares " + EN_DASH + " like {rev_25}"}}
    ops = [{"op": "replace", "path": "/slides/6/body/rows/2/1", "value": cell},
           {"op": "add", "path": "/data_points/0/excerpt_from", "value": "image"},
           {"op": "add", "path": "/data_points/1/excerpt_from", "value": "image"},
           {"op": "add", "path": "/data_points/2/excerpt_from", "value": "text"},
           {"op": "add", "path": "/data_points/3/estimate", "value": True},
           {"op": "replace", "path": "/data_points/3/label", "value": "Hull age " + EN_DASH + " oldest pair."},
           {"op": "add", "path": "/data_points/3/basis", "value": "a refit at {refit_cost}, built in the U.S."},
           {"op": "add", "path": "/data_points/5/estimate", "value": True},  # no slide shows it
           {"op": "replace", "path": "/data_points/5/label", "value": " "},
           {"op": "add", "path": "/data_points/6/estimate", "value": False},
           {"op": "replace", "path": "/slides/3/role", "value": "backup"},
           {"op": "replace", "path": "/slides/3/status", "value": "ghost"},
           {"op": "replace", "path": "/slides/3/body", "value": {"slots": {
               "left": {"kind": "band", "text": "Lease"},
               "right": {"kind": "picture", "path": "media/a.png", "alt": "Map " + EM_DASH + " cost {refit_cost}"}}}},
           {"op": "replace", "path": "/slides/1/status", "value": "ghost"},
           {"op": "add", "path": "/slides/0/literals", "value": [{"text": "two ferries", "why": "a count"}]},
           {"op": "add", "path": "/slides/3/literals", "value": [{"text": "one", "why": "a count"},
                                                                 {"text": "two", "why": "a count"}]},
           # a name that holds a number counts as declared too
           {"op": "add", "path": "/meta/names", "value": [
               "Pier 9", "Harbour Line", {"text": "3M", "why": "A company"}]},
           # recorded out of order, and one under an id that is no judged rule
           {"op": "replace", "path": "/qa/judged", "value": {
               "V-02-JUDGED": {"verdict": "fail", "note": "Slide 5 mixes route " + EM_DASH + " and company profit"},
               "G-01": {"verdict": "pass", "note": "Held"}, "Z-01": {"verdict": "fail", "note": "No such rule"},
               "G-05": {"verdict": "n/a", "note": "The deck has no charts"},
               "B-01": {"verdict": "fail", "note": "Slide 9 keeps its point in the body"}}}]
    edited = _spec(tmp_path, ops)
    warnings = (BuildWarning("fit", 9, "row", "Lever", 12), BuildWarning("title_lines", 5, "title", "Leasing"),
                BuildWarning("fit", 10, "row", "Lever", 30), BuildWarning("word_too_wide", 9, "cell", "Recommendation"))
    result = _result(tmp_path, edited, size=1_250_000, draft=True, warnings=warnings)
    (result.pptx.parent / "unrelated.md").write_text("not ours", encoding="utf-8")

    def finding(rule: str, level: str) -> Finding:
        return Finding(rule=rule, level=level, slide="choice-matrix", pointer="/", message="m", fix="f")
    audits = {"ink": (finding("N-01", "fail"), finding("U-P1", "fail"), finding("N-01", "warn")),
              "layout": (finding("L-FIT", "fail"),)}
    found = make_summary(result, edited, audits, None)
    assert set(found) == SUMMARY_KEYS
    assert found["ok"] is False and found["draft"] is True and found["pptx"] == str(result.pptx)
    assert (found["xlsx"], found["storyline"], found["answers"]) == (None, None, None)
    assert found["slides"] == 16 and found["fit_warnings"] == 2 and found["ink_failures"] == 2
    assert found["image_numbers"] == 2 and found["literals"] == 5 and found["pptx_mb"] == 1.25
    assert found["wide_words"] == 1 and found["ghosts"] == [edited.slides[1]["id"], edited.slides[3]["id"]]
    assert found["placeholders"] == [{"slide": "money-earnings", "label": "Fares - like $48.5M"}]
    assert found["pictures"] == [{"slide": edited.slides[3]["id"], "alt": "Map - cost $12.0M"}]
    # an estimate reads as its note prints it: tokens as values, a dash as a hyphen, no closing full stop but an
    # abbreviation's, and its id for a blank label. All of the spec's are listed, as the numbers read from images are
    assert found["estimates"] == [{"label": "Hull age - oldest pair", "basis": "a refit at $12.0M, built in the U.S."},
                                  {"label": "refit_life", "basis": ""}]
    assert found["allowed_fits"] == [] and found["defaults_applied"] == []
    assert found["judged_fails"] == [{"rule": "B-01", "note": "Slide 9 keeps its point in the body"},
                                     {"rule": "V-02-JUDGED", "note": "Slide 5 mixes route - and company profit"}]
    json.dumps(found)  # the summary line is JSON
    # a final deck names the workbook it is given and the documents beside it, answers.md only in case mode
    final = _result(tmp_path, edited, size=2_000_000)
    (final.pptx.parent / "storyline.md").write_text("titles", encoding="utf-8")
    (final.pptx.parent / "answers.md").write_text("answers", encoding="utf-8")
    workbook = final.pptx.with_name("deck-sources.xlsx")
    found = make_summary(final, edited, {}, workbook)
    assert found["ok"] is True and found["draft"] is False and found["xlsx"] == str(workbook)
    assert found["storyline"] == str(final.pptx.parent / "storyline.md")
    assert found["answers"] == str(final.pptx.parent / "answers.md")
    assert found["ink_failures"] == 0 and found["fit_warnings"] == 0 and found["pptx_mb"] == 2.0
    strategy = _spec(tmp_path, ops + [{"op": "replace", "path": "/meta/mode", "value": "strategy"}], name="strategy")
    found = make_summary(final, strategy, {}, workbook)
    # a verdict of fail is told in every mode
    assert found["answers"] is None and [entry["rule"] for entry in found["judged_fails"]] == ["B-01", "V-02-JUDGED"]


def test_summary_lists_defaults_applied(tmp_path):
    from ucd.emit.summary import summary
    base = _spec(tmp_path, [], name="base")
    assert summary(_result(tmp_path, base), base, {}, None)["defaults_applied"] == []
    ops = [{"op": "replace", "path": "/qa/checkpoints/cp3", "value": {"default_id": "D-storyline-order"}},
           {"op": "replace", "path": "/qa/checkpoints/cp1", "value": {"default_id": "D-mode-case,  D-length,"}},
           {"op": "replace", "path": "/qa/checkpoints/cp2", "value": {"default_id": "  "}}]
    spec = _spec(tmp_path, ops)
    found = summary(_result(tmp_path, spec), spec, {}, None)
    # in checkpoint order, each id of a checkpoint that took several on its own, and a blank default id is no default
    assert found["defaults_applied"] == ["D-mode-case", "D-length", "D-storyline-order"]


def test_summary_lists_allowed_fits(tmp_path):
    from ucd.emit.summary import summary
    ops = [{"op": "add", "path": "/slides/4/allow_fit", "value": {"reason": "Reference list"}}]
    spec = _spec(tmp_path, ops)
    assert summary(_result(tmp_path, spec), spec, {}, None)["allowed_fits"] == [
        {"slide": "risk-levers", "reason": "Reference list"}]
    # a blank reason allows nothing, so it is not listed; listed slides follow deck order, a dash in a reason a hyphen
    more = ops + [{"op": "add", "path": "/slides/0/allow_fit", "value": {"reason": "   "}},
                  {"op": "add", "path": "/slides/8/allow_fit", "value": {"reason": "Long " + EM_DASH + " list"}},
                  {"op": "replace", "path": "/slides/8/role", "value": "backup"},
                  {"op": "add", "path": "/slides/6/allow_fit", "value": {"reason": "Table"}}]
    spec = _spec(tmp_path, more, name="more")
    assert summary(_result(tmp_path, spec), spec, {}, None)["allowed_fits"] == [
        {"slide": "risk-levers", "reason": "Reference list"}, {"slide": "money-earnings", "reason": "Table"},
        {"slide": "money-lease", "reason": "Long - list"}]
    # build.py's last line lists them on a deck that overflows a slide that allows it
    rows = [[{"kind": "bold", "text": "Lever"}, {"kind": "txt", "text": LONG_TEXT}] for _ in range(9)]
    overflow = ops + [{"op": "replace", "path": "/slides/4/body/rows", "value": rows}]
    out = tmp_path / "out" / "harbour.pptx"
    run = _build(_patched(tmp_path / "crowded-allowed", overflow), "--out", out)
    assert run.returncode == 0, run.stderr
    found = _last_line(run)
    assert found["ok"] is True and found["fit_warnings"] >= 1
    assert found["allowed_fits"] == [{"slide": "risk-levers", "reason": "Reference list"}]
