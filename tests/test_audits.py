"""Audits on the saved file: N-01 reads every numeral a slide shows, in its texts, chart labels and notes, and accepts
only a data point's value, a label literal, part of a whole name or of a declared literal, or a structural numeral;
H-01 holds a slide to its components' highlight budget; L-FIT, L-OFF, L-LOW and L-HALF check fit, collisions, the
slide's edges, the 6.8 in floor and half-empty bodies; C-01 and C-02 check colours against the theme and text against
its fill; K-01 refuses file and script links.

Each test builds a deck of one content slide from base-case, as a final file, runs the audit module on it, then edits
the saved file the way a hand or a bug would and runs it again. Some also run build.py on the whole of base-case, to
see the audits run as its post_build hook.
"""
import dataclasses
import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
BASE = TESTS / "fixtures" / "base-case"
SCRIPTS = TESTS.parent / "skills" / "ultimate-consulting-deck" / "scripts"
BUILD_PY = SCRIPTS / "build.py"
EXAMPLES = SCRIPTS / "ucd" / "components" / "examples"
PROBE = "probe"
AGENDA_INDEX, AGENDA = 2, "slide 3 (agenda)"  # a navigation slide of every deck here, and the name its findings carry
SLIDE = {"id": PROBE, "role": "content", "section": "s1", "status": "filled",
         "title": "Leasing two ferries keeps cash free for the purchase decision",
         "source": "Source: Harbour Line case, made up for testing", "footnotes": []}
BAND = {"kind": "band", "text": "Lease now and decide on a purchase before the emission limits apply",
        "icon": "calendar"}
# every row of test_numbers' format_value table, its thousands edges and its other edges: (value, unit, decimals)
FORMAT_ROWS = (
    (58, "%", None), (3.2, "pp", 1), (2.4, "x", 1), (18.9, "$M", 1), (1.25, "$B", 2.0), (18900, "$", 0),
    (4.2, "years", 1), (-4.2, "%", 1), (0, "%", None), (1234567, "", 0), (0.5, "years", 1), (12, "€M", 0),
    (9999.96, "%", 1), (9999.5, "", 0), (-9999.5, "$", 0), (10000, "", 0), (-10000, "%", None),
    (2.5, "%", 0), (18.95, "$M", 1), (-2.5, "", 0), (18.94, "$M", None), (12, chr(0xA3) + "M", 0),
    (3.5, chr(0xA5) + "B", 1), (450, "$K", 0), (3.2, "M", 1), (-0.04, "%", 1), (1e30, "", 0),
)
# tokens beside punctuation or a currency's letters, and what the slide shows
BESIDE = (
    ("{ins_up}-{fuel_cut}", "15%-35%"), ("{ins_up}" + chr(0x2011) + "{fuel_cut}", "15%" + chr(0x2011) + "35%"),
    ("+/-{ins_up}", "+/-15%"), ("US{lease_cost} a year", "US$3.2M a year"), ("{ins_up}/{fall}", "15%/-4.2%"),
    ("{lease_cost}-{refit_cost}", "$3.2M-$12.0M"), ("Costs fall.{fuel_cut} of them", "Costs fall.35% of them"),
)
# texts on a slide that declares the literals "3 ferries" and "9", and the numerals N-01 names in each: a declared
# literal counts as a whole phrase, on its own slide only; a label counts once per place it holds
DECLARED = ({"text": "3 ferries", "why": "The case counts them in words."}, {"text": "9", "why": "A pier number."})
ELSEWHERE = {"text": "8 crews", "why": "The case counts them in words."}
TYPED = (
    ("Keep 3 ferries at Pier 9 this winter", None), ("Pier 9 costs $9M a year", "'$9M'"),
    ("Hire 8 crews for the season", "'8'"), ("Phase 2 needs 2 vessels before the season", "'2'"),
    ("Leasing adds .5 points and frees approx.40% of the cash", "'.5', '40%'"),
    ("Costs move by -{ins_up} a year", "'-15%'"),
)
# every fail-level rule of the five audits
FAIL_RULES = ("N-01", "U-P1", "U-P2", "H-01", "L-FIT", "L-OFF", "L-LOW", "C-01", "C-02", "K-01")
# a text whose lines start new paragraphs when drawn, with a control character the drawing drops
BROKEN = "Ends in 2029\r\nbefore\vthe \x02limits\napply"
MARKET = "\u5e02\u5834"  # CJK for market
FULL_WIDTH_42 = "\uff14\uff12"
ARABIC_INDIC_42 = "\u0664\u0662"


def _point(dp_id: str, value, unit: str, decimals) -> dict:
    return {"id": dp_id, "label": "Probe value", "value": value, "unit": unit, "decimals": decimals,
            "period": "2025", "source_id": "src-case", "excerpt": "a probe value", "locator": "paragraph 1"}


def _deck(tmp_path: Path, body: dict, ops: tuple = (), title: str | None = None, name: str = "deck",
          slide: dict | None = None, not_refound: frozenset = frozenset()):
    """base-case with its slides replaced by one content slide holding body, then ops applied, written as a deck.json
    alone in its folder and compiled as a final file, not_refound as compile_deck takes it. Returns the spec and the
    BuildResult."""
    import jsonpatch
    from ucd.compile.compiler import compile_deck
    from ucd.draw.theme import load_theme
    from ucd.spec.load import load_spec, read_document
    probe = dict(slide or SLIDE, body=body, **({"title": title} if title else {}))
    document = jsonpatch.apply_patch(read_document(BASE),
                                     [{"op": "replace", "path": "/slides", "value": [probe]}, *ops])
    folder = tmp_path / name
    folder.mkdir()
    (folder / "deck.json").write_text(json.dumps(document), encoding="utf-8")
    spec = load_spec(folder)
    result = compile_deck(spec, load_theme("jc"), tmp_path / (name + "-out") / "probe.pptx", tmp_path / "cache",
                          draft=False, not_refound=not_refound)
    return spec, result


def _case(folder: Path, ops: list) -> Path:
    """The whole of base-case with the JSON patch ops applied, written as a deck.json beside base-case's inputs."""
    import jsonpatch
    from ucd.spec.load import read_document
    folder.mkdir(parents=True)
    (folder / "deck.json").write_text(json.dumps(jsonpatch.apply_patch(read_document(BASE), ops)), encoding="utf-8")
    shutil.copytree(BASE / "inputs", folder / "inputs")
    return folder


def _build(*args) -> tuple:
    """Run build.py as the skill runs it, OUTPUT_DIR unset; returns the run and its summary, the last stdout line."""
    env = {key: value for key, value in os.environ.items() if key != "OUTPUT_DIR"}
    run = subprocess.run([sys.executable, "-I", str(BUILD_PY), *map(str, args)], env=env, capture_output=True,
                         text=True, timeout=300)
    lines = run.stdout.splitlines()
    assert lines, "no stdout; stderr: %s" % run.stderr
    return run, json.loads(lines[-1])


def _build_module(monkeypatch):
    """build.py loaded in this process with no bytecode written into the skill folder; the sys.path entry and the
    dont_write_bytecode flag it sets are put back after the test."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    loader = importlib.util.spec_from_file_location("build_under_test", BUILD_PY)
    module = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(module)
    return module


def _audit(module: str, spec, result) -> list:
    """The findings of ucd.audit.<module> on the saved deck."""
    found = importlib.import_module("ucd.audit." + module).audit(result.pptx, spec, result)
    assert isinstance(found, tuple), type(found)
    return list(found)


def _ruled(findings: list, rule: str) -> list:
    return [f for f in findings if f.rule == rule]


def _example(kind: str) -> dict:
    return json.loads((EXAMPLES / (kind + ".json")).read_text(encoding="utf-8"))


def _copy(result):
    """result over a copy of its saved deck, so one deck serves many edits."""
    copy = result.pptx.with_name("copy.pptx")
    shutil.copyfile(result.pptx, copy)
    return dataclasses.replace(result, pptx=copy)


def _probe_index(spec) -> int:
    from ucd.compile.compiler import plan
    return next(k for k, entry in enumerate(plan(spec)) if entry.slide is not None and entry.slide["id"] == PROBE)


def _edit(spec, result, change, index: int | None = None) -> None:
    """Open the saved deck, hand its probe slide, or the slide at index, to change, and save it in place."""
    from pptx import Presentation
    prs = Presentation(str(result.pptx))
    change(prs.slides[_probe_index(spec) if index is None else index])
    prs.save(str(result.pptx))


def _rgb(role: str):
    from ucd.draw.theme import load_theme
    return load_theme("jc").rgb(role)


def _text_box(slide, x: float, y: float, w: float, h: float, text: str, role: str = "text", size: float = 12,
              middle: bool = False):
    """A text box as the drawing functions make one: no margins, wrapped, one run in a theme role."""
    from pptx.enum.text import MSO_ANCHOR
    from pptx.util import Inches, Pt
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.word_wrap = True
    for margin in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(frame, margin, 0)
    if middle:
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    run = frame.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.color.rgb = _rgb(role)
    return box


def _engine_box(slide, *place, **options) -> None:
    """A text box drawn by the engine's own function, for the settings _text_box does not take."""
    from types import SimpleNamespace

    from ucd.draw.primitives import tb
    from ucd.draw.theme import load_theme
    tb(SimpleNamespace(theme=load_theme("jc")), slide, *place, check=False, **options)


def _filled_rect(slide, x: float, y: float, w: float, h: float, fill_rgb, text: str = "", text_rgb=None):
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.oxml.ns import qn
    from pptx.util import Inches, Pt
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    style = shape._element.find(qn("p:style"))
    shape._element.remove(style)  # as the drawing functions draw a shape: no theme style behind its own colours
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_rgb
    shape.line.fill.background()
    if text:
        run = shape.text_frame.paragraphs[0].add_run()
        run.text = text
        run.font.size = Pt(12)
        run.font.color.rgb = text_rgb
    return shape


def _spoil(slide) -> None:
    """One defect for each of FAIL_RULES, on any slide."""
    from pptx.dml.color import RGBColor
    dash = chr(0x2013)
    for x, text in ((0.61, "Lease 7 ferries"), (3.0, "Lease now " + dash + " decide later"), (6.0, "[Insert a map]")):
        _text_box(slide, x, 5.0, 2.3, 0.3, text)
    _text_box(slide, 9.0, 5.0, 2.0, 0.3, " ".join(["Standby ferry"] * 12))
    _filled_rect(slide, 0.61, 5.4, 6.0, 0.4, _rgb("highlight"), "A second message", _rgb("inverse"))
    _filled_rect(slide, 12.9, 6.0, 1.0, 0.9, RGBColor.from_string("123456"))
    box = _text_box(slide, 0.61, 6.0, 2.0, 0.3, "See the notes")
    box.text_frame.paragraphs[0].runs[0].hyperlink.address = "file:///notes.txt"


def _slide_text(spec, result) -> str:
    from pptx import Presentation
    slide = Presentation(str(result.pptx)).slides[_probe_index(spec)]
    return "\n".join(shape.text_frame.text for shape in slide.shapes if shape.has_text_frame)


def test_ink_audit_accepts_formatter_output(tmp_path):
    from ucd.spec.numbers import format_value
    points = [_point("fv%d" % k, value, unit, decimals) for k, (value, unit, decimals) in enumerate(FORMAT_ROWS)]
    per_item = 9
    items = [{"name": "Probe values", "desc": ", ".join("{fv%d}" % j for j in range(k, k + per_item)) + "."}
             for k in range(0, len(FORMAT_ROWS), per_item)]
    ops = [{"op": "add", "path": "/data_points/-", "value": point} for point in points]
    # one formatted value twice in the title, and again in the body
    spec, result = _deck(tmp_path, {"kind": "stack_items", "items": items}, ops,
                         title="The fleet keeps {fv3} now and keeps {fv3} after the lease", name="values")
    findings = _audit("ink", spec, result)
    assert _ruled(findings, "N-01") == [], _ruled(findings, "N-01")
    assert findings == [], findings
    shown = _slide_text(spec, result)
    for value, unit, decimals in FORMAT_ROWS:
        assert format_value(value, unit, decimals) in shown, (value, unit, decimals)
    assert shown.splitlines()[0].count(format_value(18.9, "$M", 1)) == 2  # the title, the slide's first text
    items = [{"name": "Beside", "desc": text} for text, _ in BESIDE]
    fall = {"op": "add", "path": "/data_points/-", "value": _point("fall", -4.2, "%", 1)}
    spec, result = _deck(tmp_path, {"kind": "stack_items", "items": items}, [fall], name="beside")
    shown = _slide_text(spec, result)
    assert all(text in shown for _, text in BESIDE), shown
    assert _audit("ink", spec, result) == []


def test_ink_audit_flags_invented_number(tmp_path, monkeypatch):
    spec, result = _deck(tmp_path, dict(BAND, text="Lease 7 ferries before the season starts"))
    found = _ruled(_audit("ink", spec, result), "N-01")
    assert len(found) == 1, found
    assert found[0].level == "fail" and found[0].slide == PROBE
    assert "'7'" in found[0].message and "Lease 7 ferries" in found[0].message, found[0].message
    # a data point's value counts only on a slide that shows it: refit_life, drawn as "10 years", is not on this
    # slide, so a bare 10 here is a typed quantity
    other, ten = _deck(tmp_path, dict(BAND, text="Lease 10 ferries before the season starts"), name="ten")
    found = _ruled(_audit("ink", other, ten), "N-01")
    assert len(found) == 1 and found[0].slide == PROBE and "'10'" in found[0].message, found
    items = [{"name": "Typed", "desc": text} for text, _ in TYPED]
    years = {"text": "8 years", "why": "The case counts them in words."}
    other = dict(SLIDE, id="other", literals=[ELSEWHERE, years], body=dict(BAND, text="One ferry is {age_old} old"))
    spec, result = _deck(tmp_path, {"kind": "stack_items", "items": items},
                         [{"op": "add", "path": "/slides/-", "value": other}], name="typed",
                         slide=dict(SLIDE, literals=list(DECLARED)))
    every = _ruled(_audit("ink", spec, result), "N-01")
    found = [f for f in every if f.level == "fail"]
    assert [f.message.split(" in \"")[0] for f in found] == ["the slide shows " + named for _, named in TYPED if named]
    assert {f.slide for f in found} == {PROBE}, found
    # each declared literal that its slide does not show is a warning, also when a longer number ends in it (28 years),
    # unless the slide's own notes hold it or the slide is a ghost, which draws only part of its text
    assert [(f.slide, f.level, f.message) for f in every if f not in found] == [
        ("other", "warn", "the slide declares the literal \"%s\" but does not show it" % literal)
        for literal in ("8 crews", "8 years")], every
    for name, quiet in (("noted", dict(other, notes="Ask the 8 crews first, 8 years on.")),
                        ("sketched", dict(other, status="ghost"))):
        own, unseen = _deck(tmp_path, BAND, [{"op": "add", "path": "/slides/-", "value": quiet}], name=name)
        assert _ruled(_audit("ink", own, unseen), "N-01") == [], name
    # a value that only a point's label shows counts where a note prints that label, as when the point's excerpt was not
    # re-found, and not on a slide whose note names no point
    label = {"op": "replace", "path": "/data_points/4/label", "value": "Refit cost, which adds {refit_life}"}
    other, labelled = _deck(tmp_path, dict(BAND, text="Refit 10 ferries for {refit_cost}"), [label], name="label")
    found = _ruled(_audit("ink", other, labelled), "N-01")
    assert [(f.slide, f.message.split(" in \"")[0]) for f in found] == [(PROBE, "the slide shows '10'")], found
    lost = dataclasses.replace(labelled, not_refound=frozenset({"refit_cost"}))
    assert _ruled(_audit("ink", other, lost), "N-01") == []
    # a dash in a run fails as U-P1 and, on a filled deck, an [Insert placeholder as U-P2, each with its slide
    for dash, name in ((chr(0x2013), "an en dash"), (chr(0x2014), "an em dash")):
        dashed, edited = "Lease now " + dash + " decide later", _copy(result)
        _edit(spec, edited, lambda slide: (_text_box(slide, 0.61, 5.3, 6.0, 0.3, dashed),
                                           _text_box(slide, 0.61, 5.8, 6.0, 0.3, "[Insert the route map]")))
        found = [(f.rule, f.slide, name in f.message) for f in _audit("ink", spec, edited) if f.rule != "N-01"]
        assert sorted(found) == [("U-P1", PROBE, True), ("U-P2", PROBE, False)], found
    # a ghost deck holds [Insert placeholders by design: U-P2 runs only on a filled deck, as in the spec checks, while
    # a dash fails on any deck
    ghost, outline = _deck(tmp_path, BAND, name="ghost", slide=dict(SLIDE, status="ghost"))
    _edit(ghost, outline, lambda slide: (_text_box(slide, 0.61, 5.3, 6.0, 0.3, dashed),
                                         _text_box(slide, 0.61, 5.8, 6.0, 0.3, "[Insert the route map]")))
    found = [(f.rule, f.slide) for f in _audit("ink", ghost, outline) if f.rule in ("U-P1", "U-P2")]
    assert found == [("U-P1", PROBE)], found
    # build.py's audit hook runs all five audits, on navigation slides as on content slides, and lists each fail-level
    # finding for the summary, a dash it quotes written as a hyphen
    spec, result = _deck(tmp_path, BAND, name="spoiled")
    for index in (_probe_index(spec), AGENDA_INDEX):
        _edit(spec, result, _spoil, index)
    build = _build_module(monkeypatch)
    hooked = build._audit_hook(result, spec)
    lines = hooked[build.AUDIT_LIST]
    assert hooked[build.AUDIT_FAILS] == len(lines), hooked
    for rule in FAIL_RULES:
        for name in (PROBE, AGENDA):
            assert any(line.startswith("%s %s: " % (rule, name)) for line in lines), (rule, name, lines)
    assert any(line.startswith("N-01 %s: " % PROBE) and "'7'" in line for line in lines), lines
    assert any(line.startswith("U-P1 %s: " % PROBE) and "Lease now - decide later" in line for line in lines), lines
    assert not any(chr(0x2013) in line or chr(0x2014) in line for line in lines), lines
    # build.py runs that hook: a spec that passes every check but draws a typed quantity, here a derived point's label
    # in the Team calculation footnote, builds as a draft whose summary and stderr list the N-01 failure
    ops = [{"op": "add", "path": "/sources/-", "value": {"id": "src-calc", "kind": "derived", "name": "Calculations"}},
           {"op": "add", "path": "/data_points/-", "value": {
               "id": "lease_saving", "label": "Cash kept by leasing 7 ferries", "value": 8.8, "unit": "$M",
               "decimals": 1, "period": "first year", "source_id": "src-calc", "calc": "refit_cost - lease_cost",
               "derived_from": ["refit_cost", "lease_cost"]}},
           {"op": "replace", "path": "/slides/8/body/text",
            "value": "Leasing keeps {lease_saving} of cash free in the first year"}]
    out = tmp_path / "out" / "harbour.pptx"
    run, summary = _build(_case(tmp_path / "harbour", ops), "--out", out)
    assert run.returncode == 1, run.stderr
    assert summary["draft"] is True and summary["fails"] == 0 and summary["fit_blocking"] == 0, summary
    assert summary["audit_fails"] == 1 and len(summary["audits"]) == 1, summary
    assert summary["audits"][0].startswith("N-01 money-lease: "), summary
    assert "'7'" in summary["audits"][0] and "Cash kept by leasing 7 ferries" in summary["audits"][0], summary
    assert "FAIL N-01 money-lease /slides/8: " in run.stderr, run.stderr
    assert sorted(path.name for path in out.parent.iterdir()) == ["harbour.DRAFT.pptx"]


def test_ink_audit_reads_numbers_in_non_latin_text(tmp_path):
    point = _point("mkt", 18.9, "$B", 1)
    passing = [MARKET + " {mkt}", "Zo\u00eb {mkt} \U0001F6A2"]
    failing = [MARKET + " 42", MARKET + " " + FULL_WIDTH_42, MARKET + " " + ARABIC_INDIC_42]
    items = [{"name": "Market", "desc": desc} for desc in passing + failing]
    spec, result = _deck(tmp_path, {"kind": "stack_items", "items": items},
                         [{"op": "add", "path": "/data_points/-", "value": point}])
    found = _ruled(_audit("ink", spec, result), "N-01")
    assert len(found) == len(failing), found
    assert all(f.slide == PROBE and "'42'" in f.message for f in found), found
    for desc in failing:
        assert sum(desc in f.message for f in found) == 1, (desc, found)
    shown = _slide_text(spec, result)
    assert MARKET + " $18.9B" in shown and "Zo\u00eb $18.9B \U0001F6A2" in shown


def test_ink_audit_reads_chart_labels_and_notes(tmp_path):
    waterfall = json.loads((EXAMPLES / "waterfall.json").read_text(encoding="utf-8"))
    spec, result = _deck(tmp_path, waterfall)
    # the waterfall's hidden base series holds running offsets, which no label shows and the audit never reads
    assert _audit("ink", spec, result) == []

    def invent(slide):
        chart = next(shape.chart for shape in slide.shapes if getattr(shape, "has_chart", False))
        for value in chart._chartSpace.xpath(".//c:cat//c:pt[@idx='1']/c:v"):
            value.text = "Operating cost 77"
        series = chart.plots[0].series[1]
        series.points[0].data_label.text_frame.text = "$99.9M"
        slide.notes_slide.notes_text_frame.text = "Say the lease is short\nand frees 9 ferries"
    _edit(spec, result, invent)
    found = _ruled(_audit("ink", spec, result), "N-01")
    assert len(found) == 3 and all(f.slide == PROBE for f in found), found
    for numeral in ("'77'", "'$99.9M'", "'9'"):
        assert sum(numeral in f.message for f in found) == 1, (numeral, found)


def test_ink_audit_accepts_numbers_in_register_names(tmp_path):
    name = "100-day crew retraining gap"
    # a name that holds a shorter one is matched whole, and a divider's question shows its own data points
    spec, result = _deck(tmp_path, {"kind": "risk_table"}, [
        {"op": "replace", "path": "/registers/risks/5/name", "value": name},
        {"op": "replace", "path": "/registers/risks/4/name", "value": name + " by 45 weeks"},
        {"op": "replace", "path": "/storyline/questions/0/text", "value": "What adds {refit_life} of service?"}])
    assert name + " by 45 weeks" in _slide_text(spec, result)
    assert _ruled(_audit("ink", spec, result), "N-01") == []
    # a name in meta.names is accepted wherever the deck shows it: a slide's title, a register row, a note that prints a
    # point's label
    names = [{"op": "replace", "path": "/registers/risks/0/evidence",
              "value": "Pier 9's lease ends; {refit_cost} due."},
             {"op": "replace", "path": "/data_points/4/label", "value": "Refit cost at Pier 9"},
             {"op": "replace", "path": "/registers/risks/1/evidence", "value": "2M lets the vessels for {lease_cost}."},
             {"op": "add", "path": "/meta/names", "value": ["Pier 9", {"text": "2M", "why": "A shipping line"}]}]
    for name, ops, named in (("names", names, 0), ("no-names", names[:3], 5)):  # the summary prints the note too
        spec, result = _deck(tmp_path, {"kind": "risk_table"}, ops, title="Pier 9 keeps one ferry in service all year",
                             name=name, not_refound=frozenset({"refit_cost"}))
        shown = _slide_text(spec, result)
        assert "Pier 9's lease ends; $12.0M due." in shown and "Lower confidence: Refit cost at Pier 9" in shown, shown
        assert "2M lets the vessels for $3.2M." in shown, shown  # the name is no part of the longer number
        assert len(_ruled(_audit("ink", spec, result), "N-01")) == named, name
    # the same numeral outside the whole name is a quantity
    spec, result = _deck(tmp_path, dict(BAND, text="Close the 100 day gap before the season"),
                         [{"op": "replace", "path": "/registers/risks/5/name", "value": name}], name="outside")
    found = _ruled(_audit("ink", spec, result), "N-01")
    assert len(found) == 1 and "'100'" in found[0].message, found
    # the footnote line names a lower-confidence point by its label and grade, "(T3 source)": a record's name, while
    # the same code typed in the body is not
    source = {"id": "src-web", "kind": "web", "tier": "T3", "name": "Harbour authority notice",
              "url": "https://example.org"}
    web = [{"op": "add", "path": "/sources/-", "value": source},
           {"op": "add", "path": "/data_points/-", "value": dict(_point("limit_cut", 20, "%", 0), source_id="src-web",
                                                                 label="Cut in the emission limit")}]
    spec, result = _deck(tmp_path, dict(BAND, text="Hold one ferry while the limit tightens by {limit_cut}"), web,
                         name="web")
    assert "Lower confidence: Cut in the emission limit (T3 source)." in _slide_text(spec, result)
    assert _ruled(_audit("ink", spec, result), "N-01") == []
    spec, result = _deck(tmp_path, dict(BAND, text="One T3 source cuts the limit by {limit_cut}"), web, name="typed")
    found = _ruled(_audit("ink", spec, result), "N-01")
    assert len(found) == 1 and "'T3'" in found[0].message, found
    # the footnote line accepts the reason the compiler writes there, not a record's own text: a label that types a
    # quantity fails in it, and a source's name that types one fails on the executive summary's source line
    counted = [web[0], dict(web[1], value=dict(web[1]["value"], label="Cut of 7 points in the emission limit"))]
    spec, result = _deck(tmp_path, dict(BAND, text="Hold one ferry while the limit tightens by {limit_cut}"), counted,
                         name="counted")
    assert "Lower confidence: Cut of 7 points in the emission limit (T3 source)." in _slide_text(spec, result)
    found = _ruled(_audit("ink", spec, result), "N-01")
    assert len(found) == 1 and found[0].slide == PROBE and "'7'" in found[0].message, found
    renamed = [{"op": "replace", "path": "/sources/0/name", "value": "Survey of 400 captains"}]
    spec, result = _deck(tmp_path, BAND, renamed, name="survey")
    found = _ruled(_audit("ink", spec, result), "N-01")
    assert len(found) == 1 and found[0].slide != PROBE, found
    assert "'400'" in found[0].message and "Source: Survey of 400 captains" in found[0].message, found
    # a ghost table lists its rows with the number chips the engine draws, which its ledger registers as structural:
    # the shipped example on a ghost slide shows no typed quantity, while a numeral typed in a text cell still is one
    example = json.loads((EXAMPLES / "table.json").read_text(encoding="utf-8"))
    ghost = dict(SLIDE, status="ghost")
    spec, result = _deck(tmp_path, example, slide=ghost, name="ghost-table")
    shown = _slide_text(spec, result)
    assert [line.split(" | ")[0] for line in shown.splitlines() if " | " in line] == ["#", "1", "2", "3"], shown
    assert _ruled(_audit("ink", spec, result), "N-01") == []
    typed = json.loads(json.dumps(example))
    typed["rows"][0][1]["text"] = "Refit 7 ferries"
    spec, result = _deck(tmp_path, typed, slide=ghost, name="ghost-typed")
    found = _ruled(_audit("ink", spec, result), "N-01")
    assert len(found) == 1 and found[0].slide == PROBE, found
    assert found[0].message.startswith("the slide shows '7' in \"1 | Refit 7 ferries | "), found[0].message


def test_second_message_highlight_fails(tmp_path):
    spec, result = _deck(tmp_path, BAND)
    assert _audit("highlight", spec, result) == []
    _edit(spec, result, lambda slide: _filled_rect(slide, 0.61, 5.2, 12.11, 0.6, _rgb("highlight"),
                                                   "A second message", _rgb("structure")))
    found = _audit("highlight", spec, result)
    assert len(found) == 1, found
    assert found[0].rule == "H-01" and found[0].level == "fail" and found[0].slide == PROBE
    assert "A second message" in found[0].message, found[0].message
    # and still does when the ledger records it, since the slide's budget is the band's one highlight
    recorded = [ledger.with_highlights("A second message") for ledger in result.ledgers]
    found = _ruled(_audit("highlight", spec, dataclasses.replace(result, ledgers=tuple(recorded))), "H-01")
    assert [f.slide for f in found] == [PROBE], found
    assert "2 texts in the highlight role, more than its budget of 1" in found[0].message, found[0].message
    # a slotted slide has the budget of its bodies together
    spec, result = _deck(tmp_path, {"slots": {"left": _example("venn"), "band": BAND}},
                         slide=dict(SLIDE, layout="split_band"), name="slots")
    assert _audit("highlight", spec, result) == []
    _edit(spec, result, lambda slide: _filled_rect(slide, 7.0, 2.0, 5.0, 0.6, _rgb("highlight"), "A third message",
                                                   _rgb("structure")))
    found = _audit("highlight", spec, result)
    assert len(found) == 1 and "3 texts in the highlight role, more than its budget of 2" in found[0].message, found
    # a text laid on a highlight fill is one too, on any slide
    for index, name in ((_probe_index(spec), PROBE), (AGENDA_INDEX, AGENDA)):
        spec, result = _deck(tmp_path, BAND, name="laid-%d" % index)
        _edit(spec, result, lambda slide: (_filled_rect(slide, 0.61, 5.2, 12.11, 0.6, _rgb("highlight")),
                                           _text_box(slide, 0.85, 5.2, 11.0, 0.6, "Laid on it", "structure")), index)
        found = _audit("highlight", spec, result)
        assert [f.slide for f in found] == [name] and "\"Laid on it\"" in found[0].message, found
    # the lines of one text are one highlight, compared as they are drawn: in a band, on the cover and the end slide,
    # and where a component writes the text in the highlight colour
    shift, matrix = _example("risk_shift"), _example("options_matrix")
    shift["notes"][0] = matrix["overall"][2] = BROKEN
    for body in (dict(BAND, text=BROKEN), shift, matrix):
        spec, result = _deck(tmp_path, body, [{"op": "replace", "path": "/meta/kicker", "value": BROKEN}],
                             name="broken-" + body["kind"])
        assert _audit("highlight", spec, result) == [], body["kind"]
    # a second column in the highlight colour is one too, read from the chart, whose labels are no text of the slide
    spec, result = _deck(tmp_path, _example("column_bar"), name="columns")
    assert _audit("highlight", spec, result) == []

    def second_column(slide) -> None:
        [chart] = [shape.chart for shape in slide.shapes if getattr(shape, "has_chart", False)]
        marked = _example("column_bar")["categories"].index(_example("column_bar")["highlight"])
        fill = chart.plots[0].series[0].points[0 if marked else 1].format.fill
        fill.solid()
        fill.fore_color.rgb = _rgb("highlight")
    _edit(spec, result, second_column)
    found = _audit("highlight", spec, result)
    assert [(f.rule, f.slide) for f in found] == [("H-01", PROBE)] and "budget of 1" in found[0].message, found
    # a highlight the slide's ledger does not record fails even when the budget has room: chevrons with no highlighted
    # step keep a budget of 1 and record none
    chevrons = json.loads((EXAMPLES / "chevrons.json").read_text(encoding="utf-8"))
    del chevrons["highlight"]
    spec, result = _deck(tmp_path, chevrons, name="chevrons")
    assert _audit("highlight", spec, result) == []
    _edit(spec, result, lambda slide: _filled_rect(slide, 0.61, 5.2, 12.11, 0.6, _rgb("highlight"),
                                                   "A second message", _rgb("structure")))
    found = _audit("highlight", spec, result)
    assert len(found) == 1 and found[0].rule == "H-01" and found[0].slide == PROBE, found
    assert "A second message" in found[0].message, found[0].message
    # and a recorded text stands for one drawn text: a second copy of the band's message fails beside such chevrons,
    # whose budget leaves room for it
    spec, result = _deck(tmp_path, {"slots": {"left": chevrons, "band": BAND}},
                         slide=dict(SLIDE, layout="split_band"), name="copied")
    assert _audit("highlight", spec, result) == []
    _edit(spec, result, lambda slide: _filled_rect(slide, 7.0, 2.0, 5.0, 0.6, _rgb("highlight"), BAND["text"],
                                                   _rgb("structure")))
    found = _audit("highlight", spec, result)
    assert [(f.rule, f.slide) for f in found] == [("H-01", PROBE)] and BAND["text"] in found[0].message, found


def test_overlapping_shapes_flagged(tmp_path):
    from pptx.util import Emu

    from ucd.draw import measure
    spec, result = _deck(tmp_path, BAND)
    assert [f for f in _audit("layout", spec, result) if f.level == "fail"] == []

    def overlap(slide):
        under = next(shape for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text == BAND["text"])
        left, top, width, height = (Emu(value).inches for value in (under.left, under.top, under.width, under.height))
        _text_box(slide, left, top, width, height, "A caption laid over the message", size=13.5, middle=True)
    _edit(spec, result, overlap)
    found = _ruled(_audit("layout", spec, result), "L-FIT")
    assert len(found) == 1 and found[0].level == "fail" and found[0].slide == PROBE, found
    assert "A caption laid over the message" in found[0].message, found[0].message
    # text that needs more height than its box gives is a fit failure too
    crowded = " ".join(["Standby ferry"] * 12)
    spec, plain = _deck(tmp_path, BAND, name="crowded")
    result = _copy(plain)
    _edit(spec, result, lambda slide: _text_box(slide, 0.61, 5.3, 3.0, 0.3, crowded))
    found = _ruled(_audit("layout", spec, result), "L-FIT")
    assert len(found) == 1 and "Standby ferry" in found[0].message, found
    # and the lines it runs past its box collide with a text below
    _edit(spec, result, lambda slide: _text_box(slide, 0.61, 5.65, 3.0, 0.3, "A note under the list"))
    found = _ruled(_audit("layout", spec, result), "L-FIT")
    assert len(found) == 2 and sum("runs into" in f.message and "A note under the list" in f.message
                                   for f in found) == 1, found
    # the frame's anchor, alignment and insets, the space between and after its lines, and bold text place each line and
    # size the room, in any shape
    far = (0.61, 5.3, 1.5, 0.3, "Far left", {})
    for boxes, expected in (
            (((0.61, 5.3, 6.0, 0.3, "Short label", {"align": "c"}), far, (3.2, 5.3, 1.5, 0.3, "Clashing", {})),
             "the text \"Clashing\" runs into the text \"Short label\""),
            (((0.61, 5.3, 6.0, 0.3, "Short label", {"align": "r"}), far, (5.6, 5.3, 1.5, 0.3, "Clashing", {})),
             "the text \"Clashing\" runs into the text \"Short label\""),
            (((0.61, 5.3, 3.0, 1.0, "Short label", {"anchor": "b"}), far, (0.61, 6.1, 3.0, 0.2, "Clashing", {})),
             "the text \"Clashing\" runs into the text \"Short label\""),
            (((0.61, 5.3, 3.0, 0.5, ["Two lines", "spaced apart"], {"spacing": 2.0}),),
             "the text \"Two lines spaced apart\" needs 0.78 in but its frame gives 0.50 in"),
            (((0.61, 5.3, 3.0, 0.5, ["Two lines", "set apart"], {"space_after": 12}),),
             "the text \"Two lines set apart\" needs 0.72 in but its frame gives 0.50 in"),
            (((0.61, 5.3, 1.55, 0.3, "Standby ferry at pier", {"bold": True}),),
             "the text \"Standby ferry at pier\" needs 0.39 in but its frame gives 0.30 in")):
        edited = _copy(plain)
        _edit(spec, edited, lambda slide: [_engine_box(slide, *box[:5], **box[5]) for box in boxes])
        assert [f.message for f in _ruled(_audit("layout", spec, edited), "L-FIT")] == [expected]
    edited = _copy(plain)  # a text that wraps only because of the insets, 0.1 in on each side
    _edit(spec, edited, lambda slide: _filled_rect(slide, 0.61, 5.3, 1.65, 0.4, _rgb("panel"), "Standby ferry at pier",
                                                   _rgb("text")))
    assert [f.message for f in _ruled(_audit("layout", spec, edited), "L-FIT")] == [
        "the text \"Standby ferry at pier\" needs 0.39 in but its frame gives 0.30 in"]
    # a source line of two lines, the most its frame and the slack hold, fits, typed or composed from the sources' names
    names = "; ".join("Harbour Line case, Exhibit %s: operating statistics" % letter for letter in "ABCD")
    assert len(measure.wrap_lines("Source: " + names, 8.6, 8)) == 2
    spec, result = _deck(tmp_path, BAND, [{"op": "replace", "path": "/sources/0/name", "value": names}], name="sources",
                         slide=dict(SLIDE, source="Source: " + names))
    assert _ruled(_audit("layout", spec, result), "L-FIT") == []
    # an allow_fit whose reason is blank allows nothing
    spec, result = _deck(tmp_path, BAND, name="blank", slide=dict(SLIDE, allow_fit={"reason": " "}))
    _edit(spec, result, lambda slide: _text_box(slide, 0.61, 5.3, 3.0, 0.3, crowded))
    assert len(_ruled(_audit("layout", spec, result), "L-FIT")) == 1
    # a slide whose allow_fit gives a reason is not held to fit, nor to the lines a text runs past its own box; two
    # texts whose lines overlap inside their own boxes still collide there
    spec, result = _deck(tmp_path, BAND, name="allowed", slide=dict(SLIDE, allow_fit={"reason": "Reference list"}))
    _edit(spec, result, lambda slide: (_text_box(slide, 0.61, 5.3, 3.0, 0.3, crowded),
                                       _text_box(slide, 0.61, 5.65, 3.0, 0.3, "A note under the list")))
    assert _ruled(_audit("layout", spec, result), "L-FIT") == []
    _edit(spec, result, overlap)
    found = _ruled(_audit("layout", spec, result), "L-FIT")
    assert len(found) == 1 and found[0].slide == PROBE, found
    assert "A caption laid over the message" in found[0].message, found[0].message


def test_content_below_6_8in_flagged(tmp_path):
    note = "Lessors quote for one season at a time."
    spec, result = _deck(tmp_path, BAND, slide=dict(SLIDE, footnotes=[note]))
    assert note in _slide_text(spec, result)
    findings = _audit("layout", spec, result)
    # the chrome below 6.8 in (footnote line, rule, source, footer, page number) is not content
    assert [f for f in findings if f.level == "fail"] == [], findings
    # a band covers far less than half the body: a warning, never a failure
    assert [(f.rule, f.level) for f in findings if f.slide == PROBE] == [("L-HALF", "warn")], findings
    # a shape may touch 6.8 in and no more, and may not cross any edge of the slide; beside the band, the shapes warn at
    # 52% of the body, however often they are stacked, and not at 57%
    for boxes, rules in ((((3.0, 6.3, 1.0, 0.5),), ["L-HALF"]), (((3.0, 6.3, 1.0, 0.52),), ["L-HALF", "L-LOW"]),
                         (((-0.5, 2.0, 1.0, 0.5),), ["L-HALF", "L-OFF"]),
                         (((3.0, -0.4, 1.0, 0.8),), ["L-HALF", "L-OFF"]),
                         (((3.0, 7.0, 1.0, 0.7),), ["L-HALF", "L-LOW", "L-OFF"]),
                         (((0.61, 1.55, 12.11, 1.8),) * 3, ["L-HALF"]), (((0.61, 1.55, 12.11, 2.08),), [])):
        edited = _copy(result)
        _edit(spec, edited, lambda slide: [_filled_rect(slide, *box, _rgb("panel")) for box in boxes])
        found = _audit("layout", spec, edited)
        assert sorted(f.rule for f in found if f.slide == PROBE) == rules, (boxes, found)
    # each panel of a slotted layout is measured on its own, one the spec leaves empty too
    slots = {"p1": _example("column_bar"), "p2": BAND}
    panels, slotted = _deck(tmp_path, {"slots": slots}, slide=dict(SLIDE, layout="panels_3"), name="panels")
    found = _ruled(_audit("layout", panels, slotted), "L-HALF")
    assert [f.message for f in found] == ["the shapes cover %s panel, under 55%%" % part
                                          for part in ("22% of the p2", "0% of the p3")]
    # more room would only lower the share, so the fix asks for less of it, or for more content
    assert {f.fix for f in found} == {
        "Give the content a smaller slot or a layout with less empty space, or add the takeaway it lacks, such as one "
        "more row or a band. If you keep it, name the slide in the delivery note."}
    # three rows of figures or of icons in a panel, and four rows of a table over the whole body, fill their box: they
    # reach well down it and cover enough of it
    from ucd.audit.layout import furniture, placed
    feet = []
    for kind in ("stat_rows", "icon_rows", "what_changed"):
        body, layout = _example(kind), "full" if kind == "what_changed" else "split_50"
        rows, filled = _deck(tmp_path, body if layout == "full" else {"slots": {"left": body, "right": body}},
                             slide=dict(SLIDE, layout=layout), name=kind)
        assert _ruled(_audit("layout", rows, filled), "L-HALF") == [], kind
        _edit(rows, filled, lambda slide: feet.append(max(item.box[3] for item in placed(slide.shapes)
                                                          if not furniture(item))))
    assert all(5.9 < foot <= 6.75 for foot in feet), feet  # the body box runs from 1.55 to 6.75 in
    # a slope chart is as tall as its box, but between its rules there are only thin lines
    body = {"slots": {"left": _example("slope"), "right": BAND}}
    sloped, drawn = _deck(tmp_path, body, slide=dict(SLIDE, layout="split_60"), name="slope")
    assert [f.message.split(" of ")[1] for f in _ruled(_audit("layout", sloped, drawn), "L-HALF")] == [
        "the right panel, under 55%"]
    # levers cover little of their columns however full these are, as no shape fills the space beside a chip, so their
    # own limit is lower: a page with three measures under each lever but the last passes it, and one with a measure
    # under each lever, or with one full column beside two such, does not
    measure = {"name": "Fixed rate clause", "desc": "The rate is set for the full term.", "addresses": ["r2"]}
    for counts, told in (((3, 3, 2), []), ((1, 1, 1), ["18%"]), ((4, 1, 1), ["26%"])):
        name = "levers-%d%d%d" % counts
        levers, drawn = _deck(tmp_path, {"kind": "mitigation_levers"}, [
            {"op": "replace", "path": "/registers/levers/%d/items" % k, "value": [measure] * count}
            for k, count in enumerate(counts)], name=name)
        assert [f.message for f in _ruled(_audit("layout", levers, drawn), "L-HALF")] == [
            "the shapes cover %s of the body, under 30%%" % share for share in told], name
    # the same holds in a panel that levers fill, and the panel beside it keeps its own limit
    held = [{"op": "replace", "path": "/registers/levers/%d/items" % k, "value": [measure] * 3} for k in range(3)]
    levers, drawn = _deck(tmp_path, {"slots": {"left": {"kind": "mitigation_levers"}, "right": BAND}}, held,
                          name="levers-panel", slide=dict(SLIDE, layout="split_60"))
    assert [f.message.split(", ")[1] for f in _ruled(_audit("layout", levers, drawn), "L-HALF")] == ["under 55%"]

    def misplace(slide):
        _filled_rect(slide, 0.61, 6.5, 2.0, 0.6, _rgb("panel"))
        _filled_rect(slide, 12.5, 2.0, 1.5, 0.5, _rgb("panel"))
        # wholly under the bottom rule, but not one of the rule, source line, footer and page number chrome draws
        _text_box(slide, 4.5, 7.1, 3.0, 0.3, "A caption under the rule")
    _edit(spec, result, misplace)
    found = [f for f in _audit("layout", spec, result) if f.level == "fail"]
    failed = sorted((f.rule, f.slide) for f in found)
    assert failed == [("L-LOW", PROBE), ("L-LOW", PROBE), ("L-OFF", PROBE)], found
    assert sum("A caption under the rule" in f.message for f in found if f.rule == "L-LOW") == 1, found


def test_off_palette_colour_flagged(tmp_path):
    from pptx.dml.color import RGBColor
    from pptx.enum.dml import MSO_THEME_COLOR
    from pptx.enum.shapes import MSO_CONNECTOR
    from pptx.oxml.ns import qn
    from pptx.util import Inches
    spec, result = _deck(tmp_path, BAND)
    assert _audit("palette", spec, result) == []

    def recolour(slide):
        shape = _filled_rect(slide, 0.61, 5.3, 2.0, 0.6, RGBColor.from_string("123456"))
        shape.line.color.rgb = RGBColor.from_string("654321")
        box = _text_box(slide, 3.0, 5.3, 4.0, 0.4, "Off the palette")
        box.text_frame.paragraphs[0].runs[0].font.color.rgb = RGBColor.from_string("ABCDEF")
        _filled_rect(slide, 0.61, 6.0, 2.0, 0.6, RGBColor.from_string("123456"))  # a colour is reported once a slide
    _edit(spec, result, recolour)
    found = _ruled(_audit("palette", spec, result), "C-01")
    assert len(found) == 3 and all(f.level == "fail" and f.slide == PROBE for f in found), found
    for colour in ("123456", "654321", "ABCDEF"):
        assert sum(colour in f.message for f in found) == 1, (colour, found)
    # a chart's colours are read too, and a colour written as a theme colour names none of the roles
    spec, result = _deck(tmp_path, _example("waterfall"), name="chart")

    def scheme(slide):
        chart = next(shape.chart for shape in slide.shapes if getattr(shape, "has_chart", False))
        chart.plots[0].series[1].points[0].format.fill.fore_color.theme_color = MSO_THEME_COLOR.ACCENT_2
        chart.value_axis.format.line.color.rgb = RGBColor.from_string("00FF00")
        line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(1), Inches(6), Inches(3), Inches(6))
        line._element.remove(line._element.find(qn("p:style")))
        line.line.color.theme_color = MSO_THEME_COLOR.ACCENT_1
    _edit(spec, result, scheme)
    found = [f.message.split(" is not one")[0].replace("Connector", "the line").rstrip(" 0123456789")
             for f in _ruled(_audit("palette", spec, result), "C-01")]
    assert sorted(found) == ["the fill colour schemeClr accent2 of a chart", "the line colour 00FF00 of a chart",
                             "the line colour schemeClr accent1 of the line"], found
    # build.py hands its audits the theme it drew with: --theme jc over a meta.theme no theme file holds builds final
    out = tmp_path / "themed" / "harbour.pptx"
    run, summary = _build(_case(tmp_path / "pastel", [{"op": "replace", "path": "/meta/theme", "value": "pastel"}]),
                          "--theme", "jc", "--out", out)
    assert run.returncode == 0, run.stderr
    assert summary["ok"] is True and summary["pptx"] == str(out) and summary["audit_fails"] == 0, summary
    assert summary["audits"] == [], summary
    assert "WARN L-HALF " in run.stderr, run.stderr  # a warning of the audits keeps nothing back, and is still printed


def test_file_link_flagged(tmp_path):
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    spec, result = _deck(tmp_path, BAND)
    assert _audit("links", spec, result) == []
    targets = ("file:///Users/someone/notes.txt", "javascript:alert(1)", "smb://harbour/share",
               "\\\\harbour\\share\\fleet.xlsx", "FILE:///Users/someone/plan.txt", "JavaScript:alert(2)",
               " file:///Users/someone/spaced.txt", "https://example.org/harbour-line",
               "https://example.org/profile:2030")

    def link(slide):
        box = _text_box(slide, 0.61, 5.3, 6.0, 0.4, "Links")
        paragraph = box.text_frame.paragraphs[0]
        for target in targets:
            run = paragraph.add_run()
            run.text = " see this"
            run.hyperlink.address = target
    _edit(spec, result, link)
    found = _audit("links", spec, result)
    assert len(found) == 7 and all(f.rule == "K-01" and f.slide == PROBE for f in found), found
    for target in targets[:7]:
        assert sum("'%s'" % target in f.message for f in found) == 1, (target, found)
    assert not any("example.org" in f.message for f in found)
    # a link in the notes counts, and so does one on a navigation slide, which has no pointer
    spec, result = _deck(tmp_path, BAND, name="notes")
    _edit(spec, result, lambda slide: slide.notes_slide.part.relate_to("file:///notes.txt", RT.HYPERLINK, True))
    _edit(spec, result, lambda slide: slide.part.relate_to("file:///rows.txt", RT.HYPERLINK, True), index=1)
    found = _audit("links", spec, result)
    assert [(f.slide, f.pointer) for f in found] == [("slide 2 (exec summary)", ""), (PROBE, "/slides/0")], found


def test_low_contrast_text_on_fill_flagged(tmp_path):
    from pptx.enum.dml import MSO_FILL
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from pptx.util import Emu
    spec, result = _deck(tmp_path, BAND)
    assert _audit("palette", spec, result) == []
    _edit(spec, result, lambda slide: _filled_rect(slide, 0.61, 5.3, 4.0, 0.5, _rgb("highlight"), "Hard to read",
                                                   _rgb("inverse")))
    found = _audit("palette", spec, result)
    assert len(found) == 1 and found[0].rule == "C-02" and found[0].slide == PROBE, found
    assert "Hard to read" in found[0].message, found[0].message

    # a text box takes the fill of the topmost filled shape under its centre, here the band; on the bare slide
    # background its text is out of scope
    def lay_over(slide):
        band = next(shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE
                    and shape.fill.type == MSO_FILL.SOLID and shape.fill.fore_color.rgb == _rgb("highlight")
                    and not shape.text_frame.text)
        _text_box(slide, Emu(band.left).inches + 6.0, Emu(band.top).inches, 3.0, 0.3, "White on the band",
                  role="inverse")
        _text_box(slide, 8.0, 5.3, 3.0, 0.3, "White on the page", role="inverse")
    _edit(spec, result, lay_over)
    found = _ruled(_audit("palette", spec, result), "C-02")
    assert len(found) == 2 and any("White on the band" in f.message for f in found), found
    assert not any("White on the page" in f.message for f in found)
    # the floor is 4.5, the fill is that of the topmost shape drawn under the text's centre, and every run is read
    spec, result = _deck(tmp_path, BAND, name="floor")
    dark, pale = (0.61, 5.2, 4.0, 1.0, "structure"), (1.0, 5.4, 3.0, 0.6, "panel")
    for before, texts, after, expected in (
            ((pale[:4] + ("inverse",),), (("Muted on white", 1.2, "muted"),), (), ["7F7F7F on FFFFFF"]),
            ((dark, pale), (("White on the pale one", 1.2, "inverse"),), (), ["FFFFFF on F2F2F2"]),
            ((dark,), (("White under the pale one", 1.2, "inverse"),), (pale,), []),
            ((pale,), (("White from outside", 0.3, "inverse"),), (), ["FFFFFF on F2F2F2"]),
            ((pale,), (("Black then ", 1.2, "text"), ("white", 1.2, "inverse")), (), ["FFFFFF on F2F2F2"])):
        def lay(slide):
            for x, y, w, h, role in before:
                _filled_rect(slide, x, y, w, h, _rgb(role))
            box = _text_box(slide, texts[0][1], 5.5, 2.5, 0.3, texts[0][0], role=texts[0][2])
            for text, _, role in texts[1:]:
                run = box.text_frame.paragraphs[0].add_run()
                run.text, run.font.color.rgb = text, _rgb(role)
            for x, y, w, h, role in after:
                _filled_rect(slide, x, y, w, h, _rgb(role))
        edited = _copy(result)
        _edit(spec, edited, lay)
        found = _ruled(_audit("palette", spec, edited), "C-02")
        assert [f.message.split("\" in ")[1].split(" has a")[0] for f in found] == expected, (texts, found)
