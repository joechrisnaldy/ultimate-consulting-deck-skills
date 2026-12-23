"""The case components: a risk table, mitigation levers and a residual table draw their rows from registers.risks and
registers.levers, never from copies in the body. The lever chips name the risks each measure addresses by
their place in the risks register, as the risk table numbers them; a register too long for its box reports a fit
warning that keeps the file a draft; a residual rating above the inherent one shows its note; and A-02, A-04, A-12 and
the compiler's notes count what these kinds draw of the register rows, and nothing else of them.

The kinds draw against base-case's registers, in the body box unless a test names another, as the compiler hands a body
over.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.enum.dml import MSO_FILL
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Emu

TESTS = Path(__file__).resolve().parent
BASE = TESTS / "fixtures" / "base-case"
SCRIPTS = TESTS.parent / "skills" / "ultimate-consulting-deck" / "scripts"
EXAMPLES = SCRIPTS / "ucd" / "components" / "examples"
BUILD_PY = SCRIPTS / "build.py"
NEAR = 0.01
LOWEST_Y = 6.8  # content below this fails
TEAM_CALCULATION = "Team calculation"
ICONS = ["calendar", "lock", "shield"]
ONE_ICON = {"kind": "mitigation_levers"}  # every lever shows the same icon
# three made-up risks rated Low, so no lever has to address them (U-R2), and with no numeral in their text (D5)
MORE_RISKS = [
    {"id": "r7", "name": "Fuel prices rise", "inherent": "Low", "residual": "Low",
     "evidence": "The case gives no fuel price forecast.", "further_actions": []},
    {"id": "r8", "name": "Berth space runs short", "inherent": "Low", "residual": "Low",
     "evidence": "The harbour shares its berths with cargo ships.", "further_actions": []},
    {"id": "r9", "name": "A lessor leaves the market", "inherent": "Low", "residual": "Low",
     "evidence": "Few lessors offer ferries of this size.", "further_actions": []},
]


def _plain(value):
    """A frozen value as plain JSON data: mappings become dicts and tuples become lists."""
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _example(kind: str) -> dict:
    return json.loads((EXAMPLES / (kind + ".json")).read_text(encoding="utf-8"))


def _with_registers(spec, **registers):
    """spec with the named registers replaced."""
    import dataclasses
    from ucd.spec.freeze import freeze
    deck = _plain(spec.deck)
    deck["registers"] = dict(deck["registers"], **registers)
    return dataclasses.replace(spec, deck=freeze(deck))


def _draw(tmp_path: Path, kind: str, spec=None, body=None, box=None, ghost: bool = False):
    """Render kind's shipped example, or body when one is given, on a fresh slide in the body box, or in box, against
    base-case, or spec when one is given; with ghost, sketch it instead. Returns the deck, the slide and the ledger."""
    from ucd.components import by_kind
    from ucd.components.base import RenderCtx
    from ucd.draw.deck import Deck
    from ucd.draw.geometry import BODY
    from ucd.draw.report import Report
    from ucd.draw.theme import load_theme
    from ucd.spec.freeze import freeze
    from ucd.spec.load import load_spec
    body = freeze(_example(kind) if body is None else body)
    deck = Deck(load_theme("jc"), "Harbour Line", tmp_path / "cache", Report())
    slide = deck.new_slide()
    ctx = RenderCtx(deck=deck, slide=slide, spec=load_spec(BASE) if spec is None else spec,
                    slide_spec={"id": "case-" + kind, "status": "filled", "body": body}, page_no=1)
    draw = by_kind(kind).ghost if ghost else by_kind(kind).render
    return deck, slide, draw(ctx, body, box or BODY)


def _text(slide) -> str:
    return "\n".join(shape.text_frame.text for shape in slide.shapes if shape.has_text_frame)


def _bounds(shape) -> tuple:
    left, top = Emu(shape.left).inches, Emu(shape.top).inches
    return left, top, left + Emu(shape.width).inches, top + Emu(shape.height).inches


def _fill_rgb(shape):
    try:
        fill = shape.fill
    except AttributeError:  # pictures and connectors have no fill
        return None
    return fill.fore_color.rgb if fill.type == MSO_FILL.SOLID else None


def _chips(colour, slide) -> list:
    """(text, left, top, bottom) of each shape in the colour fill that holds a numeral, top to bottom, then left to
    right."""
    found = [(shape.text_frame.text,) + _bounds(shape)[:2] + _bounds(shape)[3:] for shape in slide.shapes
             if shape.has_text_frame and _fill_rgb(shape) == colour and shape.text_frame.text.strip().isdigit()]
    return sorted(found, key=lambda chip: (chip[2], chip[1]))


def _chips_by_item(colour, slide, names) -> dict:
    """For each item name, the chips drawn under it, before the next item of its column, left to right."""
    items = [(shape.text_frame.text,) + _bounds(shape) for shape in slide.shapes
             if shape.has_text_frame and shape.text_frame.text in names]
    assert sorted(name for name, *_ in items) == sorted(names), items
    found = {name: [] for name in names}
    for text, left, top, _ in _chips(colour, slide):
        owners = [(item_top, name) for name, x0, item_top, x1, _ in items if x0 - NEAR <= left < x1 and item_top < top]
        assert owners, (text, left, top)
        found[max(owners)[1]].append(text)
    return found


def _row(slide, name: str) -> list:
    """The texts of the shapes centred level with the text box holding name, the name's own included, left to
    right."""
    shapes = [(shape.text_frame.text,) + _bounds(shape) for shape in slide.shapes if shape.has_text_frame]
    [(_, _, top, _, bottom)] = [found for found in shapes if found[0] == name]
    middle = (top + bottom) / 2
    level = [found for found in shapes if abs((found[2] + found[4]) / 2 - middle) <= NEAR]
    return [found[0] for found in sorted(level, key=lambda found: found[1])]


def _box(slide, text: str) -> tuple:
    """The bounds of the one shape that holds text."""
    [bounds] = [_bounds(shape) for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text == text]
    return bounds


def _warned(deck) -> list:
    """(kind, label, quoted text) of each warning the drawing reported."""
    return [(warning.kind, warning.label, warning.text) for warning in deck.report.warnings]


def _runs_bold(slide, text: str) -> list:
    [shape] = [shape for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text == text]
    return [bool(run.font.bold) for paragraph in shape.text_frame.paragraphs for run in paragraph.runs]


def _patched(folder: Path, ops: list) -> Path:
    """base-case with the JSON patch ops applied, written as a deck.json alone in folder beside base-case's inputs."""
    import jsonpatch
    from ucd.spec.load import read_document
    folder.mkdir(parents=True)
    (folder / "deck.json").write_text(json.dumps(jsonpatch.apply_patch(read_document(BASE), ops)), encoding="utf-8")
    shutil.copytree(BASE / "inputs", folder / "inputs")
    return folder


def _check(folder: Path, ops: list):
    """The check run check.py makes on base-case with ops applied."""
    from ucd.checks import core
    from ucd.extract.text import ExtractIndex
    from ucd.spec.load import load_spec
    spec = load_spec(_patched(folder, ops) / "deck.json")
    result = core.run_checks(spec, core.CheckContext(extracted=ExtractIndex.for_spec(spec), only_slide=None))
    assert result.rules_run > 0 and result.crashed == (), result
    return result


def _build(*args):
    """Run build.py as the skill runs it, with OUTPUT_DIR unset."""
    env = {key: value for key, value in os.environ.items() if key != "OUTPUT_DIR"}
    return subprocess.run([sys.executable, "-I", str(BUILD_PY), *map(str, args)], cwd=TESTS.parent, env=env,
                          capture_output=True, text=True, timeout=300)


def _check_table_cells(tmp_path: Path):
    """A table cell shows its text or its point, and a chip or a pill no point. The schema leaves this to the table,
    whose message names the row and the column. A blank text beside a point shows nothing, so the point is drawn."""
    from ucd.components.base import BodyError
    from ucd.spec.validate import assemble_schema, load_fragments, validate
    schema = dict(assemble_schema(load_fragments()), **{"$ref": "#/$defs/body_table"})
    schema = {"$defs": schema["$defs"], "$ref": schema["$ref"]}
    point, shown, refused = {"data_ref": "refit_cost"}, "$12.0M", BodyError
    cells = [({"kind": "num"}, "2"), ({"kind": "num", "text": "A"}, "A"), ({"kind": "num", "point": point}, refused),
             ({"kind": "pill", "text": "High"}, "High"), ({"kind": "pill", "text": "High", "point": point}, refused)]
    for kind in ("label", "bold", "txt", "grey"):
        cells += [({"kind": kind, "text": "Refit"}, "Refit"), ({"kind": kind, "point": point}, shown),
                  ({"kind": kind, "text": "Refit", "point": point}, refused)]
        cells += [({"kind": kind, "text": blank, "point": point}, shown) for blank in ("", " ")]
    for cell, expected in cells:
        body = {"kind": "table", "columns": ["Option", "Cost"],
                "rows": [[{"kind": "txt", "text": "Lease"}] * 2, [{"kind": "txt", "text": "Buy"}, cell]]}
        assert validate(body, schema) == [], cell
        for ghost in (False, True):
            if expected is refused:
                with pytest.raises(BodyError, match="table row 2, column 2: a "):
                    _draw(tmp_path / "cells", "table", body=body, ghost=ghost)
            else:
                texts = re.split(r"\n| \| ", _text(_draw(tmp_path / "cells", "table", body=body, ghost=ghost)[1]))
                assert texts[texts.index("Buy") + 1:][:1] == [expected], (cell, texts)


def _check_what_changed(tmp_path: Path):
    """What changed draws each of its rows whole, each state under its own heading, the new one in bold."""
    from ucd.spec.load import load_spec
    from ucd.spec.numbers import render_text
    points = load_spec(BASE).points
    _, slide, _ = _draw(tmp_path / "changed", "what_changed")
    assert _row(slide, "What changed") == ["What changed", "From", "To", "Why"]
    rows = [[render_text(row[key], points) for key in ("label", "from", "to", "why")]
            for row in _example("what_changed")["rows"]]
    assert len(rows) == 4
    for row in rows:
        assert _row(slide, row[0]) == row
        assert all(_runs_bold(slide, row[2])) and not any(_runs_bold(slide, row[1])), row


def _check_tokens(tmp_path: Path, base):
    """Every text these kinds draw may hold a {token}, which the slide shows as its value."""
    a, b, c, d = "A {rev_25}", "B {cost_25}", "C {refit_cost}", "D {fuel_cut}"
    risk = dict(id="r1", inherent="High", residual="Low", name=a, evidence=b, further_actions=[c], note=d)
    lever = dict(id="lv1", name=c, addresses=["r1"], items=[{"name": a, "desc": b, "addresses": ["r1"]}])
    spec = _with_registers(base, risks=[risk], levers=[lever, lever])
    changed = {"kind": "what_changed", "rows": [{"label": a, "from": b, "to": c, "why": d}]}
    a, b, c, d = "A $48.5M", "B $44.1M", "C $12.0M", "D 35%"
    for kind, body, shown in (("risk_table", None, (a, b)), ("residual_table", None, (a, c, d)),
                              ("mitigation_levers", ONE_ICON, (a, b, c + " (1)")),
                              ("what_changed", changed, (a, b, c, d))):
        text = _text(_draw(tmp_path / ("tokens-" + kind), kind, spec=spec, body=body)[1])
        assert set(shown) <= set(text.split("\n")) and "{" not in text, (kind, text)


def _check_ghosts(tmp_path: Path):
    """Each kind's ghost lists what the slide will draw."""
    for kind, line in (
            ("risk_table", "Emission limits tighten in 2030: High"),
            ("residual_table", "Emission limits tighten in 2030: Medium after action"),
            ("mitigation_levers", "Match the lease term to the 2030 limits: End the lease in 2029"),
            ("what_changed", "Emission rules: from No limit on ferry emissions to Tighter limits from 2030")):
        text = _text(_draw(tmp_path / ("ghost-" + kind), kind, ghost=True)[1])
        assert line in text.split("\n"), (kind, text)


def _noted(texts: list, lead: str) -> list:
    """(page, what follows lead on its line) for each line of the deck's text that holds lead."""
    return [(page, line.partition(lead)[2]) for page, text in enumerate(texts, start=1) for line in text.split("\n")
            if lead in line]


def _check_notes(tmp_path: Path):
    """Each register kind's slide, whether the kind fills it or sits in a slot, earns the notes and the tag of the
    numbers in the fields it draws, and of no others. A risk shift, which names its risks by id, shows their names."""
    from ucd.compile.compiler import compile_deck
    from ucd.draw.theme import load_theme
    from ucd.spec.load import load_spec
    derived = {"value": 8.8, "unit": "$M", "decimals": 1, "period": "first year", "source_id": "src-calc",
               "calc": "refit_cost - lease_cost", "derived_from": ["refit_cost", "lease_cost"]}
    points = [dict(derived, id=dp_id, label=label) for dp_id, label in (
        ("in_evidence", "Saving in evidence"), ("in_action", "Saving in action"), ("in_note", "Saving in note"),
        ("in_desc", "Saving in measure"))]
    points.append({"id": "limit_cut", "label": "Cut in the limit", "value": 20, "unit": "%", "source_id": "src-web"})
    band = {"kind": "band", "text": "The lease keeps cash free"}
    ops = [{"op": "add", "path": "/sources/-", "value": source} for source in (
        {"id": "src-calc", "kind": "derived", "name": "Calculations"},
        {"id": "src-web", "kind": "web", "name": "Harbour notice", "tier": "T1", "url": "https://example.org/notice"})]
    ops += [{"op": "add", "path": "/data_points/-", "value": point} for point in points]
    ops += [{"op": "add", "path": path, "value": value} for path, value in (
        ("/registers/risks/1/evidence", "The lease keeps {in_evidence} free."),
        ("/registers/risks/0/further_actions/0", "Set {in_action} aside."),
        ("/registers/risks/0/note", "The case leaves out {in_note}."),
        ("/registers/levers/0/items/0/desc", "This keeps {in_desc} after a {limit_cut} cut."),
        ("/slides/2/body", {"kind": "risk_shift", "risks": ["r2"]}), ("/slides/1/layout", "split_50"),
        ("/slides/1/body", {"slots": {"left": band, "right": {"kind": "mitigation_levers"}}}),
        ("/slides/3/body", {"kind": "risk_table"}), ("/slides/4/body", {"kind": "mitigation_levers"}),
        ("/slides/5/body", {"kind": "residual_table"}))]
    ops.append({"op": "remove", "path": "/registers/levers/2"})  # two levers fit a slot of split_50
    folder = _patched(tmp_path / "notes", ops)
    out = tmp_path / "notes-out" / "harbour.pptx"
    compile_deck(load_spec(folder / "deck.json"), load_theme("jc"), out, folder / ".ucd-cache", draft=False)
    texts = [_text(slide) for slide in Presentation(str(out)).slides]
    # choice-refit is page 6, risk-insurance 9, risk-levers 10 and risk-standby 11; choice-verdict, page 7, draws the
    # risk whose evidence holds a number, but not its evidence, so it earns no note
    assert "Lease rates rise at renewal" in texts[6] and "The lease keeps" not in texts[6]
    assert _noted(texts, TEAM_CALCULATION + ": ") == [
        (6, "Saving in measure."), (9, "Saving in evidence."), (10, "Saving in measure."),
        (11, "Saving in action; Saving in note.")]
    assert [page for page, _ in _noted(texts, "Outside the case")] == [6, 10]


def test_case_components_read_registers_not_body_copies(tmp_path):
    from ucd.spec.load import load_spec
    base = load_spec(BASE)
    risks = _plain(base.deck["registers"]["risks"])
    levers = _plain(base.deck["registers"]["levers"])
    old_risk, new_risk = risks[0]["name"], "Harbour rules tighten sooner than planned"
    old_lever, new_lever = levers[0]["name"], "Time the lease to the new rules"
    renamed = _with_registers(base, risks=[dict(risks[0], name=new_risk)] + risks[1:],
                              levers=[dict(levers[0], name=new_lever)] + levers[1:])
    from ucd.spec.validate import load_fragments, validate
    for kind, old, new in (("risk_table", old_risk, new_risk), ("residual_table", old_risk, new_risk),
                           ("mitigation_levers", old_lever, new_lever)):
        # the body holds no copy of the register's rows, and the schema refuses one, which no slide would show
        assert set(_example(kind)) <= {"kind", "icons"}
        assert validate(_example(kind), load_fragments()[kind]) == []
        for copy in ("rows", "risks", "levers"):
            assert validate(dict(_example(kind), **{copy: []}), load_fragments()[kind]) != [], (kind, copy)
        before = _text(_draw(tmp_path / kind / "before", kind)[1])
        after = _text(_draw(tmp_path / kind / "after", kind, spec=renamed)[1])
        assert old in before and new not in before, (kind, before)
        assert new in after and old not in after, (kind, after)
    # every row of the register is drawn: one numbered row per risk
    deck, slide, ledger = _draw(tmp_path / "rows", "risk_table")
    chips = _chips(deck.theme.rgb("highlight"), slide)
    assert [chip[0] for chip in chips] == [str(k) for k in range(1, len(risks) + 1)], chips
    assert ledger.structural == frozenset(chip[0] for chip in chips)
    # in each row the risk's name, its evidence and its rating before action, under the heading that says so
    assert _row(slide, "Risk") == ["#", "Risk", "Evidence", "Before action"]
    for k, risk in enumerate(risks, start=1):
        assert _row(slide, risk["name"]) == [str(k), risk["name"], risk["evidence"], risk["inherent"]]
    # a derived point's {token} in the case evidence of one risk is a number the risk table slide shows, so that slide,
    # and only that slide, earns the team calculation note
    from ucd.compile.compiler import compile_deck
    from ucd.draw.theme import load_theme
    ops = [
        {"op": "add", "path": "/sources/-", "value": {"id": "src-calc", "kind": "derived", "name": "Calculations"}},
        {"op": "add", "path": "/data_points/-", "value": {
            "id": "lease_saving", "label": "Cash kept by leasing in the first year", "value": 8.8, "unit": "$M",
            "decimals": 1, "period": "first year", "source_id": "src-calc", "calc": "refit_cost - lease_cost",
            "derived_from": ["refit_cost", "lease_cost"]}},
        {"op": "replace", "path": "/registers/risks/1/evidence",
         "value": "The lease keeps {lease_saving} free but sets no terms for its renewal."},
        {"op": "replace", "path": "/slides/3/body", "value": {"kind": "risk_table"}},
    ]
    folder = _patched(tmp_path / "derived", ops)
    spec = load_spec(folder / "deck.json")
    out = tmp_path / "derived-out" / "harbour.pptx"
    compile_deck(spec, load_theme("jc"), out, folder / ".ucd-cache", draft=False)
    texts = [_text(slide) for slide in Presentation(str(out)).slides]
    [position] = [k for k, text in enumerate(texts) if "The lease keeps $8.8M free" in text]
    assert old_risk in texts[position], "the slide that shows the number is the risk table"
    assert [k for k, text in enumerate(texts) if TEAM_CALCULATION in text] == [position]
    assert "Team calculation: Cash kept by leasing in the first year." in texts[position]
    _check_notes(tmp_path)
    _check_what_changed(tmp_path)
    _check_tokens(tmp_path, base)
    _check_ghosts(tmp_path)
    _check_table_cells(tmp_path)


def test_lever_chips_match_addressed_risks(tmp_path):
    from ucd.components.base import BodyError
    from ucd.spec.load import load_spec
    base = load_spec(BASE)
    levers = _plain(base.deck["registers"]["levers"])
    risks = _plain(base.deck["registers"]["risks"])
    second = {"name": "Sign before the rules are final", "desc": "The terms are fixed while the rules settle.",
              "addresses": ["r5", "r1"]}
    levers[0] = dict(levers[0], items=levers[0]["items"] + [second])
    spec = _with_registers(base, levers=levers)
    names = ["End the lease in 2029", second["name"], "Fixed rate clause", "Hold one older ferry"]
    deck, slide, ledger = _draw(tmp_path / "chips", "mitigation_levers", spec=spec)
    highlight = deck.theme.rgb("highlight")
    # each measure carries one chip per risk it addresses, numbered by the risk's place in the risks register (r1 is 1,
    # r2 is 2, r5 is 5), lowest first
    assert _chips_by_item(highlight, slide, names) == {
        names[0]: ["1"], names[1]: ["1", "5"], names[2]: ["2"], names[3]: ["5"]}
    # each column's header names its lever and counts its measures; the chips and the counts are structural numerals
    text = _text(slide)
    assert all("%s (%d)" % (lever["name"], len(lever["items"])) in text for lever in levers), text
    assert ledger.structural == frozenset({"1", "2", "5"}) and ledger.highlights == ()
    # the numbers follow the register: with r5 listed first it is risk 1, as the risk table then numbers it
    reordered = _with_registers(spec, risks=[risks[4]] + risks[:4] + risks[5:])
    deck, slide, _ = _draw(tmp_path / "reordered", "mitigation_levers", spec=reordered)
    assert _chips_by_item(highlight, slide, names) == {
        names[0]: ["2"], names[1]: ["1", "2"], names[2]: ["3"], names[3]: ["1"]}
    deck, slide, _ = _draw(tmp_path / "reordered-table", "risk_table", spec=reordered)
    assert _row(slide, risks[4]["name"])[:2] == ["1", risks[4]["name"]]
    assert _row(slide, risks[0]["name"])[:2] == ["2", risks[0]["name"]]
    # each lever's header is a filled rect holding the lever's own icon, the body's in register order; each measure's
    # description is drawn under its name, and a measure starts below the chips of the one above it
    structure = deck.theme.rgb("structure")
    icons = {}
    for name, body in (("own", {"kind": "mitigation_levers", "icons": ICONS}),
                       ("twice", {"kind": "mitigation_levers", "icons": ["calendar", "shield", "shield"]}),
                       ("default", ONE_ICON)):
        deck, slide, _ = _draw(tmp_path / ("icons-" + name), "mitigation_levers", spec=spec, body=body)
        pictures = sorted((shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE),
                          key=lambda shape: shape.left)
        icons[name] = [picture.image.sha1 for picture in pictures]
        for lever, picture in zip(levers, pictures):
            left, top, right, bottom = _bounds(picture)
            head = _box(slide, "%s (%d)" % (lever["name"], len(lever["items"])))
            assert any(_fill_rgb(shape) == structure and x0 <= left and right < head[0] and head[2] <= x1 + NEAR
                       and y0 <= min(top, head[1]) and max(bottom, head[3]) <= y1 + NEAR
                       for shape in slide.shapes for x0, y0, x1, y1 in [_bounds(shape)]), lever["name"]
    calendar, lock, shield = icons["own"]
    assert len({calendar, lock, shield}) == 3 and icons["twice"] == [calendar, shield, shield]
    assert icons["default"] == [shield] * 3
    for item in (item for lever in levers for item in lever["items"]):
        assert _box(slide, item["desc"])[1] >= _box(slide, item["name"])[3], item["name"]
    first_chips = [bottom for text, _, top, bottom in _chips(highlight, slide) if top < _box(slide, second["name"])[1]]
    assert len(first_chips) == 3 and _box(slide, second["name"])[1] >= max(first_chips)
    with pytest.raises(BodyError, match="one icon per lever"):
        _draw(tmp_path / "two-icons", "mitigation_levers", body={"kind": "mitigation_levers", "icons": ICONS[:2]})
    # two to four levers are drawn, and one or five refused; past nine risks the chips still run by number, not as text
    for count, drawn in ((1, False), (2, True), (4, True), (5, False)):
        some = _with_registers(base, levers=(levers + levers)[:count])
        if drawn:
            deck, _, _ = _draw(tmp_path / str(count), "mitigation_levers", spec=some, body=ONE_ICON)
            assert _warned(deck) == [], count
        else:
            with pytest.raises(BodyError, match="2 to 4"):
                _draw(tmp_path / str(count), "mitigation_levers", spec=some, body=ONE_ICON)
    twelve = risks + [dict(risk, id="x%d" % k) for k, risk in enumerate(risks)]
    levers[2] = dict(levers[2], items=[dict(levers[2]["items"][0], addresses=["x5", "x3", "r2"])])
    _, slide, _ = _draw(tmp_path / "twelve", "mitigation_levers",
                        spec=_with_registers(base, risks=twelve, levers=levers))
    assert _chips_by_item(highlight, slide, names)[names[3]] == ["2", "10", "12"]
    # a measure that addresses a risk the register does not hold has no number to show, so it is refused
    levers[1] = dict(levers[1], items=[dict(levers[1]["items"][0], addresses=["r2", "r9"])])
    with pytest.raises(BodyError, match="r9"):
        _draw(tmp_path / "unknown", "mitigation_levers", spec=_with_registers(base, levers=levers))


def _check_fit(tmp_path: Path):
    """What each kind warns of when its rows or its columns need more height than the box, and what it draws when they
    do not; the heights are the same on every Python."""
    from ucd.compile.layouts import LAYOUTS
    from ucd.draw.geometry import BODY
    from ucd.spec.load import load_spec
    base = load_spec(BASE)
    risks, levers = _plain(base.deck["registers"]["risks"]), _plain(base.deck["registers"]["levers"])
    nine, rows = _with_registers(base, risks=risks + MORE_RISKS), _example("what_changed")["rows"]
    counts = "9 rows; the box holds 8"
    for kind, spec, body in (("residual_table", nine, None),
                             ("what_changed", base, {"kind": "what_changed", "rows": (rows * 3)[:9]})):
        assert _warned(_draw(tmp_path / ("nine-" + kind), kind, spec=spec, body=body)[0]) == [
            ("fit", kind + ":", counts)]
    # rows that text makes too tall quote the first one, which can be cut
    long = "The harbour authority will tighten the limits on every vessel in the fleet from 2030. "
    deck, _, _ = _draw(tmp_path / "wordy", "risk_table", spec=_with_registers(
        base, risks=[dict(risk, evidence=long * 5) for risk in risks]))
    assert [found for found in _warned(deck) if found[1]] == [("fit", "risk_table:", risks[0]["name"])]
    # the six rows in the short band of split_band need the same height on every Python, so the warning states the same
    # share: adding the heights with sum() gives 75 on Python 3.10, the only version where this can fail
    deck, _, _ = _draw(tmp_path / "band", "risk_table", box=LAYOUTS["split_band"](BODY)["band"])
    assert [w.cut_pct for w in deck.report.warnings if w.label == "risk_table:"] == [76], deck.report.warnings
    # one long cell makes its own row taller, and the other rows give way inside the box
    deck, slide, _ = _draw(tmp_path / "long", "risk_table", spec=_with_registers(
        base, risks=[dict(risks[0], evidence=(long * 8).strip())] + risks[1:]))
    heights = [bottom - top for _, top, _, bottom in (_box(slide, risk["name"]) for risk in risks)]
    assert _warned(deck) == [] and heights[0] > 2 * max(heights[1:]), heights
    assert max(_bounds(shape)[3] for shape in slide.shapes) <= BODY.y + BODY.h + NEAR
    # the tallest column of measures is the one a warning names, wherever it stands
    tall = [dict(levers[0], items=levers[0]["items"] * 5)] + levers[1:]
    for name, order in (("first", tall), ("last", tall[::-1])):
        deck, _, _ = _draw(tmp_path / name, "mitigation_levers", spec=_with_registers(base, levers=order))
        assert _warned(deck) == [("fit", "mitigation_levers:", "%s (5)" % levers[0]["name"])], name
    # three columns fit the wider slot of split_55, which is a hair under three times their least width
    deck, _, _ = _draw(tmp_path / "split", "mitigation_levers", box=LAYOUTS["split_55"](BODY)["left"])
    assert _warned(deck) == []
    # row heights are added without the rounding that differs between Python versions: six short rows stand on the same
    # EMU everywhere, and seven even rows of a table fill the box with no warning
    short = _with_registers(base, risks=[dict(risk, name="Risk %d" % k, evidence="None.")
                                         for k, risk in enumerate(risks)])
    _, slide, _ = _draw(tmp_path / "short", "risk_table", spec=short, box=LAYOUTS["split_band"](BODY)["left"])
    tops = [shape.top for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text.startswith("Risk ")]
    assert tops == [1920239, 2453640, 2987040, 3520440, 4053840, 4587240], tops
    cells = [{"kind": "bold", "text": "Refit"}, {"kind": "txt", "text": "No"}]
    deck, _, _ = _draw(tmp_path / "seven", "table", body={"kind": "table", "columns": ["Option", "Meets the limits"],
                                                          "rows": [cells] * 7})
    assert _warned(deck) == []


def _check_refusals(tmp_path: Path):
    """An empty register has no rows to draw and a narrow box no room for the columns: each is refused, while a
    register of one risk is drawn."""
    from ucd.components.base import BodyError
    from ucd.draw.geometry import BODY, Box
    from ucd.spec.load import load_spec
    base = load_spec(BASE)
    [risk, *_] = _plain(base.deck["registers"]["risks"])
    for kind in ("risk_table", "residual_table", "mitigation_levers"):
        with pytest.raises(BodyError, match="wide"):
            _draw(tmp_path / ("narrow-" + kind), kind, box=Box(BODY.x, BODY.y, 2.5, BODY.h))
        if kind != "mitigation_levers":
            with pytest.raises(BodyError, match="holds no risks"):
                _draw(tmp_path / ("empty-" + kind), kind, spec=_with_registers(base, risks=[]))
            deck, slide, _ = _draw(tmp_path / ("one-" + kind), kind, spec=_with_registers(base, risks=[risk]))
            assert _warned(deck) == [] and risk["name"] in _row(slide, risk["name"]), kind


def test_risk_table_nine_risks_reports_fit(tmp_path):
    from ucd.draw.geometry import BODY
    table = {"op": "replace", "path": "/slides/3/body", "value": {"kind": "risk_table"}}
    # eight risks fit the body box, and the deck is built as final
    eight = _patched(tmp_path / "eight", [table] + [
        {"op": "add", "path": "/registers/risks/-", "value": risk} for risk in MORE_RISKS[:2]])
    run = _build(eight, "--out", tmp_path / "eight-out" / "harbour.pptx")
    assert run.returncode == 0, run.stderr
    assert "FIT" not in run.stderr, run.stderr
    # nine need more height than the box gives: a fit warning names the slide and how much to cut, and keeps the file a
    # draft
    nine = _patched(tmp_path / "nine", [table] + [
        {"op": "add", "path": "/registers/risks/-", "value": risk} for risk in MORE_RISKS])
    out = tmp_path / "nine-out" / "harbour.pptx"
    run = _build(nine, "--out", out)
    assert run.returncode == 1, run.stderr
    fits = re.findall(r"^FAIL FIT slide (\d+) \(risk-insurance\) risk_table: .+: cut about (\d+)%$", run.stderr,
                      re.MULTILINE)
    assert len(fits) == 1 and int(fits[0][1]) >= 1, run.stderr
    assert len([line for line in run.stderr.splitlines() if " FIT " in line]) == 1, run.stderr
    summary = json.loads(run.stdout.splitlines()[-1])
    assert summary["fails"] == 0 and summary["fit_blocking"] == 1, summary
    assert sorted(path.name for path in out.parent.iterdir()) == ["harbour.DRAFT.pptx"]
    # rather than overlapping shapes: the rows close up inside the body box, every chip apart from the next
    # no text can be cut to make nine rows fit, so the warning gives the two counts and quotes no row
    assert " risk_table: 9 rows; the box holds 8: cut about " in run.stderr, run.stderr
    slide = Presentation(str(out.with_name("harbour.DRAFT.pptx"))).slides[int(fits[0][0]) - 1]
    drawn = [_bounds(shape) for shape in slide.shapes if BODY.y - NEAR <= _bounds(shape)[1] < LOWEST_Y]
    assert drawn and all(bottom <= BODY.y + BODY.h + NEAR for _, _, _, bottom in drawn), drawn
    from ucd.draw.theme import load_theme
    chips = _chips(load_theme("jc").rgb("highlight"), slide)
    assert [chip[0] for chip in chips] == [str(k) for k in range(1, 10)], chips
    assert all(below[2] >= above[3] - NEAR for above, below in zip(chips, chips[1:])), chips
    _check_fit(tmp_path)
    _check_refusals(tmp_path)


def test_residual_above_inherent_shows_note(tmp_path):
    from ucd.spec.load import load_spec
    base = load_spec(BASE)
    risks = _plain(base.deck["registers"]["risks"])
    why = "Insurers may refuse cover on vessels this old."
    rising = dict(risks[2], residual="High", note=why)  # r3 is rated Medium before action
    deck, slide, _ = _draw(tmp_path / "rises", "residual_table",
                           spec=_with_registers(base, risks=risks[:2] + [rising] + risks[3:]))
    # each row shows the risk, its further actions, its rating after action and its note, in that order
    assert _row(slide, "Risk") == ["Risk", "Further actions", "After action", "Note"]
    row = _row(slide, rising["name"])
    assert len(row) == 4 and row[2] == "High", row
    # the rise shows beside its reason: the note names the rating before action, and is set in bold
    assert why in row[3] and "Medium" in row[3] and row[3] != why, row
    assert _runs_bold(slide, row[3]) and all(_runs_bold(slide, row[3])), row
    # a note on a risk that does not rise shows as the register writes it, not in bold; a risk with no note shows none
    outside = _row(slide, risks[3]["name"])
    assert outside[2] == risks[3]["residual"] and outside[3] == risks[3]["note"], outside
    assert not any(_runs_bold(slide, outside[3]))
    first = _row(slide, risks[0]["name"])
    assert first == [risks[0]["name"], risks[0]["further_actions"][0], risks[0]["residual"], ""], first
    # each further action takes a line of its own, and a risk with none says so
    actions = risks[0]["further_actions"] + ["Agree a return clause with the lessor."]
    _, slide, _ = _draw(tmp_path / "actions", "residual_table", spec=_with_registers(
        base, risks=[dict(risks[0], further_actions=actions + [" "]), dict(risks[1], further_actions=[])] + risks[2:]))
    assert _row(slide, risks[0]["name"])[1] == "\n".join(actions)
    assert _row(slide, risks[1]["name"])[1] == "No further action"
    # a rise with no note, which U-R3 fails, still shows that the rating rose
    bare = {key: value for key, value in rising.items() if key != "note"}
    deck, slide, _ = _draw(tmp_path / "bare", "residual_table",
                           spec=_with_registers(base, risks=risks[:2] + [bare] + risks[3:]))
    row = _row(slide, rising["name"])
    assert row[2] == "High" and "Medium" in row[3], row


def test_count_word_counts_register_rows(tmp_path):
    def found(name: str, ops: list, rule: str) -> list:
        return [(f.slide, f.pointer, f.message) for f in _check(tmp_path / name, ops).findings if f.rule == rule]

    def count(index: int, value: int) -> dict:
        return {"op": "add", "path": "/slides/%d/count_word" % index, "value": value}
    risk_table = {"op": "replace", "path": "/slides/3/body", "value": {"kind": "risk_table"}}
    residual = {"op": "replace", "path": "/slides/3/body", "value": {"kind": "residual_table"}}
    levers = {"op": "replace", "path": "/slides/4/body", "value": {"kind": "mitigation_levers", "icons": ICONS}}
    # a risk table or a residual table draws every risk in the register, six in base-case; mitigation levers draw
    # every lever, three
    for body, index, rows, slide_id in ((risk_table, 3, 6, "risk-insurance"), (residual, 3, 6, "risk-insurance"),
                                        (levers, 4, 3, "risk-levers")):
        name = body["value"]["kind"]
        [(slide, pointer, message)] = found(name + "-off", [body, count(index, rows - 1)], "A-04")
        assert (slide, pointer) == (slide_id, "/slides/%d/count_word" % index), message
        assert "%d" % rows in message and ("risks" if rows == 6 else "levers") in message, message
        assert found(name + "-on", [body, count(index, rows)], "A-04") == []
    # A-12 measures the slide with the register's rows: a filled risk table over six risks reads as finished, and the
    # same slide over an empty register is thin
    assert found("rows", [risk_table], "A-12") == []
    [(slide, pointer, message)] = found("no-rows", [risk_table, {"op": "replace", "path": "/registers/risks",
                                                                 "value": []}], "A-12")
    assert (slide, pointer) == ("risk-insurance", "/slides/3") and "under" in message, message
    assert found("residual-rows", [residual], "A-12") == []
    # A-02 and A-04 know what each kind draws, in the whole body or in a slot: the fields it shows of its rows, with
    # their {tokens}, and the words it adds to them. A field it leaves out, an icon's name, or the id of a risk that a
    # measure addresses, which the slide shows as a number, is not on the slide
    texts = [{"op": "add", "path": path, "value": value} for path, value in (
        ("/registers/risks/0/evidence", "A refit lasts {refit_life}."),
        ("/registers/risks/1/further_actions/0", "Set {refit_cost} aside."),
        ("/registers/risks/2/residual", "High"), ("/registers/risks/2/note", "Insurers may refuse cover."),
        ("/registers/levers/0/items/0/desc", "Fuel use falls by {fuel_cut}."))]
    cases = (
        (risk_table, 3, ("A refit lasts {refit_life}", "10 years", "Leased diesel ferries match"),
         ("Set $12.0M aside", "Insurers may")),
        (residual, 3, ("Set {refit_cost} aside", "$12.0M", "Outside the scope", "No further action",
                       "Up from Medium before action: Insurers may refuse cover."), ("A refit lasts", "Up from High")),
        (levers, 4, ("Fuel use falls by {fuel_cut}", "35%", "Fix the lease rate (1)", "Fixed rate clause"),
         ("calendar", "Fix the lease rate (2)", "Ask two lessors", "r1")))
    for body, index, shown, hidden in cases:
        kind = body["value"]["kind"]
        slotted = [{"op": "add", "path": "/slides/%d/layout" % index, "value": "split_50"},
                   dict(body, value={"slots": {"left": {"kind": "band", "text": "Cash stays free"},
                                               "right": body["value"]}})]
        for place, ops in (("full", [body]), ("slot", slotted)):
            for k, phrase in enumerate(shown + hidden):
                highlight = {"op": "add", "path": "/slides/%d/highlight" % index, "value": phrase}
                missed = found("%s-%s-%d" % (kind, place, k), texts + ops + [highlight], "A-02")
                assert [pointer for _, pointer, _ in missed] == (
                    [] if phrase in shown else ["/slides/%d/highlight" % index]), (kind, place, phrase, missed)
        assert found(kind + "-slot-on", slotted + [count(index, 3 if index == 4 else 6)], "A-04") == []
        assert len(found(kind + "-slot-off", slotted + [count(index, 2)], "A-04")) == 1, kind
