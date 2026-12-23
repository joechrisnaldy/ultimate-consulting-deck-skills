"""The check engine and check.py: the schema runs first, crashes are reported, and the CLI summary, exit codes,
slide filter and rule list behave as documented."""
import errno
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CHECK_PY = REPO / "skills" / "ultimate-consulting-deck" / "scripts" / "check.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
BASE = FIXTURES / "base-case"
SUMMARY_KEYS = {"ok", "fails", "warns", "rules_run", "rules_skipped", "crashed", "report"}
COUNT_KEYS = ("fails", "warns", "rules_run", "rules_skipped", "crashed")
CRASH_FIX = ("This is a fault in the check, not in the deck. Report the rule id and this message, without attaching "
             "any case text.")
NO_PPTX_RUN = (
    "import runpy, sys\n"
    "for name in ('pptx', 'PIL', 'lxml', 'xlsxwriter'):\n"
    "    sys.modules[name] = None\n"
    "sys.argv = sys.argv[1:]\n"
    "try:\n"
    "    runpy.run_path(sys.argv[0], run_name='__main__')\n"
    "finally:\n"
    "    print('ucd loaded from %s' % getattr(sys.modules.get('ucd'), '__file__', None), file=sys.stderr)\n"
)


def _core():
    from ucd.checks import core
    return core


def _check():
    import check
    return check


def _context(only_slide=None):
    return _core().CheckContext(extracted=None, only_slide=only_slide)


def _register(monkeypatch, rule_id: str, level: str, fn, modes=("case",)) -> None:
    """Register a stub rule for one test; monkeypatch removes it afterwards."""
    core = _core()
    info = core.RuleInfo(id=rule_id, level=level, family="stub", modes=modes, fn=fn)
    monkeypatch.setitem(core.REGISTRY, rule_id, info)


def _reserve(monkeypatch, rule_id: str) -> None:
    """Let core.rule() register rule_id in one test: monkeypatch removes the id afterwards."""
    registry = _core().REGISTRY
    monkeypatch.setitem(registry, rule_id, None)
    del registry[rule_id]


def _per_slide(rule_id: str, level: str, limit=None):
    """A stub rule reporting one finding on each content slide, or on the first `limit` of them."""
    def fn(spec, ctx):
        Finding = _core().Finding
        content = [(i, s) for i, s in enumerate(spec.slides) if s.get("role") == "content"][:limit]
        return [Finding(rule=rule_id, level=level, slide=s["id"], pointer="/slides/%d" % i,
                        message="stub finding", fix="none") for i, s in content]
    return fn


def _patched(folder: Path, ops: list) -> Path:
    """base-case with the JSON patch ops applied, written as a deck.json alone in folder."""
    import jsonpatch
    from ucd.spec.load import read_document
    folder.mkdir(parents=True)
    target = folder / "deck.json"
    target.write_text(json.dumps(jsonpatch.apply_patch(read_document(BASE), ops)), encoding="utf-8")
    return target


def _run_cli(args: list) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(CHECK_PY), *args], cwd=REPO, capture_output=True, text=True,
                          timeout=120)


def _last_json(stdout: str) -> dict:
    """The true last stdout line as JSON, so a blank line after the summary fails as it would for a caller."""
    lines = stdout.splitlines()
    assert lines, "no stdout"
    return json.loads(lines[-1])


def _content_ids() -> list:
    from ucd.spec.load import load_spec
    return [s["id"] for s in load_spec(BASE).slides if s["role"] == "content"]


def test_schema_errors_stop_rules(tmp_path, monkeypatch):
    import jsonpatch
    from ucd.spec.load import load_spec, read_document
    core = _core()
    _register(monkeypatch, "STUB-W", "warn", _per_slide("STUB-W", "warn"))
    clean = core.run_checks(load_spec(BASE), _context())
    assert [f.rule for f in clean.findings] == ["STUB-W"] * len(_content_ids())
    assert clean.rules_run == len(core.REGISTRY) - clean.rules_skipped
    patch = jsonpatch.load_patch(FIXTURES / "schema" / "extra_key" / "patch.json")
    (tmp_path / "deck.json").write_text(json.dumps(jsonpatch.apply_patch(read_document(BASE), patch)),
                                        encoding="utf-8")
    result = core.run_checks(load_spec(tmp_path / "deck.json"), _context())
    assert [f.rule for f in result.findings] == ["SCHEMA"]
    finding = result.findings[0]
    assert finding.level == "fail" and finding.pointer == "/meta" and finding.slide is None
    assert "colour" in finding.message
    assert result.rules_run == 0 and result.rules_skipped == len(core.REGISTRY)
    assert not result.ok and result.crashed == ()
    # the slides are validated too, each error is reported under its slide's id, and every error is kept; a
    # message quoting a key with an em dash writes it as a hyphen
    slide_id = read_document(BASE)["slides"][8]["id"]
    in_slide = [{"op": "replace", "path": "/slides/8/body/text", "value": 42}]
    unknown_key = [{"op": "add", "path": "/slides/8/colour" + chr(0x2014) + "tone", "value": "red"}]
    for n, ops in enumerate((in_slide, unknown_key)):
        result = core.run_checks(load_spec(_patched(tmp_path / ("slide-%d" % n), ops)), _context())
        assert result.findings, ops
        for f in result.findings:
            assert (f.rule, f.level, f.slide) == ("SCHEMA", "fail", slide_id), f
            assert f.pointer == "/slides/8" or f.pointer.startswith("/slides/8/"), f
            assert chr(0x2014) not in f.message + f.fix, f
        assert n == 0 or "colour-tone" in result.findings[0].message, result.findings
        assert result.rules_run == 0 and result.rules_skipped == len(core.REGISTRY)
    other_id = read_document(BASE)["slides"][2]["id"]
    other_slide = [{"op": "add", "path": "/slides/2/colour", "value": "red"}]
    four_places = _patched(tmp_path / "four-places", patch + unknown_key + in_slide + other_slide)
    result = core.run_checks(load_spec(four_places), _context())
    assert sorted((f.rule, f.pointer, f.slide) for f in result.findings) == [
        ("SCHEMA", "/meta", None), ("SCHEMA", "/slides/2", other_id), ("SCHEMA", "/slides/8", slide_id),
        ("SCHEMA", "/slides/8/body", slide_id)]
    assert result.rules_run == 0
    # a slip inside a body is reported at the body, and the message says which part of which form it breaks: the form
    # whose kind the part names, or the kinds there are when it names none of them
    table = {"kind": "table", "columns": ["Item"], "rows": [[{"kind": "txt", "text": "One"}]]}
    for n, (body, said) in enumerate((
            ({"slots": {"left": table, "band": {"kind": "band", "text": "Act", "icon": "nosuch"}}},
             ["/slots/band/icon: must be one of"]),
            ({"kind": "split_band", "slots": {"left": table, "band": {"kind": "band", "text": "Act", "icon": "no"}}},
             ["unexpected key: kind", "/slots/band/icon: must be one of"]),
            (dict(table, slots={}), ["unexpected key: slots"]),
            (dict(table, colour="red"), ["unexpected key: colour"]),
            ({"kind": "tabel", "columns": []}, ["/kind: must be one of", '"table"', '"slope"']),
            ({"columns": []}, ["missing required: kind"]), ("table", ["must be of type object"]),
            (dict(table, rows=[[{"kind": "text", "text": "One"}]]), ["/rows/0/0/kind: must be one of", '"txt"']),
            (dict(table, rows=[[{"kind": "pill", "text": "Superb"}]]), ["/rows/0/0/text: must be one of", '"Good"']),
            (dict(table, rows=[[{"kind": "txt", "point": "{rev_25}"}]]),
             ["/rows/0/0/point: needs a point object", '{"data_ref": "rev_25"}']),
            (dict(table, rows=[[{"kind": "txt", "point": {"placeholder": True}}]]),
             ["/rows/0/0/point: missing required: label"]),
            (dict(table, rows=[[{"kind": "txt", "size": k}] for k in range(9)]), ["/rows/0/0: ", "and 5 more"]))):
        ops = [{"op": "replace", "path": "/slides/8/body", "value": body}]
        [finding] = core.run_checks(load_spec(_patched(tmp_path / ("body-%d" % n), ops)), _context()).findings
        assert finding.pointer == "/slides/8/body" and finding.message.startswith("matches none of the allowed forms")
        assert all(text in finding.message for text in said), (said, finding.message)
        assert "spec_help.py --kind" in finding.fix, finding.fix


def test_rule_crash_is_reported(monkeypatch, capsys):
    from ucd.spec.load import load_spec
    core = _core()

    def boom(spec, ctx):
        yield core.Finding(rule="STUB-BOOM", level="warn", slide=None, pointer="", message="before", fix="none")
        raise RuntimeError("stub rule broke")

    _register(monkeypatch, "STUB-BOOM", "warn", boom)
    _register(monkeypatch, "STUB-W", "warn", _per_slide("STUB-W", "warn", 1))
    result = core.run_checks(load_spec(BASE), _context())
    crashes = [f for f in result.findings if f.rule == "RULE-CRASH"]
    assert len(crashes) == 1 and crashes[0].level == "fail"
    assert "STUB-BOOM" in crashes[0].message and "stub rule broke" in crashes[0].message
    assert result.crashed == ("STUB-BOOM",)
    assert [f.rule for f in result.findings if f.rule != "RULE-CRASH"] == ["STUB-W"]
    assert not result.ok
    assert result.rules_run == len(core.REGISTRY) - result.rules_skipped
    with pytest.raises(ValueError):  # a level outside fail, warn and info would count as neither
        core.Finding(rule="STUB-W", level="error", slide=None, pointer="", message="bad level", fix="none")
    # every usual bug in a rule, raised while yielding or before returning anything, is one RULE-CRASH
    spec = load_spec(BASE)
    monkeypatch.delitem(core.REGISTRY, "STUB-BOOM")
    for error in (KeyError, TypeError, AttributeError, IndexError, ValueError, ZeroDivisionError):
        def generator(spec, ctx, error=error):
            yield core.Finding(rule="STUB-X", level="warn", slide=None, pointer="", message="before", fix="none")
            raise error("stub %s broke" % error.__name__)

        def plain(spec, ctx, error=error):
            raise error("stub %s broke" % error.__name__)

        for fn in (generator, plain):
            _register(monkeypatch, "STUB-X", "warn", fn)
            result = core.run_checks(spec, _context())
            crashes = [f for f in result.findings if f.rule == "RULE-CRASH"]
            assert len(crashes) == 1 and crashes[0].level == "fail", (error, fn.__name__)
            assert crashes[0].message.startswith("rule STUB-X raised %s" % error.__name__), crashes[0].message
            assert "stub %s broke" % error.__name__ in crashes[0].message, crashes[0].message
            assert result.crashed == ("STUB-X",)
            assert [f.rule for f in result.findings if f.rule != "RULE-CRASH"] == ["STUB-W"]
    # a rule that gives something other than a Finding is broken too
    _register(monkeypatch, "STUB-X", "warn", lambda spec, ctx: [{"rule": "STUB-X", "level": "warn"}])
    result = core.run_checks(spec, _context())
    assert all(isinstance(f, core.Finding) for f in result.findings), result.findings
    assert sorted(f.rule for f in result.findings) == ["RULE-CRASH", "STUB-W"]
    assert result.crashed == ("STUB-X",) and not result.ok
    # messages quote spec text, and the skill never writes an en or em dash
    em, en = chr(0x2014), chr(0x2013)

    def dashed(spec, ctx):
        return [core.Finding(rule="STUB-X", level="warn", slide=None, pointer="", message="lease" + em + "first",
                             fix="cut" + en + "it")]

    def dashed_crash(spec, ctx):
        raise ValueError("fares 2019" + en + "2021")

    _register(monkeypatch, "STUB-X", "warn", dashed)
    _register(monkeypatch, "STUB-Y", "warn", dashed_crash)
    result = core.run_checks(spec, _context())
    assert not [f for f in result.findings if em in f.message + f.fix or en in f.message + f.fix]
    assert ("lease-first", "cut-it") in [(f.message, f.fix) for f in result.findings]
    assert ["fares 2019-2021" in f.message for f in result.findings if f.rule == "RULE-CRASH"] == [True]
    capsys.readouterr()
    assert _check().main([str(BASE)]) == 1
    captured = capsys.readouterr()
    assert _last_json(captured.out)["crashed"] == ["STUB-Y"]
    assert em not in captured.err and en not in captured.err and "lease-first" in captured.err


def test_cli_last_line_is_json_summary(tmp_path, monkeypatch, capsys):
    report = tmp_path / "check.json"
    run = _run_cli([str(BASE), "--report", str(report)])
    assert run.returncode == 0, run.stderr
    summary = _last_json(run.stdout)
    assert set(summary) == SUMMARY_KEYS
    assert summary["ok"] is True and summary["fails"] == 0 and summary["warns"] == 0
    assert summary["crashed"] == []
    assert isinstance(summary["rules_run"], int) and isinstance(summary["rules_skipped"], int)
    assert Path(summary["report"]).resolve() == report.resolve()
    written = json.loads(report.read_text(encoding="utf-8"))
    assert written["findings"] == []
    assert {k: written[k] for k in SUMMARY_KEYS - {"report"}} == {k: summary[k] for k in SUMMARY_KEYS - {"report"}}
    # a failing run: the summary names the crashed rule, the report is still written, and a rule for another
    # mode only is skipped
    def broken(spec, ctx):
        raise IndexError("stub broke")

    _register(monkeypatch, "STUB-F", "fail", _per_slide("STUB-F", "fail", 1))
    _register(monkeypatch, "STUB-BOOM", "warn", broken)
    _register(monkeypatch, "STUB-Q", "fail", _per_slide("STUB-Q", "fail"), modes=("quick",))
    failing = tmp_path / "failing.json"
    capsys.readouterr()
    assert _check().main([str(BASE), "--report", str(failing)]) == 1
    loud = _last_json(capsys.readouterr().out)
    assert set(loud) == SUMMARY_KEYS
    assert loud["ok"] is False and loud["fails"] == 2 and loud["warns"] == 0 and loud["crashed"] == ["STUB-BOOM"]
    assert loud["rules_run"] == summary["rules_run"] + 2 and loud["rules_skipped"] == summary["rules_skipped"] + 1
    assert loud["report"] == str(failing)
    written = json.loads(failing.read_text(encoding="utf-8"))
    assert sorted(f["rule"] for f in written["findings"]) == ["RULE-CRASH", "STUB-F"]
    assert {k: written[k] for k in SUMMARY_KEYS - {"report"}} == {k: loud[k] for k in SUMMARY_KEYS - {"report"}}


def test_cli_exit_codes(tmp_path, monkeypatch, capsys):
    from ucd.spec.load import load_spec
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "deck.json").write_text('{"spec_version": "1.0",\n  "meta": }\n', encoding="utf-8")
    run = _run_cli([str(broken)])
    assert run.returncode == 2
    assert "deck.json:2:" in run.stderr and "JSON syntax error" in run.stderr
    assert _last_json(run.stdout)["ok"] is False
    # a path the system refuses to examine, here a name past the 255-byte limit, is an input error too
    too_long = tmp_path / ("a" * 300)
    run = _run_cli([str(too_long)])
    assert run.returncode == 2, run.stderr
    assert str(too_long) in run.stderr, run.stderr
    assert "cannot read the spec: " + os.strerror(errno.ENAMETOOLONG) in run.stderr, run.stderr
    assert set(_last_json(run.stdout)) == SUMMARY_KEYS | {"error"}
    check = _check()
    assert check.main([str(BASE)]) == 0
    _register(monkeypatch, "STUB-W", "warn", _per_slide("STUB-W", "warn"))
    capsys.readouterr()
    assert check.main([str(BASE)]) == 0
    summary = _last_json(capsys.readouterr().out)
    assert summary["ok"] is True and summary["warns"] == len(_content_ids()) and summary["fails"] == 0
    _register(monkeypatch, "STUB-F", "fail", _per_slide("STUB-F", "fail", 1))
    assert check.main([str(BASE)]) == 1
    captured = capsys.readouterr()
    summary = _last_json(captured.out)
    assert summary["ok"] is False and summary["fails"] == 1
    index, first = next((i, s["id"]) for i, s in enumerate(load_spec(BASE).slides) if s["role"] == "content")
    assert "FAIL STUB-F %s /slides/%d: stub finding\n  fix: none\n" % (first, index) in captured.err, captured.err
    # a report that cannot be written exits 2, and the summary keeps the run's real counts; a raising rule and a
    # rule for another mode only make crashed and rules_skipped differ from their defaults
    def broken(spec, ctx):
        raise IndexError("stub broke")

    _register(monkeypatch, "STUB-BOOM", "warn", broken)
    _register(monkeypatch, "STUB-Q", "fail", _per_slide("STUB-Q", "fail"), modes=("quick",))
    assert check.main([str(BASE)]) == 1
    real = _last_json(capsys.readouterr().out)
    assert real["crashed"] == ["STUB-BOOM"] and real["rules_skipped"] == summary["rules_skipped"] + 1
    unwritable = tmp_path / "no-such-folder" / "check.json"
    assert check.main([str(BASE), "--report", str(unwritable)]) == 2
    failed = _last_json(capsys.readouterr().out)
    assert failed["ok"] is False and failed["report"] is None and "cannot write the report" in failed["error"]
    assert failed["fails"] == 2 and failed["crashed"] == ["STUB-BOOM"]
    assert failed["rules_skipped"] == summary["rules_skipped"] + 1
    assert {k: failed[k] for k in COUNT_KEYS} == {k: real[k] for k in COUNT_KEYS}
    # empty values, an unknown flag and a missing spec are usage errors: exit 2, usage on stderr, JSON last
    for flag in ("--report", "--slide"):
        assert check.main([str(BASE), flag, ""]) == 2, flag
        empty = _last_json(capsys.readouterr().out)
        assert set(empty) == SUMMARY_KEYS | {"error"} and empty["ok"] is False, flag
    for argv in (["--bogus", str(BASE)], []):
        assert check.main(argv) == 2, argv
        captured = capsys.readouterr()
        assert captured.err.startswith("usage: check.py"), captured.err
        usage = _last_json(captured.out)
        assert set(usage) == SUMMARY_KEYS | {"error"} and usage["ok"] is False, argv

    def unreadable(path):
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(path))

    def too_long_name(path):
        raise OSError(errno.ENAMETOOLONG, "File name too long")

    for load_error in (unreadable, too_long_name):
        monkeypatch.setattr(check, "load_spec", load_error)
        assert check.main([str(BASE)]) == 2, load_error.__name__
        refused = _last_json(capsys.readouterr().out)
        assert set(refused) == SUMMARY_KEYS | {"error"} and refused["ok"] is False, load_error.__name__


def test_slide_filter_limits_findings(tmp_path, monkeypatch, capsys):
    from ucd.spec.load import read_document
    first, second = _content_ids()[:2]
    _register(monkeypatch, "STUB-W", "warn", _per_slide("STUB-W", "warn", 2))
    check = _check()
    report = tmp_path / "check.json"
    assert check.main([str(BASE), "--report", str(report)]) == 0
    assert [f["slide"] for f in json.loads(report.read_text(encoding="utf-8"))["findings"]] == [first, second]
    assert check.main([str(BASE), "--slide", first, "--report", str(report)]) == 0
    findings = json.loads(report.read_text(encoding="utf-8"))["findings"]
    assert [(f["rule"], f["slide"]) for f in findings] == [("STUB-W", first)]
    capsys.readouterr()
    assert check.main([str(BASE), "--slide", "no-such-slide"]) == 2
    assert "no-such-slide" in capsys.readouterr().err
    dashed = "no" + chr(0x2014) + "such" + chr(0x2013) + "slide"
    assert check.main([str(BASE), "--slide", dashed]) == 2
    assert "no-such-slide" in capsys.readouterr().err  # stderr writes the dashes of an echoed value as hyphens
    # under --slide a deck-level rule finding is dropped, while RULE-CRASH and SCHEMA findings stay
    def deck_level(spec, ctx):
        return [_core().Finding(rule="STUB-D", level="warn", slide=None, pointer="/meta", message="deck stub",
                                fix="none")]

    def broken(spec, ctx):
        raise KeyError("stub broke")

    _register(monkeypatch, "STUB-D", "warn", deck_level)
    _register(monkeypatch, "STUB-BOOM", "warn", broken)
    assert check.main([str(BASE), "--report", str(report)]) == 1
    assert "STUB-D" in [f["rule"] for f in json.loads(report.read_text(encoding="utf-8"))["findings"]]
    assert check.main([str(BASE), "--slide", first, "--report", str(report)]) == 1
    findings = json.loads(report.read_text(encoding="utf-8"))["findings"]
    assert sorted((f["rule"], f["slide"] or "") for f in findings) == [("RULE-CRASH", ""), ("STUB-W", first)]
    at = [i for i, s in enumerate(read_document(BASE)["slides"]) if s["id"] == second][0]
    schema = _patched(tmp_path / "schema", [{"op": "add", "path": "/meta/colour", "value": "red"},
                                            {"op": "add", "path": "/slides/%d/colour" % at, "value": "red"}])
    assert check.main([str(schema), "--slide", first, "--report", str(report)]) == 1
    findings = json.loads(report.read_text(encoding="utf-8"))["findings"]
    assert sorted((f["rule"], f["slide"] or "", f["pointer"]) for f in findings) == [
        ("SCHEMA", "", "/meta"), ("SCHEMA", second, "/slides/%d" % at)]


def test_list_rules_prints_registry(monkeypatch, capsys):
    from ucd.spec.load import load_spec
    core = _core()

    def stub(spec, ctx):
        raise RuntimeError("stub rule broke")

    _reserve(monkeypatch, "STUB-1")
    assert core.rule("STUB-1", "warn", "stub", ("case", "quick"))(stub) is stub
    assert core.REGISTRY["STUB-1"] == core.RuleInfo(id="STUB-1", level="warn", family="stub",
                                                    modes=("case", "quick"), fn=stub)
    with pytest.raises(ValueError):
        core.rule("STUB-1", "warn", "stub", ("case",))(lambda spec, ctx: [])
    with pytest.raises(ValueError):
        core.rule("STUB-2", "error", "stub", ("case",))
    assert "STUB-2" not in core.REGISTRY
    _reserve(monkeypatch, "STUB-3")
    with pytest.raises(TypeError):  # ("case") without its comma is a string, not a tuple of modes
        core.rule("STUB-3", "warn", "stub", "case")(stub)
    assert "STUB-3" not in core.REGISTRY
    assert _check().main(["--list-rules"]) == 0
    out = capsys.readouterr().out
    named = [line for line in out.splitlines() if "STUB-1" in line]
    assert named == ["STUB-1\twarn\tstub\tcase,quick"]
    assert _last_json(out) == {"ok": True, "rules": len(core.REGISTRY)}
    crashes = [f for f in core.run_checks(load_spec(BASE), _context()).findings if f.rule == "RULE-CRASH"]
    assert [f.fix for f in crashes] == [CRASH_FIX]


def test_check_runs_without_python_pptx(tmp_path):
    skill = tmp_path / "skill"
    shutil.copytree(CHECK_PY.parents[1], skill, ignore=shutil.ignore_patterns("__pycache__"))
    scripts = skill / "scripts"
    run = subprocess.run([sys.executable, "-I", "-c", NO_PPTX_RUN, str(scripts / "check.py"), str(BASE)], cwd=REPO,
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    assert _last_json(run.stdout)["ok"] is True
    # ucd came from the fresh copy, so any bytecode the run wrote would sit in a __pycache__ there
    assert "ucd loaded from %s" % (scripts / "ucd" / "__init__.py").resolve() in run.stderr, run.stderr
    assert not sorted(skill.rglob("__pycache__"))
