"""The helper scripts: new_spec.py writes a case scaffold check.py passes, of at most as many questions as a final deck
can hold, and never touches a folder that exists; spec_help.py prints each body kind's schema and a valid example; and
spec_edit.py changes one field of a spec file through a temp file, loses no edit made at the same time, and reports
what check.py says of the slide."""
import json
import os
import shutil
import stat
import subprocess
import sys
import threading
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "ultimate-consulting-deck"
SCRIPTS = SKILL / "scripts"
BASE = Path(__file__).resolve().parent / "fixtures" / "base-case"
INSERT = "[Insert "
BOTTOM_LINE = "Bottom line"
MOST_QUESTIONS = 9  # the most a final deck can hold
PARTS = {2: ["facts", "verdict"], 3: ["facts", "analysis", "verdict"],
         4: ["facts", "analysis", "implications", "verdict"]}


def _run(script: str, *args, scripts: Path = SCRIPTS, cwd: Path = REPO) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(scripts / script), *map(str, args)], cwd=cwd,
                          capture_output=True, text=True, timeout=120)


def _last_json(stdout: str) -> dict:
    lines = stdout.splitlines()
    assert lines, "no stdout"
    return json.loads(lines[-1])


def _refused(run: subprocess.CompletedProcess, *said: str) -> None:
    """The run was refused as a usage or input error: exit 2, each text of said in stderr, no traceback, and a last
    stdout line that is the JSON summary with ok false."""
    assert run.returncode == 2, (run.returncode, run.stderr)
    for text in said:
        assert text in run.stderr, run.stderr
    assert "Traceback" not in run.stderr, run.stderr
    summary = _last_json(run.stdout)
    assert summary["ok"] is False and all(text in summary["error"] for text in said), summary


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _tree(folder: Path) -> dict:
    """Every file under folder with its bytes, and every folder with None."""
    return {path.relative_to(folder).as_posix(): path.read_bytes() if path.is_file() else None
            for path in folder.rglob("*")}


def _skill_copy(folder: Path) -> Path:
    """A copy of the skill folder, as installed, so that a test can see whether a script run from it writes there."""
    skill = folder / "skill"
    shutil.copytree(SKILL, skill, ignore=shutil.ignore_patterns("__pycache__"))
    return skill


def _listing(folder: Path) -> list:
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))


def _as_written(document) -> str:
    """The text of a spec file as the scripts write it, which is the form a person edits."""
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def _edit(capsys, root: Path, slide_id: str | None, *args) -> tuple[int, str]:
    """Run spec_edit.py in this process; its exit code and stderr, once both its code and its summary are found to be
    those check.py gives for the slide, or for the whole deck when slide_id is None."""
    import check
    import spec_edit
    code = spec_edit.main([str(arg) for arg in args])
    said = capsys.readouterr()
    expected = check.main([str(root)] + ([] if slide_id is None else ["--slide", slide_id]))
    assert (code, _last_json(said.out)) == (expected, _last_json(capsys.readouterr().out)), (args, said.err)
    return code, said.err


def _scaffold(folder: Path, slug: str, questions: int, *options, scripts: Path = SCRIPTS) -> Path:
    run = _run("new_spec.py", "--mode", "case", "--slug", slug, "--questions", questions, "--dir", folder, *options,
               scripts=scripts)
    assert run.returncode == 0, run.stderr
    root = folder / slug
    summary = _last_json(run.stdout)
    assert summary["ok"] is True and Path(summary["spec"]) == root and summary["questions"] == questions, summary
    assert summary["slides"] == len(list((root / "slides").iterdir())), summary
    return root


def _prose(deck: dict, slides: list) -> list:
    """Every prose string the scaffold writes."""
    story = deck["storyline"]
    return [deck["meta"]["title"], story["answer"], *(q["text"] for q in story["questions"]),
            *(section["title"] for section in deck["sections"]),
            *(row[key] for row in story["exec_rows"] for key in ("label", "text")),
            *(slide[key] for slide in slides for key in ("title", "source"))]


def test_case_scaffold_passes_check(tmp_path):
    skill = _skill_copy(tmp_path)
    before = _listing(skill)
    made = {(MOST_QUESTIONS, 2): _scaffold(tmp_path, "2030_plan", MOST_QUESTIONS, "--slides-per-question", 2),
            (3, 3): _scaffold(tmp_path, "three", 3, scripts=skill / "scripts"),
            (1, 4): _scaffold(tmp_path, "four-1", 1, "--slides-per-question", 4)}
    assert _listing(skill) == before  # the scaffold goes in --dir, and nothing in the skill folder
    for (questions, count), root in made.items():
        run = _run("check.py", root)
        assert run.returncode == 0, run.stderr
        summary = _last_json(run.stdout)
        assert (summary["ok"], summary["fails"], summary["warns"], summary["crashed"]) == (True, 0, 0, []), run.stderr
        assert summary["rules_run"] > 0
        files = sorted((root / "slides").iterdir())
        assert [path.name for path in files] == ["%02d.json" % k for k in range(1, questions * count + 1)]
        assert sorted(path.name for path in root.iterdir()) == ["data.json", "deck.json", "slides"]
        deck, slides = _read(root / "deck.json"), [_read(path) for path in files]
        assert (root / "deck.json").read_text(encoding="utf-8") == _as_written(deck)
        numbers = range(1, questions + 1)
        sections = ["s%d" % n for n in numbers]
        assert [(s["id"], s["question"]) for s in deck["sections"]] == [("s%d" % n, "q%d" % n) for n in numbers]
        assert [(q["id"], q["kind"], q["section"]) for q in deck["storyline"]["questions"]] == [
            ("q%d" % n, "analysis", "s%d" % n) for n in numbers]
        rows = deck["storyline"]["exec_rows"]
        assert [row.get("section") for row in rows] == sections + [None]
        assert rows[-1]["label"] == BOTTOM_LINE and BOTTOM_LINE not in [row["label"] for row in rows[:-1]]
        assert [(s["section"], s["id"]) for s in slides] == [
            (section, "%s-%s" % (section, part)) for section in sections for part in PARTS[count]]
        assert {(s["role"], s["status"]) for s in slides} == {("content", "ghost")}
        for slide in slides:
            assert slide["title"].startswith(INSERT) and INSERT in slide["source"], slide
            assert 8 <= len(slide["title"].split()) <= 20 and not slide["title"].endswith("."), slide
        assert deck["storyline"]["answer"].startswith(INSERT)
        assert [text for text in _prose(deck, slides) if any(ch.isdigit() for ch in text)] == []
        assert [text for text in _prose(deck, slides) if INSERT not in text] == [BOTTOM_LINE]  # U-P2 looks for these
        # the lists and records the user's facts and the verdicts go in are there to add to
        assert deck["registers"] == {"options": [], "risks": [], "levers": []}
        assert deck["qa"] == {"judged": {}, "checkpoints": {}}
        assert _read(root / "data.json") == {"data_points": [], "sources": []}
    # the scaffold with the most questions builds a final deck
    run = _run("build.py", made[MOST_QUESTIONS, 2], "--out", tmp_path / "out" / "most.pptx")
    built = _last_json(run.stdout)
    assert run.returncode == 0 and built["draft"] is False and built["slides"] == 4 + 3 * MOST_QUESTIONS, run.stderr
    # the number of slides per question is 2 to 4, and there is at least one question and no more than fit
    for options in (("--questions", 3, "--slides-per-question", 5), ("--questions", 3, "--slides-per-question", 1),
                    ("--questions", 0), ("--questions", -1), ("--questions", MOST_QUESTIONS + 1)):
        run = _run("new_spec.py", "--mode", "case", "--slug", "bad", "--dir", tmp_path, *options)
        _refused(run, options[-2])
    assert "at most %d" % MOST_QUESTIONS in run.stderr
    # a slug names one folder inside --dir, never a path out of it
    for slug in ("../outside", "a/b", "..", "", "Harbour", "harbour line", "-x"):
        _refused(_run("new_spec.py", "--mode", "case", "--slug=" + slug, "--questions", 1, "--dir", tmp_path / "in"),
                 "--slug")
    assert sorted(path.name for path in tmp_path.iterdir()) == ["2030_plan", "four-1", "out", "skill", "three"]


def test_scaffold_refuses_existing_folder(tmp_path):
    root = tmp_path / "harbour"
    root.mkdir()
    (root / "notes.txt").write_text("keep me\n", encoding="utf-8")
    before = _tree(tmp_path)
    args = ("--mode", "case", "--slug", "harbour", "--questions", 3)
    _refused(_run("new_spec.py", *args, "--dir", tmp_path), str(root), "already exists")
    # --dir defaults to the current folder
    _refused(_run("new_spec.py", *args, cwd=tmp_path), "harbour", "already exists")
    # nothing is written into the skill folder, by any script that writes: --dir, --report, --out, --work and a spec
    # file there are refused, whether or not the folder they name exists
    skill = _skill_copy(tmp_path / "installed")
    installed, spec = _listing(skill), _scaffold(tmp_path / "spec", "harbour", 1)
    (tmp_path / "case.txt").write_text("Revenue was 48.5", encoding="utf-8")
    shutil.copy(BASE.parent / "extract" / "deck.pptx", tmp_path / "deck.pptx")
    for script, *command in (
            ("new_spec.py", *args, "--dir", skill), ("new_spec.py", *args, "--dir", skill / "new" / "place"),
            ("check.py", spec, "--report", skill / "report.json"),
            ("qa_render.py", tmp_path / "deck.pptx", "--out", skill / "qa"),
            ("extract.py", tmp_path / "case.txt", "--work", skill / "work"),
            ("spec_edit.py", skill / "templates" / "case" / "deck.json", "/slug", '"harbour"')):
        _refused(_run(script, *command, scripts=skill / "scripts"), "inside the skill folder")
    template = Path("templates") / "case" / "deck.json"
    linked = tmp_path / "linked"  # and so is a spec file outside it that is a link to one inside
    linked.mkdir()
    (linked / "deck.json").symlink_to(skill / template)
    _refused(_run("spec_edit.py", linked / "deck.json", "/slug", '"harbour"', scripts=skill / "scripts"),
             "inside the skill folder")
    assert _listing(skill) == installed
    assert (skill / template).read_bytes() == (SKILL / template).read_bytes()
    before = _tree(tmp_path)
    # a path the system refuses, to look at (a name too long for a folder) or to write (a --dir that is a file)
    long = "a" * 300
    _refused(_run("new_spec.py", "--mode", "case", "--slug", long, "--questions", 3, "--dir", tmp_path),
             "cannot write", long)
    _refused(_run("spec_edit.py", tmp_path / (long + ".json"), "/title", '"Harbour"'), "cannot change", long)
    _refused(_run("new_spec.py", *args, "--dir", root / "notes.txt"), "cannot write", str(root / "notes.txt"))
    assert _tree(tmp_path) == before


def test_spec_help_prints_valid_example(tmp_path):
    from ucd.spec.validate import assemble_schema, load_fragments, validate
    skill = _skill_copy(tmp_path)
    before = _listing(skill)
    listed = _run("spec_help.py", "--list", scripts=skill / "scripts")
    assert listed.returncode == 0, listed.stderr
    *kinds, last = listed.stdout.splitlines()
    fragments = load_fragments()
    assert kinds == sorted(fragments) and kinds, kinds
    assert json.loads(last) == {"ok": True, "kinds": len(kinds)}
    schema = assemble_schema(fragments)
    for kind in kinds:
        run = _run("spec_help.py", "--kind", kind, scripts=skill / "scripts")
        assert run.returncode == 0, run.stderr
        assert _last_json(run.stdout) == {"ok": True, "kind": kind}
        body, _ = run.stdout.rstrip("\n").rsplit("\n", 1)
        head, example = body.split("\nExample:\n")
        assert head.startswith("Schema:\n"), head
        fragment, end = json.JSONDecoder().raw_decode(head, len("Schema:\n"))
        assert fragment == fragments[kind], kind
        # the fragment only refers to a point's schema, so the output says what to write there, and only then
        points = [form for form in ({"data_ref": "<data point id>"}, {"placeholder": True, "label": "<text>"})
                  if json.dumps(form) in head[end:]]
        assert len(points) == (2 if "#/$defs/point" in json.dumps(fragment) else 0), kind
        assert [validate(form, {"$ref": "#/$defs/point", "$defs": schema["$defs"]}) for form in points] == [
            [] for _ in points], kind
        assert points or not head[end:].strip(), kind
        example = json.loads(example)
        shipped = skill / "scripts" / "ucd" / "components" / "examples" / (kind + ".json")
        assert example == _read(shipped) and example["kind"] == kind
        assert validate(example, {"$ref": "#/$defs/body_" + kind, "$defs": schema["$defs"]}) == [], kind
    _refused(_run("spec_help.py", "--kind", "pie", scripts=skill / "scripts"), "'pie'", *kinds)
    _refused(_run("spec_help.py", scripts=skill / "scripts"), "--kind", "--list")
    assert _listing(skill) == before


def test_spec_edit_changes_one_field_atomically(tmp_path, monkeypatch, capsys):
    import spec_edit
    from ucd.spec.load import read_document
    skill, root = _skill_copy(tmp_path), tmp_path / "harbour"
    listing = _listing(skill)
    shutil.copytree(BASE, root)
    # another slide fails the checks throughout, so the summary of one slide differs from the whole deck's
    other = root / "slides" / "02.json"
    other.write_text(json.dumps(dict(_read(other), title="Short")), encoding="utf-8")
    slide = root / "slides" / "01.json"
    slide.chmod(0o640)
    before, tree = _read(slide), _tree(root)
    title = "Leasing at {lease_cost} a year costs less than a \u20ac refit and keeps options open"
    run = _run("spec_edit.py", slide, "/title", json.dumps(title), scripts=skill / "scripts")
    assert run.returncode == 0, run.stderr
    assert _listing(skill) == listing  # no bytecode of check.py or the ucd package is left in the skill folder
    # the keys keep their order, and the file the form a person edits
    assert slide.read_text(encoding="utf-8") == _as_written(dict(before, title=title))
    assert stat.S_IMODE(slide.stat().st_mode) == 0o640
    after = _tree(root)
    assert after.keys() == tree.keys()  # no temp file is left
    assert [name for name in tree if after[name] != tree[name]] == ["slides/01.json"]
    # the summary is the one check.py --slide gives, and so is the exit code: a one-word title fails U-T1
    checked = _run("check.py", root, "--slide", before["id"])
    assert _last_json(run.stdout) == _last_json(checked.stdout) and run.stdout.count("\n") == 1
    run = _run("spec_edit.py", slide.name, "/title", '"Leasing"', cwd=slide.parent)
    checked = _run("check.py", root, "--slide", before["id"])
    assert run.returncode == checked.returncode == 1 and "FAIL U-T1 choice-matrix" in run.stderr
    assert _last_json(run.stdout) == _last_json(checked.stdout)
    # a field inside a list, a new key, an item added to the end of a list, and a file that is not one slide's
    for pointer, value in (("/body/cells/0/1/rating", '"Fair"'), ("/literals", "[]"),
                           ("/footnotes/-", '"A new note."')):
        assert _edit(capsys, root, before["id"], slide, pointer, value)[0] == 1
    body = json.loads(json.dumps(before["body"]))
    body["cells"][0][1]["rating"] = "Fair"
    assert _read(slide) == dict(before, title="Leasing", body=body, literals=[],
                                footnotes=before["footnotes"] + ["A new note."])
    _edit(capsys, root, before["id"], slide, "/footnotes/0", '"Another note."')  # an item that is there is replaced
    assert _read(slide)["footnotes"] == ["Another note.", *before["footnotes"][1:], "A new note."]
    # the slides of a section, and whether each is filled, are counted over the whole deck
    for pointer, value in (("/role", '"backup"'), ("/section", '"s2"'), ("/status", '"ghost"')):
        old = _read(slide)[pointer[1:]]
        assert "choice-refit" in _edit(capsys, root, None, slide, pointer, value)[1], pointer
        _edit(capsys, root, None, slide, pointer, json.dumps(old))
    run = _run("spec_edit.py", root / "deck.json", "/storyline/answer", '"Lease"')
    whole = _last_json(_run("check.py", root).stdout)
    assert _last_json(run.stdout) == whole and whole != _last_json(checked.stdout)
    assert _read(root / "deck.json")["storyline"]["answer"] == "Lease"
    # a number changes alone: every other line of data.json keeps its text, and the summary is the whole deck's
    data = _read(root / "data.json")
    data["data_points"][0]["value"] = 48.55
    (root / "data.json").write_text(_as_written(data), encoding="utf-8")
    _edit(capsys, root, None, root / "data.json", "/data_points/1/decimals", 2)
    data["data_points"][1]["decimals"] = 2
    assert (root / "data.json").read_text(encoding="utf-8") == _as_written(data)
    # a deck.json that holds its slides: the slide is the one the pointer goes through
    alone = tmp_path / "alone" / "deck.json"
    alone.parent.mkdir()
    alone.write_text(json.dumps(read_document(root)), encoding="utf-8")
    run = _run("spec_edit.py", alone, "/slides/0/title", json.dumps(title))
    assert run.returncode == 0, run.stderr
    assert _last_json(run.stdout) == _last_json(_run("check.py", alone.parent, "--slide", before["id"]).stdout)
    code, said = _edit(capsys, alone.parent, "risk-insurance", alone, "/slides/3/title", '"Short"')
    assert code == 1 and "FAIL U-T1 risk-insurance" in said
    assert "choice-refit" in _edit(capsys, alone.parent, None, alone, "/slides/3/section", '"s1"')[1]
    # a slide replaced whole can have another role, section or status, so the whole deck is checked
    first = read_document(alone.parent)["slides"][0]
    backup = json.dumps(dict(first, role="backup"))
    assert "choice-refit" in _edit(capsys, alone.parent, None, alone, "/slides/0", backup)[1]
    _edit(capsys, alone.parent, None, alone, "/slides/0", json.dumps(first))
    _edit(capsys, alone.parent, "renamed", alone, "/slides/0/id", '"renamed"')
    _edit(capsys, alone.parent, None, alone, "/slides", "[]")
    _assert_edits_made_together_both_land(slide, monkeypatch)
    # a change after which the spec cannot be loaded exits 2 like a refusal, but was made, and stderr says so
    code, said = _edit(capsys, root, None, other, "/id", json.dumps(before["id"]))
    assert code == 2 and "changed /id" in said and _read(other)["id"] == before["id"]
    # the file changes only by os.replace, from a complete temp file beside it: when that fails, nothing changed
    calls, tree = [], _tree(root)

    def refuse(source, target):
        calls.append((Path(source).parent, Path(target), _read(Path(source))["title"]))
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", refuse)
    assert spec_edit.main([str(slide), "/title", '"Buying"']) == 2
    assert calls == [(slide.resolve().parent, slide.resolve(), "Buying")]
    assert _tree(root) == tree
    said = capsys.readouterr()
    assert "No space left on device" in said.err and _last_json(said.out)["ok"] is False


def _assert_edits_made_together_both_land(slide: Path, monkeypatch) -> None:
    """An edit started while another is between its read and its write waits for it. Without a lock, as on Windows, the
    first sees that the file has changed under it, and is refused; neither edit is ever lost without a word."""
    import spec_edit
    real_copymode, others = shutil.copymode, []

    def meanwhile(source, target):
        real_copymode(source, target)
        if not others:
            others.append(threading.Thread(target=spec_edit.edit, args=(str(slide), "/source", '"The second"')))
            others[0].start()
            others[0].join(1)  # long enough for an edit that does not wait to be done

    monkeypatch.setattr(shutil, "copymode", meanwhile)
    before = _read(slide)
    spec_edit.edit(str(slide), "/kicker", '"The first"')
    others[0].join(30)
    others.clear()
    assert _read(slide) == dict(before, kicker="The first", source="The second")
    slide.write_text(_as_written(before), encoding="utf-8")
    with monkeypatch.context() as patched:
        patched.setattr(spec_edit, "fcntl", None)
        with pytest.raises(spec_edit.EditError, match="was changed while"):
            spec_edit.edit(str(slide), "/kicker", '"The first"')
    others[0].join(30)
    assert _read(slide) == dict(before, source="The second")
    monkeypatch.setattr(shutil, "copymode", real_copymode)


def test_spec_edit_rejects_bad_json_value_with_exit_2(tmp_path):
    root = tmp_path / "harbour"
    shutil.copytree(BASE, root)
    slide = root / "slides" / "01.json"
    (root / "notes.json").write_text("{}\n", encoding="utf-8")
    for name, text in (("10.json", '{"id": "x",}'), ("11.json", '{"id": "x", "body": {"kind": "a", "kind": "b"}}'),
                       ("12.json", '{"id": "x", "role": "content", "status": "ghost", "title": "a", "title": "b"}')):
        (root / "slides" / name).write_text(text, encoding="utf-8")
    elsewhere = tmp_path / "elsewhere" / "data.json"  # no deck.json beside it
    elsewhere.parent.mkdir()
    elsewhere.write_text('{"rows": [1]}\n', encoding="utf-8")
    before = _tree(tmp_path)
    # a bare word, a cut-off object, and numbers JSON has no form for
    for value in ("Leasing", '{"kind": ', "", "NaN", "-Infinity", "1e999"):
        _refused(_run("spec_edit.py", slide, "/title", "--", value), "is not a JSON value", "double quotes")
    # a pointer to a place the file does not have, or to the whole file
    for pointer, named in (("title", "/title"), ("", "/title"), ("/body/none/text", "/body/none"),
                           ("/footnotes/1", "/footnotes/1"), ("/footnotes/x", "/footnotes/x"),
                           ("/footnotes/-1", "/footnotes/-1"), ("/footnotes/00", "/footnotes/00"),
                           ("/footnotes/-/x", "/footnotes/-"), ("/title/text", "/title")):
        _refused(_run("spec_edit.py", slide, pointer, '"x"'), named)
    # text that no UTF-8 file can hold, and a call that leaves out an argument
    _refused(_run("spec_edit.py", slide, "/title", '"\\ud800"'), "cannot be written")
    _refused(_run("spec_edit.py", slide), "pointer")
    # a file that is not JSON, and one that writes a key twice, of which an edit could keep only the last
    _refused(_run("spec_edit.py", root / "slides" / "10.json", "/title", '"x"'), "10.json", "check.py")
    _refused(_run("spec_edit.py", root / "slides" / "11.json", "/title", '"x"'), "11.json", "'kind' twice")
    _refused(_run("spec_edit.py", root / "slides" / "12.json", "/title", '"x"'), "12.json", "'title' twice")
    # a file that is missing, or that is not part of a spec
    _refused(_run("spec_edit.py", root / "slides" / "99.json", "/title", '"x"'), "99.json")
    _refused(_run("spec_edit.py", root / "notes.json", "/title", '"x"'), "notes.json", "deck.json")
    _refused(_run("spec_edit.py", elsewhere, "/rows", "[]"), str(elsewhere), "deck.json")
    assert _tree(tmp_path) == before


def test_other_modes_exit_2_with_message(tmp_path):
    for mode in ("strategy", "deep", "restyle", "quick"):
        run = _run("new_spec.py", "--mode", mode, "--slug", "harbour", "--questions", 3, "--dir", tmp_path)
        _refused(run, mode, "arrives in a later version")
        # the mode is refused before anything only case mode needs is asked for
        _refused(_run("new_spec.py", "--mode", mode, "--slug", "harbour", "--dir", tmp_path),
                 "arrives in a later version")
    # a mode that will never arrive is not promised
    run = _run("new_spec.py", "--mode", "caes", "--slug", "harbour", "--questions", 3, "--dir", tmp_path)
    _refused(run, "'caes'")
    assert "later version" not in run.stderr
    _refused(_run("new_spec.py", "--mode", "case", "--slug", "harbour", "--dir", tmp_path), "--questions")
    assert list(tmp_path.iterdir()) == []
