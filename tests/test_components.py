"""Body components: every kind with a fixture folder meets the contract, renders its filled fixture without fit
warnings, renders its ghost fixture, and stays within its highlight budget.

A kind's fixtures are tests/fixtures/components/<kind>/filled/body.json and ghost/body.json. They draw against
base-case's data points and registers, in the body box, as frozen data, which is how the compiler hands a body over.

tests/fixtures/components/cases.json holds, by kind, what those bodies draw and what other bodies do. placed is a grid
of the filled fixture's texts, charted its chart's names and values, and sketched lines of the ghost fixture's drawing.
refused, measured and marked are cases. A case changes the filled fixture: changes sets a field, or with null leaves it
out, counts gives a list's length, its items repeating to fill it, and box is a layout's slot, or the sides that differ
from the body box. A refused case raises a BodyError with its words, a measured one reports the kind's own fit warnings
for the texts in warned, and a marked one draws exactly its texts in the highlight role. points, in $M, and risks are
what the cases need besides base-case's: r7 has r1's name, and r8 a rating outside the bands.
"""
import dataclasses
import importlib
import json
import re
import shutil
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest
from pptx.enum.dml import MSO_COLOR_TYPE, MSO_FILL
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Emu

TESTS = Path(__file__).resolve().parent
FIXTURES = TESTS / "fixtures" / "components"
BASE = TESTS / "fixtures" / "base-case"
SCRIPTS = TESTS.parent / "skills" / "ultimate-consulting-deck" / "scripts"
FRAGMENTS = SCRIPTS / "ucd" / "spec" / "schema" / "body"
EXAMPLES = SCRIPTS / "ucd" / "components" / "examples"
ICONS_FILE = TESTS.parent / "tools" / "icons.json"
KINDS = sorted(path.name for path in FIXTURES.iterdir() if path.is_dir())
CONTRAST_FLOOR = 4.5  # the floor C-02 applies to text on a fill
EDGE = 0.1  # inches a component may draw past its box, as the frame around an options matrix's winner does
LOWEST_Y = 6.8  # content below this fails
NEAR = 0.01
BUDGETS = {"band": 1, "chevrons": 1, "column_bar": 1, "four_columns": 2, "icon_rows": 0, "issue_tree": 0,
           "mitigation_levers": 0, "options_matrix": 2, "picture": 0, "plan_grid": 2, "residual_table": 0,
           "risk_shift": 1, "risk_table": 0, "slope": 2, "stack_items": 0, "stat_rows": 0, "table": 0, "venn": 1,
           "waterfall": 1, "what_changed": 0}
COUNTS = {"plan_grid": ("phases", 2, 5), "four_columns": ("columns", 3, 4), "chevrons": ("items", 2, 6),
          "slope": ("periods", 2, 2)}  # a list of the kind's body, and the fewest and most entries it may have
# the fields whose strings the code reads, as an option's id, and does not show as written
CODES = frozenset(("kind", "icon", "icons", "data_ref", "move", "rating", "win", "options", "risks", "aligns",
                   "path", "alt", "show"))
REFS = re.compile(r'"data_ref": "([a-z0-9_]+)"|\{([a-z0-9_]+)\}')  # a body's points and its {token}s


def _plain(value):
    """A frozen value as plain JSON data: mappings become dicts and tuples become lists."""
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _body(kind: str, state: str):
    from ucd.spec.freeze import freeze
    return freeze(_read(FIXTURES / kind / state / "body.json"))


def _case(kind: str, case: Mapping) -> dict:
    """The body, the box and the spec, with the points and risks of cases.json, that a case of the kind draws."""
    from ucd.compile.layouts import LAYOUTS
    from ucd.draw.geometry import BODY
    from ucd.spec.freeze import freeze
    from ucd.spec.load import load_spec
    base, more = load_spec(BASE), _read(FIXTURES / "cases.json")
    points = {name: dict(base.points["rev_25"], id=name, value=value) for name, value in more["points"].items()}
    registers = base.deck["registers"]
    deck = dict(base.deck, registers=dict(registers, risks=[*registers["risks"], *more["risks"]]))
    body = {**_read(FIXTURES / kind / "filled" / "body.json"), **case.get("changes", {})}
    lists = {key: [body[key][k % len(body[key])] for k in range(n)] for key, n in case.get("counts", {}).items()}
    layout, slot = case["box"].split(".") if isinstance(case.get("box"), str) else ("full", "main")
    sides = case["box"] if isinstance(case.get("box"), Mapping) else {}
    return {"body": freeze({key: value for key, value in {**body, **lists}.items() if value is not None}),
            "box": dataclasses.replace(LAYOUTS[layout](BODY)[slot], **sides),
            "spec": dataclasses.replace(base, points={**base.points, **points}, deck=freeze(deck))}


def _check_one_unit(tmp_path: Path, kind: str) -> None:
    """A chart draws its points on one scale, so points in dollars and in millions, or in years and in people, cannot
    share one. One year and three years are in one unit, and a waterfall reads only the scale, as its steps may be
    named by their own words. A placeholder has no unit."""
    from ucd.components.base import BodyError
    from ucd.spec.freeze import freeze
    from ucd.spec.load import load_spec
    base = load_spec(BASE)
    units = {"dollars": "$M", "thousands": "$K", "k": "$k", "euros": "€M", "people": "M", "year": "year",
             "years": "years", "person": "person", "persons": "people", "ferry": "ferry", "ferries": "ferries",
             "share": "%", "bare": "", "branch": "branch", "branches": "branches", "millions": "million",
             "dollar words": "$ million", "share word": "percent", "yearly": "$M a year"}
    points = {name: dict(base.points["rev_25"], id=name, value=4.0, unit=unit) for name, unit in units.items()}
    spec = dataclasses.replace(base, points={**base.points, **points})
    words = kind != "waterfall"
    gap = {"placeholder": True, "label": "Not known"}
    for first, second, fits in (
            ("thousands", "k", True), ("year", "years", True), ("person", "persons", True), ("ferry", "ferries", True),
            ("branch", "branches", True), ("people", "millions", True), ("dollars", "dollar words", True),
            ("share", "share word", True), ("dollars", "yearly", not words),
            ("dollars", gap, True), ("dollars", "thousands", False), ("dollars", "euros", False),
            ("dollars", "people", False), ("dollars", "share", False), ("dollars", "bare", False),
            ("years", "ferries", not words), ("share", "years", not words)):
        ends = [end if isinstance(end, dict) else {"data_ref": end} for end in (first, second)]
        bodies = {
            "column_bar": [{"categories": ["One", "Two"], "points": ends, "highlight": "One", "benchmark": None},
                           {"categories": ["One", "Two"], "points": ends[:1] * 2, "highlight": "One",
                            "benchmark": {"label": "Peer", "point": ends[1]}}],
            "slope": [{"lines": [{"label": "Line", "from": ends[0], "to": ends[1]}], "highlight": "Line"}],
            "waterfall": [{"steps": [{"label": "Start", "point": ends[0], "move": "total"},
                                     {"label": "Out", "point": ends[1], "move": "down"}], "highlight": None}]}[kind]
        for changes in bodies:
            body = {key: value for key, value in {**_read(FIXTURES / kind / "filled" / "body.json"), **changes}.items()
                    if value is not None}
            if fits:
                _draw(tmp_path, kind, "filled", freeze(body), spec=spec)
                continue
            with pytest.raises(BodyError, match="one scale") as refusal:
                _draw(tmp_path, kind, "filled", freeze(body), spec=spec)
            assert all(repr(units[name]) in str(refusal.value) for name in (first, second)), refusal.value


def _check_table_words(tmp_path: Path) -> None:
    """A column is never narrower than its widest word while the others have room to spare, so no figure or header
    breaks in the middle, and the columns still fill the box."""
    from ucd.draw import measure
    from ucd.draw.geometry import BODY, Box
    from ucd.spec.freeze import freeze

    def room(slide, text: str) -> float:
        """The points a box has beside the text it holds, on one line."""
        [shape] = [s for s in slide.shapes if s.has_text_frame and s.text_frame.text == text]
        run, frame = shape.text_frame.paragraphs[0].runs[0], shape.text_frame
        return (shape.width - frame.margin_left - frame.margin_right) / 12700 - measure.width_pt(
            text, run.font.size.pt, bool(run.font.bold))
    note = "Keeps the crossing open through the winter timetable and leaves the yard free for the other vessel"
    rows = [[{"kind": "bold", "text": name}, {"kind": "txt", "text": riders}, {"kind": "txt", "text": budget},
             {"kind": "txt", "text": note}, {"kind": "txt", "text": note}]
            for name, riders, budget in (("Refit", "18,900", "$1,250,000"), ("Lease", "21,400", "$12,500,000"))]
    for aligns in (None, ["l", "r", "r", "l", "l"]):
        body = {"kind": "table", "columns": ["Option", "Riders", "Recommendation", "What it does", "What it costs"],
                "rows": rows, **({"aligns": aligns} if aligns else {})}
        _, _, deck, slide, _ = _draw(tmp_path, "table", "filled", freeze(body))
        assert deck.report.warnings == (), deck.report.warnings
        assert max(_bounds(shape)[2] for shape in slide.shapes) == pytest.approx(BODY.x + BODY.w, abs=0.15)
        # a word exactly as wide as its box still breaks when the page is drawn
        assert min(room(slide, text) for text in ("$12,500,000", "Recommendation")) > 0.5
    # a pill beside a grey cell keeps its word on one line, its rounded ends included
    body = {"kind": "table", "columns": ["Option", "Risk", "What it does", "What it costs"], "rows": [
        [{"kind": "bold", "text": "Refit"}, {"kind": "pill", "text": "Medium-High"}, {"kind": "txt", "text": note * 2},
         {"kind": "txt", "text": note * 2}],
        [{"kind": "bold", "text": "Lease"}, {"kind": "grey", "text": "n/a"}, {"kind": "txt", "text": note * 2},
         {"kind": "txt", "text": note * 2}]]}
    assert room(_draw(tmp_path, "table", "filled", freeze(body))[3], "Medium-High") > 0.1 * 72
    # a word or a figure with a slash is no web address, and stays on one line
    body = {"kind": "table", "columns": ["Cost/benefit", "Cost", "What it does", "What it means"], "rows": [
        [{"kind": "txt", "text": text} for text in ("Fair", "$12.5M/year", note * 2, note * 2)]]}
    deck, slide = _draw(tmp_path, "table", "filled", freeze(body))[2:4]
    assert deck.report.warnings == () and min(room(slide, t) for t in ("Cost/benefit", "$12.5M/year")) > 0.5
    # beside many pills, a column of text keeps the width it has when each column gives way, unless a word would break
    pills = [{"kind": "pill", "text": "High"}] * 3
    said = ("The rate goes up when the term ends", "A ferry is late and a route stops",
            "New rules limit the fuel we burn", "The old boat fails with no spare")
    body = {"kind": "table", "columns": ["Risk", "Before", "After", "Proof"], "rows": [
        [{"kind": "txt", "text": text}, *pills] for text in said]}
    slide = _draw(tmp_path, "table", "filled", freeze(body), box=Box(BODY.x, BODY.y, 5.905, BODY.h))[3]
    [first] = [s for s in slide.shapes if s.has_text_frame and s.text_frame.text == said[0]]
    assert first.width / 914400 > 0.7
    # narrow columns take the widths their words need whenever those fit, however many columns there are
    months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October"]
    body = {"kind": "table", "columns": ["Cost line", *months, "Nov", "Dec"], "rows": [
        [{"kind": "txt", "text": "Administration"}, *[{"kind": "txt", "text": "18"}] * 12]]}
    deck, slide = _draw(tmp_path, "table", "filled", freeze(body))[2:4]
    assert deck.report.warnings == () and room(slide, "Administration") > 0.5, deck.report.warnings
    # a long web address may break after a slash, so it does not take the room of the text beside it
    address, said = "www.harbourauthority.example/consultations/emissionlimits", "The authority tightens its limits"
    body = {"kind": "table", "columns": ["Web page", "What it says"], "rows": [
        [{"kind": "txt", "text": address}, {"kind": "txt", "text": said}]] * 5}
    deck, slide = _draw(tmp_path, "table", "filled", freeze(body), box=Box(BODY.x, BODY.y, 5.9, BODY.h))[2:4]
    assert {w.kind for w in deck.report.warnings} == {"word_too_wide"}, deck.report.warnings
    assert min(s.width for s in slide.shapes if s.has_text_frame and s.text_frame.text == said) > 1.9 * 914400
    # with more words than the box can hold side by side, each column gives up the same share, and the report says so
    crowded = {"kind": "table", "columns": ["Recommendation"] * 9, "rows": [[{"kind": "txt", "text": "Yes"}] * 9]}
    _, _, deck, slide, _ = _draw(tmp_path, "table", "filled", freeze(crowded))
    assert "word_too_wide" in {w.kind for w in deck.report.warnings}, deck.report.warnings
    heads = [_bounds(shape) for shape in slide.shapes if shape.has_text_frame
             and shape.text_frame.text == "Recommendation"]
    assert len(heads) == 9 and heads[-1][2] == pytest.approx(BODY.x + BODY.w, abs=0.15), heads
    assert max(x1 - x0 for x0, _, x1, _ in heads) - min(x1 - x0 for x0, _, x1, _ in heads) < 0.1, heads


def _check_option_letters(tmp_path: Path) -> None:
    """An option keeps the letter of its place in the register on every slide, whatever a matrix's own order; where one
    of the options has no such place, the letters follow the body."""
    from ucd.spec.freeze import freeze
    filled = _read(FIXTURES / "options_matrix" / "filled" / "body.json")
    for options, letters in ((["opt-c", "opt-b", "opt-a"], "CBA"), (["opt-c", "opt-b", "opt-x"], "ABC")):
        body = freeze(dict(filled, options=options))
        for state, drawn in (("filled", r"^([A-J])$"), ("ghost", r"(?:^Options:|;) ([A-J]) ")):
            text = _text(_draw(tmp_path, "options_matrix", state, body)[3])
            assert "".join(re.findall(drawn, text, re.M)) == letters, (state, text)


def _retold(node, tell: Callable[[str], object], codes: frozenset = CODES):
    """A body with tell applied to each text it shows: every string but a codes field's and a num or pill cell's."""
    if isinstance(node, Mapping):
        coded = codes | ({"text"} if node.get("kind") in ("num", "pill") else set())
        return {key: value if key in coded else _retold(value, tell, codes) for key, value in node.items()}
    if isinstance(node, (list, tuple)):
        return [_retold(item, tell, codes) for item in node]
    return tell(node) if isinstance(node, str) else node


def _icon_schemas(node) -> list:
    """The schema of every icon a fragment takes, at any depth: a property named icon, or an entry of one named
    icons."""
    found = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "properties" and isinstance(value, dict):
                found.extend([value["icon"]] if "icon" in value else [])
                found.extend([value["icons"]["items"]] if "icons" in value else [])
            found.extend(_icon_schemas(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(_icon_schemas(item))
    return found


def _placeholder_labels(node) -> list:
    if isinstance(node, Mapping):
        if node.get("placeholder") is True:
            return [node["label"]]
        return [label for value in node.values() for label in _placeholder_labels(value)]
    if isinstance(node, (list, tuple)):
        return [label for item in node for label in _placeholder_labels(item)]
    return []


def _draw(tmp_path: Path, kind: str, state: str, body=None, box=None, spec=None):
    """Draw a kind's fixture, or body when one is given, on a fresh slide in the body box, or in box when one is given,
    against base-case, or spec when one is given: render for filled, ghost for ghost. Returns everything a test
    reads."""
    from ucd.components import by_kind
    from ucd.components.base import RenderCtx
    from ucd.draw.deck import Deck
    from ucd.draw.geometry import BODY
    from ucd.draw.report import Report
    from ucd.draw.theme import load_theme
    from ucd.spec.load import load_spec
    component = by_kind(kind)
    body = _body(kind, state) if body is None else body
    deck = Deck(load_theme("jc"), "Harbour Line", tmp_path / "cache", Report())
    slide = deck.new_slide()
    ctx = RenderCtx(deck=deck, slide=slide, spec=load_spec(BASE) if spec is None else spec,
                    slide_spec={"id": "fixture-" + kind, "status": state, "body": body}, page_no=1)
    draw = component.render if state == "filled" else component.ghost
    return component, body, deck, slide, draw(ctx, body, BODY if box is None else box)


def _chart_points(slide) -> list:
    """(fill hex or None, data-label text) for each point of each series of each chart on slide, read from the
    chart's XML, so reading adds nothing to it."""
    found = []
    for shape in slide.shapes:
        if not getattr(shape, "has_chart", False):
            continue
        for plot in shape.chart.plots:
            for series in plot.series:
                for k in range(len(series.values)):
                    fill = series._element.xpath("c:dPt[c:idx/@val='%d']/c:spPr/a:solidFill/a:srgbClr/@val" % k)
                    label = series._element.xpath("c:dLbls/c:dLbl[c:idx/@val='%d']/c:tx//a:t/text()" % k)
                    found.append((fill[0] if fill else None, "".join(label)))
    return found


def _text(slide) -> str:
    """The text a slide shows: each text frame, then each chart data label."""
    frames = [shape.text_frame.text for shape in slide.shapes if shape.has_text_frame]
    return "\n".join(frames + [label for _, label in _chart_points(slide) if label])


def _fill_rgb(shape):
    try:
        fill = shape.fill
    except AttributeError:  # pictures and connectors have no fill
        return None
    return fill.fore_color.rgb if fill.type == MSO_FILL.SOLID else None


def _highlight_marks(deck, slide) -> int:
    """Shapes and chart points filled with the highlight colour plus text runs drawn in it."""
    colour = deck.theme.rgb("highlight")
    fills = sum(1 for shape in slide.shapes if _fill_rgb(shape) == colour)
    points = sum(1 for fill, _ in _chart_points(slide) if fill == str(colour))
    runs = sum(1 for shape in slide.shapes if shape.has_text_frame for p in shape.text_frame.paragraphs
               for r in p.runs if r.font.color.type == MSO_COLOR_TYPE.RGB and r.font.color.rgb == colour)
    return fills + points + runs


def _bounds(shape) -> tuple:
    left, top = Emu(shape.left).inches, Emu(shape.top).inches
    return left, top, left + Emu(shape.width).inches, top + Emu(shape.height).inches


def _inside(inner: tuple, outer: tuple) -> bool:
    return (outer[0] - NEAR <= inner[0] and outer[1] - NEAR <= inner[1] and inner[2] <= outer[2] + NEAR
            and inner[3] <= outer[3] + NEAR)


def _overlap(one: tuple, other: tuple) -> bool:
    return (one[0] + NEAR < other[2] and other[0] + NEAR < one[2] and one[1] + NEAR < other[3]
            and other[1] + NEAR < one[3])


def _in_grid(slide, rows: list) -> None:
    """Assert that slide draws each text of rows in a box of its own, level with the others of its row and in line
    with those of its column, the rows running down and the columns to the right. None marks a gap."""
    drawn = {}
    for shape in slide.shapes:
        if shape.has_text_frame:
            drawn.setdefault(shape.text_frame.text, _bounds(shape))
    for along, lines in ((0, rows), (1, zip(*rows))):  # a row runs along x, a column along y
        for texts in lines:
            boxes = [drawn[text] for text in texts if text is not None]
            middles = [box[along] + box[along + 2] for box in boxes]
            assert middles == sorted(set(middles)), (texts, boxes)
            assert max(box[1 - along] for box in boxes) < min(box[3 - along] for box in boxes), (texts, boxes)


def _colour_pairs(slide) -> set:
    """(text colour, fill) for each run drawn on a solid fill: its shape's own, or the last one drawn under it."""
    fills, pairs = [], set()
    for shape in slide.shapes:
        fills += [(_bounds(shape), _fill_rgb(shape))] if _fill_rgb(shape) is not None else []
        left, top, right, bottom = _bounds(shape)
        middle = ((left + right) / 2, (top + bottom) / 2) * 2
        under = [fill for box, fill in fills if _inside(middle, box)]
        if under and shape.has_text_frame:
            pairs |= {(r.font.color.rgb, under[-1]) for p in shape.text_frame.paragraphs for r in p.runs}
    return pairs


def _declared_pairs(deck, component) -> set:
    return {(deck.theme.rgb(text), deck.theme.rgb(fill)) for text, fill in component.text_on_fill}


def _icons_drawn(deck, slide, names: list) -> list:
    """The icon, one of names, that each picture on slide shows, in drawing order."""
    from ucd.draw.icons import tinted
    known = {tinted(deck, name, role).read_bytes(): name for name in names for role in ("structure", "inverse")}
    return [known[shape.image.blob] for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]


def _highlight_texts(deck, slide) -> list:
    """The texts drawn in the highlight role: each run in the highlight colour, each chart point in the highlight
    fill by its data label, and each shape in the highlight fill by its own text, or when it holds none, by the text
    of the text boxes drawn on it."""
    colour = deck.theme.rgb("highlight")
    shapes = list(slide.shapes)
    texts = []
    for k, shape in enumerate(shapes):
        own = shape.text_frame.text if shape.has_text_frame else ""
        if _fill_rgb(shape) == colour:
            on = [other.text_frame.text for other in shapes[k + 1:] if other.has_text_frame
                  and other.text_frame.text.strip() and _inside(_bounds(other), _bounds(shape))]
            texts += [own] if own.strip() else on
        if shape.has_text_frame:
            texts += [r.text for p in shape.text_frame.paragraphs for r in p.runs
                      if r.font.color.type == MSO_COLOR_TYPE.RGB and r.font.color.rgb == colour]
    return texts + [label for fill, label in _chart_points(slide) if fill == str(colour) and label.strip()]


def _deep_copy(folder: Path) -> Path:
    """base-case as a deep deck, in a folder of its own."""
    from test_rule_fixtures import as_mode
    from ucd.spec.load import read_document
    folder.mkdir()
    (folder / "deck.json").write_text(json.dumps(as_mode(read_document(BASE), "deep")), encoding="utf-8")
    shutil.copytree(BASE / "inputs", folder / "inputs")
    return folder


@pytest.mark.parametrize("kind", KINDS)
def test_component_meets_contract(tmp_path, kind):
    from ucd.components import REGISTRY, by_kind
    from ucd.draw.theme import ROLES, contrast, load_theme
    from ucd.spec.validate import assemble_schema, load_fragments, validate
    component = by_kind(kind)
    assert component.kind == kind
    assert component in REGISTRY
    assert len({c.kind for c in REGISTRY}) == len(REGISTRY)
    fragment = _read(FRAGMENTS / (kind + ".json"))
    assert _plain(component.schema) == fragment
    icons = sorted(_read(ICONS_FILE)["small"])
    assert all(found == {"enum": icons} for found in _icon_schemas(fragment)), _icon_schemas(fragment)
    example = _read(EXAMPLES / (kind + ".json"))
    assert bool(_icon_schemas(fragment)) == ('"icon' in json.dumps(example)), "a kind with icons limits their names"
    schema = assemble_schema(load_fragments())
    body_schema = {"$ref": "#/$defs/body_" + kind, "$defs": schema["$defs"]}
    assert validate(example, body_schema) == []
    assert example == _read(FIXTURES / kind / "filled" / "body.json")
    if "unit" in example:  # a chart always says what its values count (A-06)
        for changes in ({"unit": None}, {"unit": ""}, {"unit": " "}):
            assert validate(_plain(_case(kind, {"changes": changes})["body"]), body_schema) != [], changes
    if kind in COUNTS:
        field, low, high = COUNTS[kind]
        for count in range(low - 1, high + 2):
            body = _plain(_case(kind, {"counts": {field: count}})["body"])
            assert (validate(body, body_schema) == []) == (low <= count <= high), (field, count)
    if kind == "column_bar":
        # the interface marks only cagr and benchmark optional, so a column chart always names its highlight
        bare = {key: value for key, value in example.items() if key != "highlight"}
        assert validate(bare, body_schema) != []
    # the shipped example passes the deck's own checks: set as the body of base-case's second slide, it leaves no
    # fail-level finding, so an agent that copies it gets a final deck and not a draft. Only a deep deck draws a tree
    from ucd.checks import core
    from ucd.extract.text import ExtractIndex
    from ucd.spec.freeze import freeze
    from ucd.spec.load import load_spec
    spec = load_spec(_deep_copy(tmp_path / "deep") if kind == "issue_tree" else BASE)
    slides = list(spec.slides)
    slides[1] = freeze(dict(slides[1], body=example))
    probe = dataclasses.replace(spec, slides=tuple(slides))
    result = core.run_checks(probe, core.CheckContext(extracted=ExtractIndex.for_spec(probe), only_slide=None))
    assert result.rules_run > 0 and not result.crashed, result
    assert [(f.rule, f.pointer, f.message) for f in result.findings if f.level == "fail"] == []
    refs = component.refs(_body(kind, "filled"))
    assert isinstance(refs, tuple) and all(isinstance(ref, str) for ref in refs)
    assert set(refs) == {ref or token for ref, token in REFS.findall(json.dumps(example))}
    assert component.highlight_budget == BUDGETS[kind]
    theme = load_theme("jc")
    assert component.text_on_fill, "a component names the text and fill roles it draws together"
    for text_role, fill_role in component.text_on_fill:
        assert text_role in ROLES and fill_role in ROLES, (text_role, fill_role)
        assert contrast(theme.hex(text_role), theme.hex(fill_role)) >= CONTRAST_FLOOR, (text_role, fill_role)
    module = importlib.import_module("ucd.components." + kind)
    assert component.render.__module__ == component.ghost.__module__ == module.__name__
    assert module.__doc__ and module.__doc__.splitlines()[0].strip()


@pytest.mark.parametrize("kind", KINDS)
def test_filled_fixture_renders_without_fit_warnings(tmp_path, kind):
    from ucd.components.base import BodyError, Ledger
    from ucd.draw.geometry import BODY
    from ucd.spec.load import load_spec
    from ucd.spec.numbers import format_value
    component, body, deck, slide, ledger = _draw(tmp_path, kind, "filled")
    assert isinstance(ledger, Ledger)
    assert deck.report.warnings == ()
    assert len(slide.shapes) > 1
    for shape in slide.shapes:
        left, top = Emu(shape.left).inches, Emu(shape.top).inches
        right, bottom = left + Emu(shape.width).inches, top + Emu(shape.height).inches
        assert BODY.x - EDGE <= left and right <= BODY.x + BODY.w + EDGE, (shape.name, left, right)
        assert BODY.y - EDGE <= top and bottom <= LOWEST_Y, (shape.name, top, bottom)
    points = load_spec(BASE).points
    text = _text(slide)
    for ref in component.refs(body):
        point = points[ref]
        assert format_value(point["value"], point["unit"], point.get("decimals")) in text, ref
    if any(getattr(shape, "has_chart", False) for shape in slide.shapes):
        # a chart shows its values in its own data labels, as the charts functions draw them, never in text boxes
        # laid over a chart whose labels were deleted
        values = {format_value(points[ref]["value"], points[ref]["unit"], points[ref].get("decimals"))
                  for ref in component.refs(body)}
        labels = [label for _, label in _chart_points(slide) if label]
        assert labels and all(label in values for label in labels), labels
    # each text stands in its place, and each chart, marker and icon shows its own item
    cases = _read(FIXTURES / "cases.json")
    _in_grid(slide, cases["placed"].get(kind, []))
    if kind in cases["charted"]:
        names, *series = cases["charted"][kind]
        plot = next(shape for shape in slide.shapes if getattr(shape, "has_chart", False)).chart.plots[0]
        assert list(plot.categories) == names
        assert [list(found.values) for found in plot.series] == [pytest.approx(values) for values in series]
    if "unit" in body:
        assert "%s  %s" % (body["name"], body["unit"]) in text
    icons = re.findall(r'"icon": "([a-z]+)"', json.dumps(_plain(body)))
    if icons:
        assert _icons_drawn(deck, slide, icons) == icons
    if kind == "risk_shift":
        # on each risk's row a solid marker stands in the band of its residual rating and an open one in that of its
        # inherent rating
        risks = {risk["id"]: risk for risk in load_spec(BASE).deck["registers"]["risks"]}
        for role, size, rating in (("structure", 0.4, "residual"), ("inverse", 0.34, "inherent")):
            marks = [_bounds(shape) for shape in slide.shapes if _fill_rgb(shape) == deck.theme.rgb(role)
                     and (Emu(shape.width).inches, Emu(shape.height).inches) == pytest.approx((size, size), abs=NEAR)]
            boxes = {shape.text_frame.text: _bounds(shape) for shape in slide.shapes if shape.has_text_frame}
            assert len(marks) == len(body["risks"]), marks
            for mark, risk in zip(marks, (risks[name] for name in body["risks"])):
                band, row = boxes[risk[rating]], boxes[risk["name"]]
                assert _inside(mark, (band[0], row[1], band[2], row[3])), (risk["name"], rating)
    # a body whose parts do not agree, or a box too small for the drawing, is refused, saying what is wrong
    for case in cases["refused"].get(kind, []):
        with pytest.raises(BodyError, match=re.escape(case["words"])):
            _draw(tmp_path, kind, "filled", **_case(kind, case))
    # a text that needs more room than it has reports a fit warning naming it, and one that fits reports none
    for case in cases["measured"].get(kind, []):
        warnings = _draw(tmp_path, kind, "filled", **_case(kind, case))[2].report.warnings
        assert [w.text for w in warnings if (w.kind, w.label) == ("fit", kind + ":")] == [
            warned[:50] for warned in case["warned"]], (case, warnings)
        assert case["warned"] or warnings == (), (case, warnings)
    # every text is drawn through the context, which writes a {token} as its value and an en dash as a hyphen
    mark, leaves = " {lease_cost}" + chr(0x2013), []
    codes = CODES | ({"highlight"} if kind == "risk_shift" else set())  # its highlight is a name in the register
    retold = _retold(body, lambda leaf: re.sub(r"\{\w+\}", "", leaf) + mark, codes)
    _retold(retold, leaves.append, codes)
    _, _, _, slide, _ = _draw(tmp_path, kind, "filled", retold)
    text = "\n".join([_text(slide)] + [name for shape in slide.shapes if getattr(shape, "has_chart", False)
                                       for name in shape.chart.plots[0].categories])
    assert all(leaf.replace(mark, " $3.2M-") in text for leaf in leaves) and "{" not in text, (leaves, text)
    if kind in ("column_bar", "slope", "waterfall"):
        _check_one_unit(tmp_path, kind)
    if kind == "table":
        _check_table_words(tmp_path)
    if kind == "options_matrix":
        _check_option_letters(tmp_path)
    if kind == "band":
        # the strip lies across the middle of its box, and a band without an icon draws no picture
        strip = next(_bounds(shape) for shape in slide.shapes if _fill_rgb(shape) == deck.theme.rgb("highlight"))
        assert strip[1] + strip[3] == pytest.approx(2 * BODY.y + BODY.h)
        plain = _draw(tmp_path, kind, "filled", **_case(kind, {"changes": {"icon": None}}))[3]
        assert _icons_drawn(deck, plain, []) == []
    if kind in ("venn", "waterfall"):
        # in a narrower or shorter slot a caption that would run into the drawing is a fit warning, never an
        # overlap: the venn's side captions reach into the shared part in the right slot of split_60; the band slot
        # of split_band is too short for a waterfall, and is refused
        from ucd.compile.layouts import LAYOUTS
        if kind == "venn":
            _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", box=LAYOUTS["split_60"](BODY)["right"])
            assert {(w.kind, w.label) for w in deck.report.warnings} == {("fit", "venn:")}, deck.report.warnings
            assert "Operator" in [w.text for w in deck.report.warnings], deck.report.warnings
        else:
            # the band slot of split_band leaves no room under the axis for a line of step names, so it is refused,
            # naming the least height that has that room, never drawn with the value labels broken over the names;
            # a box that tall or taller draws with one line of step names under the axis, at the size it writes them
            from ucd.components.base import BodyError
            from ucd.draw import measure
            from ucd.draw.geometry import Box
            slot = LAYOUTS["split_band"](BODY)["band"]
            with pytest.raises(BodyError, match="tall") as refusal:
                _draw(tmp_path, kind, "filled", box=slot)
            least = float(re.search(r"at least ([0-9.]+) in", str(refusal.value)).group(1))
            assert slot.h < least < BODY.h, refusal.value
            refused, drawn = [], []
            for height in sorted({1.0, 1.5, 1.9, 2.0, 2.5, BODY.h, least - 0.01, least + 0.01}):
                try:
                    _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", box=Box(BODY.x, BODY.y, BODY.w, height))
                except BodyError as exc:
                    assert "tall" in str(exc), exc
                    refused.append(height)
                    continue
                drawn.append(height)
                frame = next(shape for shape in slide.shapes if getattr(shape, "has_chart", False))
                layout = frame.chart._chartSpace.xpath("c:chart/c:plotArea/c:layout/c:manualLayout")[0]
                py, ph = (float(layout.xpath(tag + "/@val")[0]) for tag in ("c:y", "c:h"))
                under = Emu(frame.height).inches * (1 - py - ph)
                category_pt = frame.chart.category_axis.tick_labels.font.size.pt
                assert under >= category_pt * measure.LINE / 72, (height, under)
            assert refused == [height for height in sorted(refused + drawn) if height < least], (refused, drawn)
            assert 2.0 in drawn and least + 0.01 in drawn, (least, drawn)
            shown = {ref: format_value(points[ref]["value"], points[ref]["unit"], points[ref].get("decimals"))
                     for ref in ("lease_cost", "rev_25", "cost_25")}
            # in the left slot of split_60 the columns of seven steps are as wide as a value of $10M or more, and the
            # chart draws them as wide as the fit check takes them to be
            from ucd.components.waterfall import GAP
            bridge = [("Revenue", "rev_25", "total"), ("Refit", "refit_cost", "down"), ("Fuel", "lease_cost", "down"),
                      ("Crew", "refit_cost", "down"), ("Port", "lease_cost", "down"), ("Yard", "refit_cost", "down"),
                      ("Grant", "refit_cost", "up")]
            _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", **_case(kind, {"box": "split_60.left", "changes": {
                "highlight": None, "steps": [{"label": label, "point": {"data_ref": ref}, "move": move}
                                             for label, ref, move in bridge]}}))
            assert deck.report.warnings == (), deck.report.warnings
            frame = next(shape for shape in slide.shapes if getattr(shape, "has_chart", False))
            assert frame.chart.plots[0].gap_width == GAP
            # in a box narrower than any panel the columns are narrower than the two white value labels centred on
            # them, whose ends would leave the fill their colour reads on, and the operating cost step's name is wider
            # than its step's share of the plot, the one line the chart keeps for it under the axis, so each of them
            # reports a fit warning
            narrow = Box(BODY.x, BODY.y, 2.4, BODY.h)
            _, _, deck, _, _ = _draw(tmp_path, kind, "filled", box=narrow)
            assert sorted(w.text for w in deck.report.warnings if w.label == "waterfall:") == sorted(
                [shown["rev_25"], shown["cost_25"], "Operating cost"]), deck.report.warnings
            # that share is the step's whole share of the plot, the gap beside its column included: a name wider than
            # its column but within that share, as Ferry lease is there, reports nothing
            from ucd.spec.freeze import freeze
            renamed = _read(FIXTURES / kind / "filled" / "body.json")
            renamed["steps"][2] = dict(renamed["steps"][2], label="Ferry lease")
            _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", freeze(dict(renamed, highlight="Ferry lease")),
                                         box=narrow)
            frame = next(shape for shape in slide.shapes if getattr(shape, "has_chart", False))
            plot_w = float(frame.chart._chartSpace.xpath("c:chart/c:plotArea/c:layout/c:manualLayout/c:w/@val")[0])
            share = Emu(frame.width).inches * plot_w / len(renamed["steps"])
            column = share / (1 + frame.chart.plots[0].gap_width / 100)
            name_w = measure.width_pt("Ferry lease", frame.chart.category_axis.tick_labels.font.size.pt) / 72
            assert column < name_w < share, (column, name_w, share)
            assert sorted(w.text for w in deck.report.warnings if w.label == "waterfall:") == sorted(
                [shown["rev_25"], shown["cost_25"], "Operating cost"]), deck.report.warnings
            # a placeholder step moves nothing, so its column has no height and its bracketed name sits on the page:
            # that name is a text of its own over the chart, in a colour that reads on the page, and the chart labels
            # its column with nothing
            from ucd.draw.theme import contrast
            from ucd.spec.freeze import freeze
            filled = _read(FIXTURES / kind / "filled" / "body.json")
            steps = [dict(step) for step in filled["steps"]]
            steps[1]["point"] = {"placeholder": True, "label": steps[1]["label"]}
            _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", freeze(dict(filled, steps=steps)))
            [colour] = [shape.text_frame.paragraphs[0].runs[0].font.color.rgb for shape in slide.shapes
                        if shape.has_text_frame and shape.text_frame.text == "[%s]" % steps[1]["label"]]
            assert contrast("#" + str(colour), deck.theme.hex("inverse")) >= CONTRAST_FLOOR, colour
            assert [text for _, text in _chart_points(slide)[len(steps):]] == [shown["rev_25"], "", shown["lease_cost"]]
            # a placeholder total has no value either, so it neither takes the running total below zero nor sets its
            # bracketed name on the axis: the steps after an opening one start from the least level that keeps them
            # at or above zero, and a closing one's name, too near the axis at the running total, moves clear of it
            rev, cost, lease = (points[ref]["value"] for ref in ("rev_25", "cost_25", "lease_cost"))
            middle = [dict(step) for step in filled["steps"][:2]] + [
                {"label": "Left", "point": {"data_ref": "left_25"}, "move": "total"},
                {"label": "Lease", "point": {"data_ref": "lease_cost"}, "move": "up"}]
            opening = [dict(step) for step in filled["steps"]]
            opening[0]["point"] = {"placeholder": True, "label": "Revenue"}
            closing = [dict(step) for step in filled["steps"]] + [
                {"label": "Left", "point": {"placeholder": True, "label": "Margin once yard, crews and lease are paid"},
                 "move": "total"}]
            # a total inside the bridge stands on zero, at its own value, and the step after it starts from there
            for steps, known in ((middle, [(1, rev - cost, cost), (2, 0, 4.43), (3, 4.43, lease)]),
                                 (opening, [(1, lease, cost), (2, 0, lease)]),
                                 (closing, [(0, 0, rev), (1, rev - cost, cost), (2, rev - cost - lease, lease)])):
                _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", **_case(kind, {"changes": {"steps": steps}}))
                assert deck.report.warnings == (), deck.report.warnings
                text = _text(slide)
                fills = [fill for fill, _ in _chart_points(slide)][len(steps):]  # the first series is the bases
                for step, fill in ((steps[k], fills[k]) for k, _, _ in known):
                    role = "structure" if step["move"] == "total" else "secondary"
                    assert fill == str(deck.theme.rgb("highlight" if step["label"] == "Lease" else role)), step
                assert all("[%s]" % label in text for label in _placeholder_labels(steps)), text
                bases, heights = [list(series.values) for shape in slide.shapes if getattr(shape, "has_chart", False)
                                  for series in shape.chart.plots[0].series]
                assert [(k, bases[k], heights[k]) for k, _, _ in known] == [
                    (k, pytest.approx(base), pytest.approx(height)) for k, base, height in known]
                gaps = [k for k, step in enumerate(steps) if step["point"].get("placeholder")]
                assert [heights[k] for k in gaps] == [0] * len(gaps) and min(bases) >= 0, (bases, heights)
            assert bases[gaps[0]] > bases[2], "the closing placeholder's name moves up off the axis"
            # a step shorter than its value label, as a small step beside a large total is, leaves most of the label
            # on the page past the column's ends: that label takes a colour that reads on its column's fill and on the
            # page, never the white a secondary column's label takes, and the chart reports no fit warning
            from ucd.draw import measure
            small = [{"label": "Revenue", "point": {"data_ref": "rev_25"}, "move": "total"},
                     {"label": "Refit", "point": {"data_ref": "refit_cost"}, "move": "up"},
                     {"label": "Lease", "point": {"data_ref": "lease_cost"}, "move": "down"}]
            _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", freeze(dict(filled, steps=small, highlight="Refit")))
            assert deck.report.warnings == (), deck.report.warnings
            frame = next(shape for shape in slide.shapes if getattr(shape, "has_chart", False))
            plot_h = float(frame.chart._chartSpace.xpath("c:chart/c:plotArea/c:layout/c:manualLayout/c:h/@val")[0])
            per_unit = Emu(frame.height).inches * plot_h / frame.chart.value_axis.maximum_scale
            series = frame.chart.plots[0].series[1]
            short = []
            for k, height in enumerate(series.values):
                run = "c:dLbls/c:dLbl[c:idx/@val='%d']/c:tx//a:rPr" % k
                if height * per_unit < float(series._element.xpath(run + "/@sz")[0]) / 100 * measure.LINE / 72:
                    label = "#" + series._element.xpath(run + "/a:solidFill/a:srgbClr/@val")[0]
                    fill = "#" + series._element.xpath(
                        "c:dPt[c:idx/@val='%d']/c:spPr/a:solidFill/a:srgbClr/@val" % k)[0]
                    assert min(contrast(label, fill), contrast(label, deck.theme.hex("inverse"))) >= CONTRAST_FLOOR, (
                        k, label, fill)
                    short.append(k)
            assert short == [2], short
    if kind == "column_bar":
        # a column chart keeps room in its frame for its texts, over the tallest column for its value label and under
        # the axis for the category names, with or without a benchmark or a CAGR; a box too short for that, as the band
        # slot of split_band is, is refused as too short, never drawn with its texts crushed into the columns
        from ucd.compile.layouts import LAYOUTS
        from ucd.components.base import BodyError
        from ucd.draw import measure
        from ucd.draw.geometry import Box
        from ucd.spec.freeze import freeze
        filled = _read(FIXTURES / kind / "filled" / "body.json")
        bare = {key: value for key, value in filled.items() if key != "benchmark"}
        rising = dict(bare, cagr={"from": "Refit", "to": "Lease", "point": {"data_ref": "fuel_cut"}})
        # the benchmark's line and caption stand at its value, but a placeholder one, which has none, draws its caption
        # alone, halfway up the plot, never a line at zero
        unknown = dict(filled, benchmark={"label": "Peers", "point": {"placeholder": True, "label": "Sales"}})
        for found, shown, lined in ((filled, "Revenue in 2025 $48.5M", 1), (bare, "", 0), (rising, "35% CAGR", 1),
                                    (unknown, "Peers [Sales]", 0)):
            with pytest.raises(BodyError, match="tall"):
                _draw(tmp_path, kind, "filled", freeze(found), box=LAYOUTS["split_band"](BODY)["band"])
            refused, drawn = [], []
            for height in (1.0, 1.5, 1.9, 2.0, 2.5, 3.0, BODY.h):
                try:
                    _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", freeze(found),
                                                 box=Box(BODY.x, BODY.y, BODY.w, height))
                except BodyError as exc:
                    assert "tall" in str(exc), exc
                    refused.append(height)
                    continue
                drawn.append(height)
                assert deck.report.warnings == (), (height, deck.report.warnings)
                frame = next(shape for shape in slide.shapes if getattr(shape, "has_chart", False))
                layout = frame.chart._chartSpace.xpath("c:chart/c:plotArea/c:layout/c:manualLayout")[0]
                py, ph = (float(layout.xpath(tag + "/@val")[0]) for tag in ("c:y", "c:h"))
                series = frame.chart.plots[0].series[0]
                label_pt = max(float(sz) for sz in series._element.xpath("c:dLbls/c:dLbl/c:tx//a:rPr/@sz")) / 100
                category_pt = frame.chart.category_axis.tick_labels.font.size.pt
                tall = Emu(frame.height).inches
                over = tall * (py + ph * (1 - max(series.values) / frame.chart.value_axis.maximum_scale))
                under = tall * (1 - py - ph)
                assert over >= label_pt * measure.LINE / 72, (height, over)
                assert under >= category_pt * measure.LINE / 72, (height, under)
                lines = [_bounds(shape)[1] for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.LINE]
                assert shown in _text(slide) and len(lines) == lined, (height, lines)
                if "benchmark" in found:
                    share = 48.5 / frame.chart.value_axis.maximum_scale if lined else 0.5
                    level = pytest.approx(Emu(frame.top).inches + tall * (py + ph * (1 - share)), abs=NEAR)
                    box = next(_bounds(shape) for shape in slide.shapes if shape.has_text_frame
                               and shape.text_frame.text == shown)
                    assert (box[1] + box[3]) / 2 == level and lines == [level] * lined, (height, box, lines)
            assert drawn and max(refused, default=0) < min(drawn), (refused, drawn)
        # that room under the axis holds one line of category names: a name wider than its column's share of the plot,
        # measured at the size the chart writes it, reports a fit warning naming it, never a name the renderer turns on
        # its side and cuts; a name that fits is not reported. Sell the routes fits at that size, but not in bold or a
        # point larger
        names = ["Refit both ferries", "Electric fleet", "Lease two ferries", "Do nothing at all", "Sell the routes",
                 "Merge with a rival"]
        crowded = dict(bare, categories=names, highlight=names[1], points=[{"data_ref": ref} for ref in (
            "refit_cost", "elec_cost", "lease_cost", "rev_25", "cost_25", "refit_cost")])
        _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", freeze(crowded), box=LAYOUTS["split_50"](BODY)["left"])
        frame = next(shape for shape in slide.shapes if getattr(shape, "has_chart", False))
        plot_w = float(frame.chart._chartSpace.xpath("c:chart/c:plotArea/c:layout/c:manualLayout/c:w/@val")[0])
        room = Emu(frame.width).inches * plot_w / len(names)
        size = frame.chart.category_axis.tick_labels.font.size.pt
        wide = [name for name in names if measure.width_pt(name, size) / 72 > room]
        assert "Sell the routes" not in wide and measure.width_pt("Sell the routes", size, bold=True) / 72 > room
        assert measure.width_pt("Sell the routes", size + 1) / 72 > room and len(wide) == 4, (room, wide)
        assert sorted((w.kind, w.label, w.text) for w in deck.report.warnings) == sorted(
            ("fit", "column_bar:", name) for name in wide), deck.report.warnings
    if kind == "plan_grid":
        # a phase's end holds one milestone caption, so two milestones on one phase are refused, naming the phase,
        # never drawn one over the other. Each caption is one line that ends at its phase's end, so a caption that runs
        # back into the one before it, as on neighbouring phases of five, and on the last two, whose ends sit closer
        # than the rest, reports a fit warning naming it; captions that report nothing never cross
        from pptx.enum.text import PP_ALIGN
        from ucd.components.base import BodyError
        from ucd.draw import measure
        from ucd.spec.freeze import freeze
        filled = _read(FIXTURES / kind / "filled" / "body.json")
        five = dict(filled, phases=["One", "Two", "Three", "Four", "Five"],
                    tracks=[{"label": "Fleet", "bullets": [["Ask lessors"]] * 5}])
        with pytest.raises(BodyError, match=r"\bTwo\b"):
            _draw(tmp_path, kind, "filled", freeze(dict(five, milestones=[
                {"phase": "Two", "label": "Lease signed"}, {"phase": "Two", "label": "Crew trained"}])))
        wide, wider = "Board approves the refit budget", "Board approves the new lease contract"
        for placed, warned in (((("One", wide), ("Two", wider)), [wider]),
                               ((("Four", "Lease signed"), ("Five", wide)), [wide]),
                               ((("One", wider), ("Three", wider), ("Five", "Crew trained")), []),
                               ((("Two", "Lease signed"), ("Three", "Crew trained"), ("Four", "Board decision")), [])):
            milestones = [{"phase": phase, "label": label} for phase, label in placed]
            _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", freeze(dict(five, milestones=milestones)))
            assert [(w.kind, w.label, w.text) for w in deck.report.warnings] == [
                ("fit", "plan_grid:", text) for text in warned], (placed, deck.report.warnings)
            spans = []  # (left, right, text) of each caption as drawn: one line, right-aligned in its box
            for shape in slide.shapes:
                if shape.has_text_frame and shape.text_frame.text in [label for _, label in placed]:
                    paragraph = shape.text_frame.paragraphs[0]
                    run, right = paragraph.runs[0], _bounds(shape)[2]
                    assert paragraph.alignment == PP_ALIGN.RIGHT, run.text
                    width = measure.width_pt(run.text, run.font.size.pt, bold=run.font.bold) / 72
                    spans.append((right - width, right, run.text))
            spans.sort()
            assert len(spans) == len(placed), spans
            crossing = [after[2] for before, after in zip(spans, spans[1:]) if after[0] + NEAR < before[1]]
            assert crossing == warned, (placed, spans)
    if kind == "slope":
        # every text slope_chart draws keeps a box of its own: the fixture's texts, and those of two lines whose
        # values sit apart, cross no other text box, nor does a value at zero, which stands clear of its period name;
        # two values within a line's height of each other on one side report a fit warning naming the higher text.
        # A placeholder has no value, so its end sits level with its line's other end, or halfway up the scale when
        # both ends are placeholders, never at zero: a slide holding one builds as final
        from ucd.compile.layouts import LAYOUTS
        from ucd.components.base import BodyError
        from ucd.spec.freeze import freeze
        filled = _read(FIXTURES / kind / "filled" / "body.json")
        ours = filled["lines"][0]
        cost = format_value(points["cost_25"]["value"], points["cost_25"]["unit"], points["cost_25"].get("decimals"))
        base = load_spec(BASE)
        zeroed = dataclasses.replace(base, points=dict(base.points, zero_25=dict(points["cost_25"], value=0.0)))

        def peers(start: str, end: str) -> dict:
            return {"label": "Peers", "from": {"data_ref": start}, "to": {"data_ref": end}}
        unknown = dict(ours, to={"placeholder": True, "label": "Cost"})
        neither = dict(ours, **{"from": {"placeholder": True, "label": "Sales"},
                                "to": {"placeholder": True, "label": "Cost"}})
        at_zero = dict(ours, to={"data_ref": "zero_25"})
        rev = format_value(points["rev_25"]["value"], points["rev_25"]["unit"], points["rev_25"].get("decimals"))
        ends = "[Cost]  %s" % ours["label"]
        for lines, warned, level in (([ours], [], None), ([ours, peers("lease_cost", "refit_cost")], [], None),
                                     ([ours, peers("refit_cost", "elec_cost")], ["%s  %s" % (cost, ours["label"])],
                                      None),
                                     ([unknown], [], (rev, ends)), ([neither], [], ("[Sales]", ends)),
                                     ([at_zero], [], None)):
            _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", freeze(dict(filled, lines=lines)), spec=zeroed)
            assert [(w.kind, w.label, w.text) for w in deck.report.warnings] == [
                ("fit", "slope:", text) for text in warned], (lines, deck.report.warnings)
            if not warned:
                boxes = [_bounds(shape) for shape in slide.shapes
                         if shape.has_text_frame and shape.text_frame.text.strip()]
                crossed = [(one, other) for k, one in enumerate(boxes) for other in boxes[k + 1:]
                           if _overlap(one, other)]
                assert len(boxes) == 3 + 2 * len(lines) and not crossed, (lines, crossed)
            mids = {shape.text_frame.text: Emu(shape.top + shape.height // 2).inches for shape in slide.shapes
                    if shape.has_text_frame}
            if lines == [ours]:
                fixture_mids = mids
            if level is not None:
                # the line moves nothing: its start text and its end text stand at one level, the known end's own
                # level where the fixture draws it, or halfway up, under the fixture's start value, when neither is
                start, end = level
                assert mids[start] == pytest.approx(mids[end]), mids
                if start == rev:
                    assert mids[start] == pytest.approx(fixture_mids[rev]), (mids, fixture_mids)
                else:
                    assert mids[start] > fixture_mids[rev], (mids, fixture_mids)
        # the band slot of split_band leaves the lines no height between the caption and the period names, so it is
        # refused as too short, never drawn with every value on one level over the period names
        with pytest.raises(BodyError, match="tall"):
            _draw(tmp_path, kind, "filled", box=LAYOUTS["split_band"](BODY)["band"])
        # the lines rise from zero, as a column bar's columns do, so a negative value is refused, never drawn under the
        # period names and off the slide, nor, when every value is negative, above the slide
        base = load_spec(BASE)
        spec = dataclasses.replace(base, points=dict(base.points, loss_25=dict(points["rev_25"], value=-4.0)))
        for start, end in (("loss_25", "cost_25"), ("loss_25", "loss_25")):
            with pytest.raises(BodyError, match="Harbour Line cannot show a negative value"):
                _draw(tmp_path, kind, "filled", freeze(dict(filled, lines=[dict(ours, **{
                    "from": {"data_ref": start}, "to": {"data_ref": end}})])), spec=spec)
    if kind == "table":
        # a num chip holds a row number or a short label and a pill its rating word, so neither can show a point:
        # refs counts every point in the body as shown, so a point in either, or a {token} in a chip, is refused,
        # never drawn as a row number or as a data value in a chip
        from ucd.components.base import BodyError
        from ucd.spec.freeze import freeze
        filled = _read(FIXTURES / kind / "filled" / "body.json")
        assert [cell["kind"] for cell in filled["rows"][0]] == ["num", "bold", "txt", "grey", "pill"]
        refused = [(0, {"kind": "num", "point": {"data_ref": "refit_cost"}}),
                   (0, {"kind": "num", "text": "{refit_cost}"}),
                   (4, {"kind": "pill", "text": "No", "point": {"data_ref": "refit_cost"}})]
        for column, cell in refused:
            rows = [list(row) for row in filled["rows"]]
            rows[0][column] = cell
            for state in ("filled", "ghost"):
                with pytest.raises(BodyError, match="row 1, column %d" % (column + 1)):
                    _draw(tmp_path, kind, state, freeze(dict(filled, rows=rows)))
        # a column of data points, n/a cells and placeholders is right-aligned and one of chips or pills centred, unless
        # aligns says otherwise, and a column of longer texts is wider
        rows = [list(row) for row in filled["rows"]]
        rows[1][2] = {"kind": "txt", "point": {"placeholder": True, "label": "Price"}}
        for aligns, expected in ((None, "clrrc" "clrr"), (["l", "r", "c", "l", "r"], "lrclr" "crcl")):
            case = {"changes": {"rows": rows, "aligns": aligns}}
            texts = [shape for shape in _draw(tmp_path, kind, "filled", **_case(kind, case))[3].shapes
                     if shape.has_text_frame and shape.text_frame.text][:len(expected)]
            assert "".join(shape.text_frame.paragraphs[0].alignment.name[0].lower() for shape in texts) == expected
            assert texts[1].width > texts[2].width
        # a chip label wider than the chip (0.36 in across at 12 pt bold) is a fit warning naming the label, never
        # text spilling out of the chip unreported
        rows = [list(row) for row in filled["rows"]]
        rows[0][0] = {"kind": "num", "text": "Electric"}
        _, _, deck, _, _ = _draw(tmp_path, kind, "filled", freeze(dict(filled, rows=rows)))
        assert [(w.kind, w.label, w.text) for w in deck.report.warnings] == [("fit", "table:", "Electric")]
        assert deck.report.warnings[0].cut_pct >= 1
        # rows whose texts wrap to different heights share what the box has left and fill it, never running past it: a
        # row that needs more than an even share of the box, or far more, is no fit warning while the rows together fit
        notes = [[{"kind": "txt", "text": "Yard"}, {"kind": "txt", "text": "Each week counts for the yard. " * times}]
                 for times in (30, 1, 1, 1, 1)]
        uneven = {"columns": ["Lever", "What it does"], "aligns": None, "rows": notes}
        for drawn in ({"counts": {"rows": 5}, "box": "split_60.right"},
                      {"counts": {"rows": 6}, "box": "split_band.left"}, {"changes": uneven, "box": "split_50.left"}):
            case = _case(kind, drawn)
            _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", **case)
            assert deck.report.warnings == (), (drawn, deck.report.warnings)
            spare = case["box"].y + case["box"].h - max(_bounds(shape)[3] for shape in slide.shapes)
            assert 0 < spare < 0.1, (drawn, spare)
        # rows that need more height than the box gives shrink together and report a fit warning, but never to a
        # negative height: the band slot of split_band holds a short box, and a box shorter than the header leaves
        # the rows no room at all
        from ucd.compile.layouts import LAYOUTS
        from ucd.draw.geometry import BODY, Box
        crowded = freeze({"kind": "table", "columns": ["Lever", "What it does"], "rows": [
            [{"kind": "label", "text": "Standby vessel"},
             {"kind": "txt", "text": "Keeps one older ferry ready for the first season of the lease"}]] * 5})
        band_slot = LAYOUTS["split_band"](BODY)["band"]
        for box in (band_slot, Box(band_slot.x, band_slot.y, band_slot.w, 0.3)):
            _, _, deck, slide, _ = _draw(tmp_path, kind, "filled", crowded, box=box)
            assert {w.kind for w in deck.report.warnings} == {"fit"}, (box, deck.report.warnings)
            assert [w.text for w in deck.report.warnings if w.label == "table:"] == ["Lever"], box
            sizes = [(shape.name, Emu(shape.width).inches, Emu(shape.height).inches) for shape in slide.shapes]
            assert all(w >= 0 and h >= 0 for _, w, h in sizes), (box, sizes)


@pytest.mark.parametrize("kind", KINDS)
def test_ghost_fixture_renders(tmp_path, kind):
    from ucd.components.base import Ledger
    component, body, deck, slide, ledger = _draw(tmp_path, kind, "ghost")
    assert isinstance(ledger, Ledger)
    assert ledger.highlights == ()
    assert deck.report.warnings == ()
    text = _text(slide)
    assert text.strip()
    assert _highlight_marks(deck, slide) == 0
    for label in _placeholder_labels(body):
        assert "[%s]" % label in text, label
    leaves = []
    _retold(body, leaves.append, CODES | {"overall", "why"})  # a sketch leaves out the verdicts and the reasons
    assert all(leaf in text for leaf in leaves), (leaves, text)
    sketched = _read(FIXTURES / "cases.json")["sketched"].get(kind, [])
    assert set(sketched) <= set(text.split("\n")), (sketched, text)
    assert _colour_pairs(slide) <= _declared_pairs(deck, component)
    # as in render, each structural numeral the ghost records is one it draws
    assert isinstance(ledger.structural, frozenset)
    assert all(numeral in text for numeral in ledger.structural), ledger.structural
    if kind == "table":
        # a ghost lists each row with its num cells' chips, a row number or a chip label: its ledger registers each
        # as structural, as render's does, so N-01 reads none of them as a typed quantity on a ghost slide
        chips = {cell.get("text", str(r + 1)) for r, row in enumerate(body["rows"]) for cell in row
                 if cell["kind"] == "num"}
        assert len(chips) == len(body["rows"]) > 1, chips
        assert chips <= ledger.structural, (chips, ledger.structural)


@pytest.mark.parametrize("kind", KINDS)
def test_render_respects_highlight_budget(tmp_path, kind):
    from ucd.components.base import Ledger
    component, body, deck, slide, ledger = _draw(tmp_path, kind, "filled")
    assert isinstance(ledger, Ledger)
    assert isinstance(ledger.structural, frozenset) and isinstance(ledger.highlights, tuple)
    assert len(ledger.highlights) <= component.highlight_budget
    text = _text(slide)
    assert all(item.strip() and item in text for item in ledger.highlights), ledger.highlights
    assert all(numeral in text for numeral in ledger.structural), ledger.structural
    if _highlight_marks(deck, slide):
        assert ledger.highlights or ledger.structural, "the slide uses the highlight role but the ledger records none"
    # the ledger names exactly what is drawn in the highlight role: each such text is a recorded highlight or a
    # registered structural numeral (a number chip), and each recorded highlight is drawn in that role
    marks = _highlight_texts(deck, slide)
    assert all(mark in ledger.highlights or mark in ledger.structural for mark in marks), (marks, ledger)
    assert all(item in marks for item in ledger.highlights), (ledger.highlights, marks)
    assert _colour_pairs(slide) <= _declared_pairs(deck, component)
    # the role marks the item the body names, wherever it stands, and nothing else
    for case in _read(FIXTURES / "cases.json")["marked"].get(kind, []):
        _, _, deck, slide, ledger = _draw(tmp_path, kind, "filled", **_case(kind, case))
        assert list(ledger.highlights) == case["texts"], case
        assert sorted(_highlight_texts(deck, slide)) == sorted(case["texts"]), case


def _picture(tmp_path: Path, root: Path, box=None, **changes):
    """The picture a body draws from a spec folder at root: its shape, and the texts beside it."""
    from ucd.spec.freeze import freeze
    from ucd.spec.load import load_spec
    body = freeze({**_read(EXAMPLES / "picture.json"), **changes})
    spec = dataclasses.replace(load_spec(BASE), root=root)
    _, _, deck, slide, _ = _draw(tmp_path, "picture", "filled", body, box, spec)
    [shape] = [shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]
    return shape, deck


def test_picture_is_drawn_whole_and_described(tmp_path):
    from PIL import Image
    from ucd.draw.geometry import BODY, Box
    root = tmp_path / "spec"
    root.mkdir()
    for name, size in (("wide.png", (3000, 500)), ("tall.png", (500, 3000)), ("small.png", (72, 36))):
        Image.new("RGB", size).save(root / name)
    for name, aspect in (("wide.png", 6), ("tall.png", 1 / 6), ("small.png", 2)):
        for box in (BODY, Box(1.0, 2.0, 4.0, 3.0)):
            shape, deck = _picture(tmp_path, root, box, path=name, alt="Cost {lease_cost}")
            assert shape.width / shape.height == pytest.approx(aspect, abs=0.01), name
            assert _inside(_bounds(shape), (box.x, box.y, box.x + box.w, box.y + box.h)), (name, box)
            assert shape._element.nvPicPr.cNvPr.get("descr") == "Cost $3.2M"
            assert deck.report.warnings == ()
    # a small picture is not blown up: it keeps 72 pixels to the inch
    assert Emu(_picture(tmp_path, root, path="small.png")[0].width).inches == pytest.approx(1.0)


def test_picture_outside_the_spec_folder_is_never_drawn(tmp_path):
    from PIL import Image
    from ucd.components.base import BodyError
    root = tmp_path / "spec"
    root.mkdir()
    Image.new("RGB", (9, 9)).save(tmp_path / "secret.png")
    (root / "link.png").symlink_to(tmp_path / "secret.png")
    (root / "notes.png").write_text("no picture", encoding="utf-8")
    (root / "cut.png").write_bytes((tmp_path / "secret.png").read_bytes()[:40])
    for name, words in (("../secret.png", "leaves the spec folder"), (str(tmp_path / "secret.png"), "leaves the spec"),
                        ("link.png", "leaves the spec folder"), ("gone.png", "is not there"),
                        ("notes.png", "is no PNG or JPEG"), ("cut.png", "cannot be read"), ("", "leaves the spec"),
                        ("a" + chr(0) + ".png", "is not there")):
        with pytest.raises(BodyError, match=words):
            _picture(tmp_path, root, path=name)


def test_benchmark_line_stays_off_the_value_labels(tmp_path):
    from ucd.components.column_bar import LABEL_GAP, LABEL_H
    missing = {"placeholder": True, "label": "Price"}

    def bars(values: list, level, highlight: int, box=None, **changes):
        """Columns A, B, C and so on of these values in $M, a None one a placeholder, with a benchmark at level."""
        names = [chr(65 + k) for k in range(len(values))]
        case = _case("column_bar", {"box": box, "changes": {
            "categories": names, "highlight": names[highlight],
            "points": [missing if value is None else {"data_ref": "bar_" + name.lower()}
                       for name, value in zip(names, values)],
            "benchmark": {"label": "Peers", "point": missing if level is None else {"data_ref": "peers"}}, **changes}})
        points = {"bar_" + name.lower(): value for name, value in zip(names, values)}
        points = {key: dict(case["spec"].points["rev_25"], id=key, value=value)
                  for key, value in {**points, "peers": level}.items() if value is not None}
        spec = dataclasses.replace(case["spec"], points={**case["spec"].points, **points})
        component, _, deck, slide, ledger = _draw(tmp_path, "column_bar", "filled", **dict(case, spec=spec))
        frame = next(shape for shape in slide.shapes if getattr(shape, "has_chart", False))
        series = frame.chart.plots[0].series[0]
        per_unit = Emu(frame.height).inches * 0.8 / frame.chart.value_axis.maximum_scale
        lines = [_bounds(shape)[1] for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.LINE]
        places = []
        for k, value in enumerate(values):
            label = series._element.xpath("c:dLbls/c:dLbl[c:idx/@val='%d'][c:dLblPos]" % k)
            place = label[0].xpath("c:dLblPos/@val")[0] if label else None
            places.append({"outEnd": "over", "inEnd": "inside", None: None}[place])
            if place == "inEnd":  # in a colour the component declares for the column's fill, and bold as over it
                [colour], [bold] = label[0].xpath(".//a:srgbClr/@val"), label[0].xpath(".//a:rPr/@b")
                [fill] = series._element.xpath("c:dPt[c:idx/@val='%d']/c:spPr/a:solidFill/a:srgbClr/@val" % k)
                assert (colour, fill) in {(str(text), str(under)) for text, under in _declared_pairs(deck, component)}
                assert bold == str(int(k == highlight))
            if level is not None and place is not None and not deck.report.warnings:
                line_at = (level - value) * per_unit  # how far over the column's top the line runs
                low, high = (0, LABEL_GAP + LABEL_H) if place == "outEnd" else (-LABEL_GAP - LABEL_H, 0)
                assert not low + 1e-6 < line_at < high - 1e-6, (value, place, line_at)
        return places, [w.text for w in deck.report.warnings], ledger, lines, slide

    # a column just under the line, up to the whole room of a label below it, holds its label inside its top, the
    # highlighted one too; one the line crosses, one it runs level with and one far below it keep their labels over them
    near = [41.0, 40.0, 37.6, 36.6, 30.0]
    places, warned, ledger, _, _ = bars(near, 40.0, 3)
    assert (places, warned) == (["over", "over", "inside", "inside", "over"], [])
    assert ledger.highlights == ("$36.6M",)
    # a placeholder benchmark draws no line, so no label moves
    assert bars(near, None, 3)[:2] == (["over"] * 5, [])
    # a column too short, or too narrow, to hold its label inside keeps it over its top and reports a fit warning,
    # unless the line runs under the label, in the gap or level with that top; a placeholder has no value label
    struck = "on the benchmark line: $%sM: enlarge the chart"
    assert bars([40.0, None, 0.0, 1.0, 1.8, 2.0], 2.0, 0)[:2] == (
        ["over", None] + ["over"] * 4, [struck % value for value in (0.0, 1.0)])
    assert bars([40.0, 3.3], 4.5, 0)[:2] == (["over"] * 2, [struck % 3.3])  # as tall as a label, without its gap
    assert bars(near, 40.0, 3, box={"w": 4.5})[:2] == (["over"] * 5, [struck % value for value in (37.6, 36.6)])
    # the CAGR arrow and its bubble run over the line and over every label beside it
    rate = {"from": "A", "to": "C", "point": {"data_ref": "fuel_cut"}}
    places, warned, _, lines, slide = bars([30.0, 39.0, 37.6], 40.0, 2, cagr=rate)
    assert (places, warned, len(lines)) == (["over", "inside", "inside"], [], 2)
    bubble = next(_bounds(shape) for shape in slide.shapes if shape.has_text_frame and "CAGR" in shape.text_frame.text)
    assert min(lines) < bubble[3] < max(lines) - NEAR
