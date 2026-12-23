"""The source workbook: an Index, one sheet per content or backup slide named by its page as the deck numbers it, then
Calculations, Sources, Case facts in a deck that works from a case, and Literals. Spec text is always stored as text,
calcs become live formulas that LibreOffice recomputes, only http and https sources are linked, a number read from an
image or not re-found says so, a number resting on a web source is Outside the case in a deck that works from one, and
ucd.workbook never imports the renderer.

Each test loads base-case with JSON patch ops applied, writes the workbook with write_workbook and reads the saved file
back as XML, since no spreadsheet reader ships with the dev tools.
"""
import csv
import json
import math
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

TESTS = Path(__file__).resolve().parent
BASE = TESTS / "fixtures" / "base-case"
XLSX_PY = TESTS.parent / "skills" / "ultimate-consulting-deck" / "scripts" / "ucd" / "workbook" / "xlsx.py"
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PACKAGE = "{http://schemas.openxmlformats.org/package/2006/relationships}"
CELL_REF = re.compile(r"([A-Z]+)([0-9]+)")
COLUMNS = ["Data point", "Value", "Unit", "Period", "Source", "Source type", "Tier", "Grade", "URL", "Excerpt",
           "Locator", "Accessed", "Used in", "How it was calculated", "Checks"]
BASE_PAGES = ["p5 (choice-matrix)", "p6 (choice-refit)", "p7 (choice-verdict)", "p9 (risk-insurance)",
              "p10 (risk-levers)", "p11 (risk-standby)", "p13 (money-earnings)", "p14 (money-electric)",
              "p15 (money-lease)"]
TAIL = ["Calculations", "Sources", "Case facts", "Literals"]
SHEET_CHARS = 31
OUTSIDE = "Outside the case"
IMAGE_NOTE = "read from an image, not machine-checked"
PLACEHOLDER_NOTE = "data needed: the slide shows a placeholder"
EVIL = "=cmd|' /C calc'!A0"
ROCKET = chr(0x1F680)  # one character, two UTF-16 code units
LONE = chr(0xD800)  # a lone surrogate, which XML cannot hold
NOT_CHARACTER = chr(0xFFFE)  # XML cannot hold it either
REPLACED = chr(0xFFFD)
BAD_IN_NAMES = str.maketrans("/:?*[]\\'\t", "_" * 9)  # what Excel refuses in a sheet name, and the quote
CSV_FILTER = "csv:Text - txt - csv (StarCalc):44,34,76,1,,0,false,true,false,false,false,-1"
SOFFICE_TIMEOUT = 300
CALC_SOURCE = {"id": "src-calc", "kind": "derived", "name": "Calculations"}
WEB = {"id": "src-web", "kind": "web", "name": "Harbour authority emission notice", "tier": "T1",
       "url": "https://example.org/harbour-emission-notice", "accessed": "2026-12-22"}
LIMIT_CUT = {"id": "limit_cut", "label": "Cut in the emission limit", "value": 20, "unit": "%", "decimals": 0,
             "period": "2030", "source_id": "src-web", "excerpt": "cut the emission limit by 20 percent from 2030",
             "locator": "notice, paragraph 2"}
CUT_MARGIN = {"id": "cut_margin", "label": "Fuel cut beyond the cut in the emission limit", "value": 15, "unit": "%",
              "decimals": 0, "period": "2030", "source_id": "src-calc", "calc": "fuel_cut - limit_cut",
              "derived_from": ["fuel_cut", "limit_cut"]}
STANDBY = "/slides/5/body/text"  # risk-standby, page 11, a band
# (value, unit, decimals) and the number format that shows it as the slide does
NUMBER_FORMATS = (
    ((48.5, "$M", 1), '"$"#,##0.0"M"'), ((520, "$", 0), '"$"#,##0'), ((57.6, "%", 0), '#,##0"%"'),
    ((3.2, "M", 1), '#,##0.0"M"'), ((1.3, "x", 1), '#,##0.0"x"'), ((28, "years", None), '#,##0" years"'),
    ((4.2, "years", None), '#,##0.0" years"'), ((2.5, 'yr "old"', 1), "#,##0.0"),
    ((3, "years" + LONE, 0), '#,##0" years%s"' % REPLACED), ((4, "years" + chr(12), 0), '#,##0" years%s"' % REPLACED))


def _spec(tmp_path: Path, ops: list, name: str = "deck"):
    """base-case with the JSON patch ops applied, written as a deck.json alone in its folder and loaded."""
    import jsonpatch
    from ucd.spec.load import load_spec, read_document
    folder = tmp_path / name
    folder.mkdir()
    (folder / "deck.json").write_text(json.dumps(jsonpatch.apply_patch(read_document(BASE), ops)), encoding="utf-8")
    return load_spec(folder)


def _write(spec, tmp_path: Path, not_refound: frozenset = frozenset(), name: str = "deck") -> Path:
    from ucd.workbook.xlsx import write_workbook
    out = tmp_path / (name + "-out") / (name + "-sources.xlsx")
    assert write_workbook(spec, out, not_refound) == out
    assert out.is_file()
    return out


def _coord(ref: str) -> tuple:
    """'C12' as the 0-based (row, column) (11, 2)."""
    letters, digits = CELL_REF.fullmatch(ref).groups()
    col = 0
    for letter in letters:
        col = col * 26 + ord(letter) - ord("A") + 1
    return int(digits) - 1, col - 1


def _book(path: Path) -> dict:
    """{sheet name: {"cells": {(row, col): (type, value, formula)}, "links": {(row, col): target}}}, in the workbook's
    sheet order. A cell's type is t as stored ("s" for a shared string, "n" for a number); a shared string's value is
    its text. An external link's target is its relationship target, an internal one '#' and its location."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        strings = []
        if "xl/sharedStrings.xml" in names:
            strings = ["".join(t.text or "" for t in si.iter(MAIN + "t"))
                       for si in ElementTree.fromstring(z.read("xl/sharedStrings.xml")).iter(MAIN + "si")]
        parts = {r.get("Id"): r.get("Target") for r in ElementTree.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        book = {}
        for sheet in ElementTree.fromstring(z.read("xl/workbook.xml")).iter(MAIN + "sheet"):
            book[sheet.get("name")] = _sheet(z, "xl/" + parts[sheet.get(REL + "id")], strings, names)
    return book


def _sheet(z: zipfile.ZipFile, part: str, strings: list, names: set) -> dict:
    root = ElementTree.fromstring(z.read(part))
    cells = {}
    for c in root.iter(MAIN + "c"):
        kind, v, f = c.get("t", "n"), c.find(MAIN + "v"), c.find(MAIN + "f")
        text = v.text if v is not None else None
        value = strings[int(text)] if kind == "s" else float(text) if kind == "n" and text else text
        cells[_coord(c.get("r"))] = (kind, value, f.text if f is not None else None)
    rels_part = part.replace("worksheets/", "worksheets/_rels/") + ".rels"
    targets = {}
    if rels_part in names:
        targets = {r.get("Id"): r.get("Target") for r in ElementTree.fromstring(z.read(rels_part))
                   if r.tag == PACKAGE + "Relationship"}
    links = {}
    for link in root.iter(MAIN + "hyperlink"):
        rid = link.get(REL + "id")
        links[_coord(link.get("ref"))] = targets[rid] if rid else "#" + link.get("location")
    styles = {_coord(c.get("r")): int(c.get("s", "0")) for c in root.iter(MAIN + "c")}
    widths = [int(float(col.get("width"))) for col in root.iter(MAIN + "col")
              for _ in range(int(col.get("min")), int(col.get("max")) + 1)]
    frozen = [(pane.get("state"), int(pane.get("ySplit"))) for pane in root.iter(MAIN + "pane")]
    return {"cells": cells, "links": links, "part": part, "styles": styles, "widths": widths, "frozen": frozen}


def _formats(path: Path) -> list:
    """(number format code, italic, bold) for each cell format index of the workbook."""
    with zipfile.ZipFile(path) as z:
        root = ElementTree.fromstring(z.read("xl/styles.xml"))
    codes = {int(f.get("numFmtId")): f.get("formatCode") for f in root.iter(MAIN + "numFmt")}
    fonts = [(font.find(MAIN + "i") is not None, font.find(MAIN + "b") is not None)
             for font in root.find(MAIN + "fonts").iter(MAIN + "font")]
    return [(codes.get(int(xf.get("numFmtId", "0")), "General"),) + fonts[int(xf.get("fontId", "0"))]
            for xf in root.find(MAIN + "cellXfs").iter(MAIN + "xf")]


def _xml(path: Path) -> dict:
    """Every XML part of the workbook, parsed, by its name; a part a strict reader refuses raises a ParseError."""
    with zipfile.ZipFile(path) as z:
        return {name: ElementTree.fromstring(z.read(name)) for name in z.namelist()}


def _value(sheet: dict, row: int, col: int):
    found = sheet["cells"].get((row, col))
    return found[1] if found else None


def _records(sheet: dict, first: str) -> list:
    """The rows under the row whose first cell is first, up to the first empty row, each a dict keyed by that row's
    headings, with its 0-based row under "_row"."""
    rows = sorted({r for r, _ in sheet["cells"]})
    start = next(r for r in rows if _value(sheet, r, 0) == first)
    width = max(c for r, c in sheet["cells"] if r == start) + 1
    headings = [_value(sheet, start, c) for c in range(width)]
    records = []
    for r in range(start + 1, max(rows) + 1):
        if not any((r, c) in sheet["cells"] for c in range(width)):
            break
        records.append(dict({h: _value(sheet, r, c) for c, h in enumerate(headings)}, _row=r))
    return records


def _filled(record: dict) -> dict:
    """The cells of a row that hold something, by heading."""
    return {heading: value for heading, value in record.items() if value is not None and heading != "_row"}


def _page(book: dict, slide_id: str) -> dict:
    [sheet] = [sheet for name, sheet in book.items() if name.endswith("(%s)" % slide_id)]
    return sheet


def _by_label(sheet: dict) -> dict:
    return {record["Data point"]: record for record in _records(sheet, "Data point")}


def _expected_pages(spec) -> list:
    """p<page> (<slide id>) for each content and backup slide, numbered as the compiler numbers the deck."""
    from ucd.compile.compiler import plan
    return ["p%d (%s)" % (page, entry.slide["id"]) for page, entry in enumerate(plan(spec), start=1)
            if entry.kind in ("content", "backup")]


def test_sheet_names_and_order(tmp_path):
    from ucd.spec.grade import GRADES
    from ucd.spec.numbers import render_text
    spec = _spec(tmp_path, [])
    book = _book(_write(spec, tmp_path))
    assert list(book) == ["Index"] + BASE_PAGES + TAIL
    assert _expected_pages(spec) == BASE_PAGES  # the page numbers the deck shows
    titles = {slide["id"]: render_text(slide["title"], spec.points) for slide in spec.slides}
    for name in BASE_PAGES:
        sheet = book[name]
        # the slide's shown title and its status, then the headings, which stay in view, over columns set to their width
        assert _value(sheet, 0, 0) == titles[name[name.index("(") + 1:-1]], name
        assert _value(sheet, 1, 0) == "Status: filled" and sheet["frozen"] == [("frozen", 4)], name
        assert sheet["widths"] == [34, 12, 8, 12, 40, 13, 6, 7, 36, 44, 18, 12, 22, 34, 40], name
        header = [r for r in sorted({r for r, _ in sheet["cells"]}) if _value(sheet, r, 0) == "Data point"]
        assert len(header) == 1, name
        assert [_value(sheet, header[0], c) for c in range(len(COLUMNS) + 1)] == COLUMNS + [None], name
    # the Index lists each page sheet with its page, shown title and status, and links to it; the grade legend follows
    index = _records(book["Index"], "Page")
    assert [(record["Page"], record["Title"], record["Status"], record["Sheet"]) for record in index] == [
        (float(name[1:name.index(" ")]), titles[name[name.index("(") + 1:-1]], "filled", name)
        for name in BASE_PAGES]
    assert [book["Index"]["links"][(record["_row"], 5)] for record in index] == ["#'%s'!A1" % n for n in BASE_PAGES]
    assert _value(book["Index"], len(BASE_PAGES) + 2, 1).startswith("Grade: how far each number has been checked")
    legend = {_value(book["Index"], r, 0): _value(book["Index"], r, 1) for r, c in book["Index"]["cells"]
              if c == 0 and _value(book["Index"], r, 0) in GRADES}
    assert legend == dict(GRADES)
    # a backup slide follows the end slide; a long id is cut to 31 UTF-16 code units, as Excel counts them, so a
    # character above U+FFFF counts twice; characters a sheet name cannot hold become underscores, and a lone
    # surrogate U+FFFD; a deck that is not in case mode has no Case facts sheet
    long_id = "choice-matrix-%s-for-the-two-oldest-ferries" % ROCKET
    ops = [{"op": "replace", "path": "/slides/2/role", "value": "backup"},
           {"op": "replace", "path": "/slides/0/id", "value": long_id},
           {"op": "replace", "path": "/slides/1/id", "value": "board's-choice"},
           {"op": "replace", "path": "/slides/3/id", "value": "refit-or-not?"},
           {"op": "replace", "path": "/slides/4/id", "value": "verdict [final]*\\\t"},
           {"op": "replace", "path": "/slides/6/id", "value": "money/earnings:2025" + LONE},
           {"op": "replace", "path": "/meta/mode", "value": "strategy"}]
    spec = _spec(tmp_path, ops, name="strategy")
    book = _book(_write(spec, tmp_path, name="strategy"))
    pages = []
    for name in _expected_pages(spec):
        name = name.translate(BAD_IN_NAMES).replace(LONE, REPLACED)
        while len(name.encode("utf-16-le")) // 2 > SHEET_CHARS:
            name = name[:-1]
        pages.append(name)
    assert pages[0] == "p5 (choice-matrix-%s-for-the-tw" % ROCKET
    assert len(pages[0]) == SHEET_CHARS - 1 and len(pages[0].encode("utf-16-le")) == 2 * SHEET_CHARS
    assert pages[-1] == "p16 (choice-verdict)" and "p12 (money_earnings_2025%s)" % REPLACED in pages
    assert pages[1:4] == ["p6 (board_s-choice)", "p8 (refit-or-not_)", "p9 (verdict _final____)"]
    assert list(book) == ["Index"] + pages + ["Calculations", "Sources", "Literals"]
    [row] = [record["_row"] for record in _records(book["Index"], "Page") if record["Page"] == 6]
    assert book["Index"]["links"][(row, 5)] == "#'p6 (board_s-choice)'!A1"
    # a deck with no sections has no agenda and no dividers, one with no exec rows no executive summary, and a slide
    # that names no section or no role still has its page and its sheet
    bare = [{"op": "replace", "path": "/meta/mode", "value": "strategy"}, {"op": "remove", "path": "/sections"}]
    bare += [{"op": "remove", "path": "/slides/%d/section" % k} for k in range(len(BASE_PAGES))]
    note = {"id": "fleet-note", "status": "filled", "title": "The fleet has two old ferries",
            "source": "Source: Harbour Line case", "body": {"kind": "band", "text": "Two old ferries"}}
    for name, ops, first, last in (
            ("bare", bare + [{"op": "remove", "path": "/storyline/exec_rows"}],
             "p2 (choice-matrix)", "p10 (money-lease)"),
            ("exec", bare, "p3 (choice-matrix)", "p11 (money-lease)"),
            ("note", [{"op": "add", "path": "/slides/-", "value": note}], BASE_PAGES[0], "p16 (fleet-note)")):
        spec = _spec(tmp_path, ops, name=name)
        pages = [sheet for sheet in _book(_write(spec, tmp_path, name=name)) if sheet.startswith("p")]
        assert pages == _expected_pages(spec) and (pages[0], pages[-1]) == (first, last), name


def test_text_starting_with_equals_is_a_string(tmp_path):
    ops = [{"op": "replace", "path": "/data_points/0/label", "value": EVIL},
           {"op": "replace", "path": "/data_points/0/excerpt", "value": EVIL},
           {"op": "add", "path": "/sources/-", "value": {"id": "src-own", "kind": "case", "name": EVIL,
                                                         "input_id": "in-1"}},
           {"op": "replace", "path": "/data_points/0/source_id", "value": "src-own"},
           {"op": "add", "path": "/slides/6/literals", "value": [
               {"text": EVIL, "why": EVIL + " why"}, {"text": "2029", "why": "The year the lease ends."}]},
           {"op": "add", "path": "/meta/names", "value": [
               "Pier 9", "Harbour Line", {"text": "3M", "why": "A company"}]},
           {"op": "replace", "path": "/data_points/1/excerpt", "value": "Operating cost was $44.1 million" + LONE},
           {"op": "replace", "path": "/data_points/2/locator", "value": "<r>paragraph 1</r>"},
           {"op": "replace", "path": "/data_points/3/label", "value": "<r>Ferries & age</r>"},
           {"op": "replace", "path": "/data_points/4/label", "value": "Refit" + NOT_CHARACTER},
           {"op": "add", "path": "/sources/-", "value": dict(WEB, url=WEB["url"] + NOT_CHARACTER)}]
    # no part of the workbook, which holds the case's words, is written to the system's temporary folder on the way
    with mock.patch.object(tempfile, "tempdir", str(tmp_path / "no-such-folder")):
        written = _write(_spec(tmp_path, ops), tmp_path)
    assert len(_xml(written)) > len(BASE_PAGES)
    book = _book(written)
    # text that looks like a spreadsheet's own rich text markup is text too, with a space after it
    facts = {record["Id"]: record for record in _records(book["Case facts"], "Id")}
    assert facts["pax_25"]["Locator"] == "<r>paragraph 1</r> " and facts["pax_25"]["Data point"] == "Passengers carried"
    assert facts["age_old"]["Data point"] == "<r>Ferries & age</r> "
    # a character XML cannot hold is stored as U+FFFD, and a url that holds one is never a link
    assert facts["refit_cost"]["Data point"] == "Refit" + REPLACED
    assert [record["URL"] for record in _records(book["Sources"], "Id")] == [None, None, WEB["url"] + REPLACED]
    assert book["Sources"]["links"] == {}
    # a lone surrogate, in a field the deck never draws, is stored as text with U+FFFD in its place, so the
    # workbook still saves
    stored = "Operating cost was $44.1 million" + REPLACED
    earnings = _page(book, "money-earnings")
    cost = _by_label(earnings)["Operating cost"]
    assert cost["Excerpt"] == stored and earnings["cells"][(cost["_row"], COLUMNS.index("Excerpt"))][0] == "s"
    assert {record["Id"]: record["Excerpt"] for record in _records(book["Case facts"], "Id")}["cost_25"] == stored
    found = [(name, ref) for name, sheet in book.items() for ref, (kind, value, formula) in sheet["cells"].items()
             if isinstance(value, str) and value.startswith(EVIL)]
    # rev_25 on its two page sheets (label, source and excerpt) and in Case facts (label, source and excerpt), its
    # source in Sources, and the literal's text and why
    assert len(found) == 3 * 2 + 3 + 1 + 2, found
    for name, ref in found:
        kind, _, formula = book[name]["cells"][ref]
        assert kind == "s" and formula is None, (name, ref)
    revenue = _by_label(_page(book, "money-earnings"))[EVIL]
    assert revenue["Source"] == EVIL and revenue["Excerpt"] == EVIL and revenue["Value"] == 48.5
    assert _records(book["Literals"], "Slide") == [
        {"Slide": "money-earnings", "Text": EVIL, "Why": EVIL + " why", "_row": 1},
        {"Slide": "money-earnings", "Text": "2029", "Why": "The year the lease ends.", "_row": 2},
        {"Slide": "every slide", "Text": "Pier 9", "Why": "a name that holds a number", "_row": 3},
        {"Slide": "every slide", "Text": "3M", "Why": "A company", "_row": 4}]
    # no cell outside Calculations holds a formula
    assert [(name, ref) for name, sheet in book.items() if name != "Calculations"
            for ref, cell in sheet["cells"].items() if cell[2] is not None] == []


def _calc_ops() -> list:
    """Three calculated points; the second is built on the first, whose stored value is not what its calc gives."""
    return [{"op": "add", "path": "/sources/-", "value": CALC_SOURCE},
            {"op": "add", "path": "/data_points/-", "value": {
                "id": "lease_saving", "label": "Cash kept by leasing in the first year", "value": 8.81, "unit": "$M",
                "decimals": 1, "period": "first year", "source_id": "src-calc", "calc": "refit_cost - lease_cost",
                "derived_from": ["refit_cost", "lease_cost"]}},
            {"op": "add", "path": "/data_points/-", "value": {
                "id": "saving_share", "label": "Share of the refit spend kept", "value": 73.3, "unit": "%",
                "decimals": 1, "period": "first year", "source_id": "src-calc",
                "calc": "lease_saving / refit_cost * 100", "derived_from": ["lease_saving", "refit_cost"]}},
            {"op": "add", "path": "/data_points/-", "value": {
                "id": "standby_cost", "label": "Cost of the standby ferry", "value": 1.6, "unit": "$M",
                "decimals": 1, "period": "first season", "source_id": "src-calc", "estimate": True,
                "calc": "lease_cost / 2", "derived_from": ["lease_cost"],
                "basis": "half of {lease_cost}, as on ferries {age_old} old",
                "assumptions": ["The standby ferry is needed for half a year at {lease_cost}."]}},
            {"op": "replace", "path": "/slides/8/body/text",
             "value": "Leasing keeps {lease_saving} of cash free, {saving_share} of the refit spend, and a standby "
                      "ferry costs {standby_cost}"}]


def _chain(spec, order: list, values: dict) -> dict:
    """values with every calculated point recomputed in the Calculations sheet's order, as a spreadsheet would."""
    from ucd.spec.formula import calc_value, ids_in
    values = dict(values)
    for dp_id in order:
        calc = spec.points[dp_id].get("calc")
        if calc:
            values[dp_id] = calc_value(calc, {i: values[i] for i in ids_in(calc, spec.points)})
    return values


def _edited(source: Path, out: Path, part: str, cell: str, value: float) -> Path:
    """A copy of source with cell on the sheet part set to value and every formula's stored result removed, so a
    reader shows the formulas' results only by computing them."""
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == part:
                text, set_count = re.subn(r'(<c r="%s"[^>]*>)<v>[^<]*</v>' % cell, r"\g<1><v>%r</v>" % value,
                                          data.decode("utf-8"))
                text, dropped = re.subn(r"(</f>)<v>[^<]*</v>", r"\1", text)
                assert set_count == 1 and dropped == 3, (set_count, dropped)
                data = text.encode("utf-8")
            dst.writestr(item, data)
    return out


def _csv_values(path: Path) -> dict:
    """{Id: Value} from the Calculations sheet as LibreOffice exported it, with the decimal mark of its locale."""
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    start = next(k for k, row in enumerate(rows) if row and row[0] == "Id")
    value = rows[start].index("Value")
    return {row[0]: float(row[value].replace(",", ".")) for row in rows[start + 1:] if row and row[0]}


def test_calc_becomes_live_formula_that_recomputes(tmp_path):
    import pytest
    from ucd.spec.formula import excel_formula
    spec = _spec(tmp_path, _calc_ops())
    written = _write(spec, tmp_path)
    book = _book(written)
    sheet = book["Calculations"]
    rows = _records(sheet, "Id")
    order = [record["Id"] for record in rows]
    assert order == ["refit_cost", "lease_cost", "lease_saving", "saving_share", "standby_cost"]
    cell_of = {record["Id"]: "C%d" % (record["_row"] + 1) for record in rows}
    values = _chain(spec, order, {dp_id: point["value"] for dp_id, point in spec.points.items()})
    for record in rows:
        kind, cached, formula = sheet["cells"][(record["_row"], 2)]
        calc = spec.points[record["Id"]].get("calc")
        assert record["Type"] == ("estimate" if spec.points[record["Id"]].get("estimate") else
                                  "calculated" if calc else "input")
        if calc:
            assert "=" + formula == excel_formula(calc, cell_of), record["Id"]
            assert math.isclose(float(cached), values[record["Id"]], rel_tol=1e-12), record["Id"]
        else:
            assert formula is None and cached == spec.points[record["Id"]]["value"]
    # each value's number format comes from its unit and decimals, an estimate's row is italic and the header bold
    formats = _formats(written)
    shown = {record["Id"]: formats[sheet["styles"][(record["_row"], 2)]] for record in rows}
    assert shown == {"refit_cost": ('"$"#,##0.0"M"', False, False), "lease_cost": ('"$"#,##0.0"M"', False, False),
                     "lease_saving": ('"$"#,##0.0"M"', False, False), "saving_share": ('#,##0.0"%"', False, False),
                     "standby_cost": ('"$"#,##0.0"M"', True, False)}
    from ucd.workbook.xlsx import _number_format  # the decimals of a cell are those the slide shows
    assert [_number_format({"value": value, "unit": "years"}) for value in (3.0000000000000004, 3, 3.25)] == [
        '#,##0" years"', '#,##0" years"', '#,##0.0" years"']
    estimate = next(record["_row"] for record in rows if record["Id"] == "standby_cost")
    assert all(formats[sheet["styles"][(estimate, c)]][1] for c in range(6))
    assert formats[sheet["styles"][(rows[0]["_row"] - 1, 0)]][2]  # the header
    # the page sheet points to the live formula of each calculated number, and never from an input, whose cell on
    # Calculations holds a typed number with no formula
    lease = _by_label(_page(book, "money-lease"))
    for label, dp_id in (("Cash kept by leasing in the first year", "lease_saving"),
                         ("Share of the refit spend kept", "saving_share")):
        assert "live formula in Calculations!" + cell_of[dp_id] in lease[label]["How it was calculated"], dp_id
    for label in ("Cost of refitting both ferries", "Lease cost of two diesel ferries"):
        assert "Calculations!" not in (lease[label]["How it was calculated"] or ""), label
    # an estimate's whole row is italic there too, and every cell wraps but the title and the status
    page, standby = _page(book, "money-lease"), lease["Cost of the standby ferry"]
    italics = {formats[page["styles"][(standby["_row"], c)]][1] for c in range(len(COLUMNS))
               if (standby["_row"], c) in page["cells"]}
    assert italics == {True} and not formats[page["styles"][(standby["_row"] - 1, 0)]][1]
    wraps = [any(align.get("wrapText") == "1" for align in xf.iter(MAIN + "alignment"))
             for xf in _xml(written)["xl/styles.xml"].find(MAIN + "cellXfs").iter(MAIN + "xf")]
    assert {row for (row, _), style in page["styles"].items() if not wraps[style]} == {0, 1}
    # what each row says of its number, whole: the estimate on its page sheet, then it and its input on Calculations
    shared = {"Data point": "Cost of the standby ferry", "Value": 1.6, "Unit": "$M", "Period": "first season",
              "Source": "Calculations"}
    assert _filled(standby) == dict(shared, **{
        "Source type": "derived", "Grade": "E", "Used in": "p15 (money-lease)", "Checks": "estimate",
        "How it was calculated": "lease_cost / 2; from lease_cost; basis: half of $3.2M, as on ferries 28 years "
                                 "old; live formula in Calculations!" + cell_of["standby_cost"]})
    assert _filled(rows[4]) == dict(shared, Id="standby_cost", Type="estimate", **{
        "Calculation": "lease_cost / 2", "Basis": "half of $3.2M, as on ferries 28 years old",
        "Assumptions": "The standby ferry is needed for half a year at $3.2M."})
    # a number that the slide shows only in an estimate's basis, which its footnote prints, has a row of its own
    assert lease[spec.points["age_old"]["label"]]["Used in"].endswith("p15 (money-lease)")
    assert _filled(rows[1]) == {"Id": "lease_cost", "Data point": "Lease cost of two diesel ferries", "Value": 3.2,
                                "Unit": "$M", "Period": "per year", "Type": "input",
                                "Source": "Harbour Line case summary"}
    # a calc that is built on its own result keeps its typed value, since as a formula it would be a circular
    # reference; a point the calc names is on the sheet even when derived_from leaves it out
    own = dict(CUT_MARGIN, unit="$M", decimals=1, value=4.4)
    looped = [dict(own, id="margin", calc="rev_25 * margin_pct / 100", derived_from=["rev_25", "margin_pct"]),
              dict(own, id="margin_pct", calc="margin / rev_25 * 100", derived_from=["margin", "rev_25"]),
              dict(own, id="twice", calc="margin * 2", derived_from=["margin"]),
              dict(own, id="half", calc="lease_cost / 2", derived_from=[])]
    ops = [{"op": "add", "path": "/data_points/-", "value": point} for point in looped]
    loop = _book(_write(_spec(tmp_path, _calc_ops()[:1] + ops, name="loop"), tmp_path, name="loop"))["Calculations"]
    cells = {record["Id"]: loop["cells"][(record["_row"], 2)] for record in _records(loop, "Id")}
    assert cells == {"rev_25": ("n", 48.5, None), "margin": ("n", 4.4, None), "margin_pct": ("n", 4.4, None),
                     "twice": ("n", 8.8, "C7*2"), "lease_cost": ("n", 3.2, None), "half": ("n", 1.6, "C9/2")}
    # each number reads as the slide shows it: the unit and the decimals give its format, in digits that are always
    # grouped; a unit a format code cannot quote is left out, and an estimate that rests on the case is still italic
    facts = [{"op": "add", "path": "/data_points/-", "value": dict(
        {"id": "shown_%d" % k, "label": "Shown", "value": value, "unit": unit, "period": "2025",
         "source_id": "src-case", "estimate": True}, **({} if decimals is None else {"decimals": decimals}))}
        for k, ((value, unit, decimals), _) in enumerate(NUMBER_FORMATS)]
    in_facts = _write(_spec(tmp_path, facts, name="facts"), tmp_path, name="facts")
    case, formats = _book(in_facts)["Case facts"], _formats(in_facts)
    found = _records(case, "Id")
    assert [formats[case["styles"][(record["_row"], 2)]] for record in found[-len(facts):]] == [
        (code, True, False) for _, code in NUMBER_FORMATS]
    assert [{formats[case["styles"][(record["_row"], c)]][1] for c in range(6)} for record in found] == (
        [{False}] * (len(found) - len(facts)) + [{True}] * len(facts))
    from soffice import find_soffice
    soffice = find_soffice()
    if soffice is None:
        pytest.skip("no LibreOffice")
    edited = _edited(written, tmp_path / "edited.xlsx", sheet["part"], cell_of["refit_cost"], 20.0)
    outdir = tmp_path / "csv"
    run = subprocess.run([soffice, "-env:UserInstallation=" + (tmp_path / "lo-profile").as_uri(), "--headless",
                          "--convert-to", CSV_FILTER, "--outdir", str(outdir), str(written), str(edited)],
                         capture_output=True, text=True, timeout=SOFFICE_TIMEOUT)
    as_written = outdir / (written.stem + "-Calculations.csv")
    recomputed = outdir / "edited-Calculations.csv"
    assert run.returncode == 0 and as_written.is_file() and recomputed.is_file(), run.stdout + run.stderr
    for path, expected in ((as_written, values), (recomputed, _chain(spec, order, dict(values, refit_cost=20.0)))):
        got = _csv_values(path)
        assert sorted(got) == sorted(order), path.name
        for dp_id in order:
            assert math.isclose(got[dp_id], expected[dp_id], rel_tol=1e-9), (path.name, dp_id, got[dp_id])
    assert _csv_values(recomputed)["lease_saving"] != _csv_values(as_written)["lease_saving"]


def test_page_sheet_lists_the_numbers_a_calculations_notes_hold(tmp_path):
    # the slide's Estimate note names the estimate its calculation rests on, two steps down, so the number in that
    # basis is shown there; the number in the calculation's label is listed too, however long the label is, as the
    # sheet prints it. The estimate itself is only an input: no note prints its value
    day = {"id": "idle_day", "label": "Cost of an idle day", "value": 0.1, "unit": "$M", "decimals": 1,
           "period": "2025", "source_id": "src-calc", "estimate": True, "calc": "0.1", "assumptions": ["A full ferry"],
           "basis": "a day of fares on ferries {age_old} old"}
    week = {"id": "idle_week", "label": "Cost of an idle week", "value": 0.7, "unit": "$M", "decimals": 1,
            "period": "2025", "source_id": "src-calc", "calc": "idle_day * 7", "derived_from": ["idle_day"]}
    left = dict(week, id="lease_left", label="Lease cost beyond an idle week, " * 20 + "after a {ins_up} rise",
                value=2.5, calc="lease_cost - idle_week", derived_from=["lease_cost", "idle_week"])
    ops = [{"op": "add", "path": "/sources/-", "value": CALC_SOURCE}]
    ops += [{"op": "add", "path": "/data_points/-", "value": point} for point in (day, week, left)]
    ops += [{"op": "replace", "path": STANDBY, "value": "A lease costs {lease_left} more than an idle week"}]
    spec = _spec(tmp_path, ops)
    rows = _records(_page(_book(_write(spec, tmp_path)), "risk-standby"), "Data point")
    ids = {point["label"].replace("{ins_up}", "15%"): dp_id for dp_id, point in spec.points.items()}
    page = "p11 (risk-standby)"
    assert [(ids[row["Data point"]], row["Grade"], page in (row["Used in"] or "")) for row in rows] == [
        ("pax_25", "B", True), ("lease_left", "E", True), ("lease_cost", "B", False), ("idle_week", "E", False),
        ("idle_day", "E", False), ("ins_up", "B", True), ("age_old", "B", True)]


def test_non_http_url_not_linked(tmp_path):
    others = {"src-file": "file:///etc/passwd", "src-script": "javascript:alert(1)",
              "src-v6": "http://[::1]/harbour-emission-notice", "src-share": "\\\\harbour\\notices\\limit.pdf"}
    ops = [{"op": "add", "path": "/sources/-", "value": WEB},
           {"op": "add", "path": "/data_points/-", "value": LIMIT_CUT}]
    for k, (source_id, url) in enumerate(others.items()):
        ops += [{"op": "add", "path": "/sources/-", "value": {"id": source_id, "kind": "web", "tier": "T2",
                                                              "name": "Notice copy %d" % k, "url": url}},
                {"op": "add", "path": "/data_points/-", "value": dict(LIMIT_CUT, id="cut_%d" % k,
                                                                      label="Cut, copy %d" % k, source_id=source_id)}]
    ops.append({"op": "replace", "path": STANDBY,
                "value": "The limit tightens by " + ", ".join(["{limit_cut}"] + ["{cut_%d}" % k for k in range(4)])})
    written = _write(_spec(tmp_path, ops), tmp_path)
    book = _book(written)
    sources = {record["Id"]: record for record in _records(book["Sources"], "Id")}
    url_col = list(_records(book["Sources"], "Id")[0]).index("URL")
    assert sources["src-web"]["URL"] == WEB["url"]
    assert book["Sources"]["links"][(sources["src-web"]["_row"], url_col)] == WEB["url"]
    standby = _page(book, "risk-standby")
    rows = _by_label(standby)
    assert standby["links"][(rows[LIMIT_CUT["label"]]["_row"], COLUMNS.index("URL"))] == WEB["url"]
    for k, (source_id, url) in enumerate(others.items()):
        record = sources[source_id]
        assert record["URL"] == url and (record["_row"], url_col) not in book["Sources"]["links"], source_id
        row = rows["Cut, copy %d" % k]
        assert row["URL"] == url and (row["_row"], COLUMNS.index("URL")) not in standby["links"], source_id
    # the only external links in the whole workbook are the https source's
    external = [target for sheet in book.values() for target in sheet["links"].values() if not target.startswith("#")]
    assert external and set(external) == {WEB["url"]}
    # a link takes no colour of its own, outside or inside the workbook: the text is the theme's, and no cell is filled
    styles = _xml(written)["xl/styles.xml"]
    assert {tuple(color.items()) for color in styles.iter(MAIN + "color")} == {(("theme", "1"),)}
    assert not any(fill.get("patternType") == "solid" for fill in styles.iter(MAIN + "patternFill"))


def test_image_point_marked_not_machine_checked(tmp_path):
    from ucd.spec.grade import NOT_REFOUND
    ops = [{"op": "add", "path": "/data_points/0/excerpt_from", "value": "image"},
           {"op": "add", "path": "/data_points/2/excerpt_from", "value": "text"}]
    book = _book(_write(_spec(tmp_path, ops), tmp_path, not_refound=frozenset({"rev_25", "cost_25"})))
    rows = _by_label(_page(book, "money-earnings"))
    revenue, cost, passengers = rows["Revenue"], rows["Operating cost"], rows["Passengers carried"]
    # an image's words are not in the extracted text, so not re-finding them keeps the source's grade
    assert revenue["Grade"] == "B" and IMAGE_NOTE in revenue["Checks"].split("\n")
    assert cost["Grade"] == "C" and NOT_REFOUND in cost["Checks"].split("\n")
    assert IMAGE_NOTE not in cost["Checks"] and NOT_REFOUND not in revenue["Checks"]
    assert passengers["Grade"] == "B" and IMAGE_NOTE not in passengers["Checks"]
    assert NOT_REFOUND not in passengers["Checks"]


def test_workbook_imports_no_renderer():
    import repo_scan
    names = repo_scan.imports_of(XLSX_PY)
    allowed = [name for name in names if name.split(".")[0] in sys.stdlib_module_names
               or name.split(".")[0] == "xlsxwriter" or name == "ucd.spec" or name.startswith("ucd.spec.")]
    assert sorted(set(names) - set(allowed)) == []
    assert any(name.startswith("ucd.spec.") for name in names) and "xlsxwriter" in names
    assert not any(name.split(".")[0] == "pptx" or name.startswith("ucd.draw") for name in names)


def test_outside_case_point_labelled_in_workbook(tmp_path):
    ops = [{"op": "add", "path": "/sources/-", "value": WEB},
           {"op": "add", "path": "/sources/-", "value": CALC_SOURCE},
           {"op": "add", "path": "/sources/-", "value": {"id": "src-log", "kind": "user_provided",
                                                         "name": "Client's fleet log", "input_id": "in-2"}},
           {"op": "add", "path": "/sources/0/url", "value": WEB["url"]},
           {"op": "add", "path": "/meta/outside_case_approvals", "value": [{"source_id": "src-web"}]},
           {"op": "add", "path": "/data_points/-", "value": dict(LIMIT_CUT, id="on_time", source_id="src-log",
                                                                 label="Sailings on time")},
           {"op": "add", "path": "/data_points/-", "value": LIMIT_CUT},
           {"op": "add", "path": "/data_points/-", "value": CUT_MARGIN},
           {"op": "replace", "path": STANDBY,
            "value": "The limit tightens by {limit_cut}, {cut_margin} less than the fuel cut"}]
    book = _book(_write(_spec(tmp_path, ops), tmp_path))
    rows = _by_label(_page(book, "risk-standby"))
    for label in (LIMIT_CUT["label"], CUT_MARGIN["label"]):
        assert OUTSIDE in rows[label]["Checks"].split("\n"), label
    fuel = rows["Fuel cost saving from electric ferries"]  # listed as the derived point's input; a case point
    assert OUTSIDE not in fuel["Checks"]
    # only a web source is outside the case: neither the case with a url nor the client's own log is. Case facts holds
    # the case's points and no others
    case = {"Id": "src-case", "Name": "Harbour Line case summary", "Type": "case", "Input": "in-1", "URL": WEB["url"]}
    assert [_filled(record) for record in _records(book["Sources"], "Id")] == [
        case, {"Id": "src-web", "Name": WEB["name"], "Type": "web", "Tier": "T1", "URL": WEB["url"],
               "Accessed": "2026-12-22", "Scope": OUTSIDE},
        {"Id": "src-calc", "Name": "Calculations", "Type": "derived"},
        {"Id": "src-log", "Name": "Client's fleet log", "Type": "user_provided", "Input": "in-2"}]
    facts = _records(book["Case facts"], "Id")
    assert [record["Id"] for record in facts] == list(_spec(tmp_path, [], name="base").points)
    assert _filled(facts[0]) == {"Id": "rev_25", "Data point": "Revenue", "Value": 48.5, "Unit": "$M", "Period": "2025",
                                 "Source": case["Name"], "Excerpt": "earned revenue of $48.5 million",
                                 "Locator": "paragraph 1"}
    # a number shown through an option's name or a section title is listed, and labelled, where those show it; one
    # in the footer, which every content and backup slide shows, is listed on every page sheet
    named = ops + [{"op": "replace", "path": "/registers/options/0/name", "value": "Refit before the {limit_cut} cut"},
                   {"op": "replace", "path": "/sections/2/title", "value": "The economics of a {limit_cut} cut"},
                   {"op": "replace", "path": "/meta/footer", "value": "Harbour Line case, revenue {rev_25}"},
                   {"op": "replace", "path": "/data_points/7/label", "value": "Fuel saved for {pax_25} riders"}]
    book = _book(_write(_spec(tmp_path, named, name="named"), tmp_path, name="named"))
    for slide_id in ("choice-matrix", "money-earnings", "money-electric", "money-lease"):
        assert OUTSIDE in _by_label(_page(book, slide_id))[LIMIT_CUT["label"]]["Checks"].split("\n"), slide_id
    assert LIMIT_CUT["label"] not in _by_label(_page(book, "choice-refit"))
    # a token in a point's label shows its value, as the slide's notes print it
    for name, first in (("p11 (risk-standby)", "Data point"), ("Case facts", "Id"), ("Calculations", "Id")):
        assert "Fuel saved for 3.2M riders" in [r["Data point"] for r in _records(book[name], first)], name
    pages = [name for name in book if name.startswith("p")]
    assert pages == BASE_PAGES
    for name in pages:
        assert _by_label(book[name])["Revenue"]["Used in"].split(", ") == pages, name
    # each page sheet lists the numbers its slide shows and no others, wherever it shows them, each followed by the
    # points it is derived from down to the last: a source line, a footnote, a body in a slot, the name of an option the
    # body lists, and the fields a risk table, a residual table and a lever body draw of the register rows they show. A
    # risk shift draws only the name of a risk it lists, so the numbers in that risk's other fields are not on its slide
    cut_share = dict(CUT_MARGIN, id="cut_share", label="Share of the fuel cut", value=42.9, decimals=1,
                     calc="cut_margin / fuel_cut * 100", derived_from=["cut_margin", "fuel_cut"])
    matrix = json.loads((tmp_path / "base" / "deck.json").read_text(encoding="utf-8"))["slides"][0]["body"]
    places = ops + [{"op": "add", "path": "/data_points/-", "value": cut_share}] + [
        {"op": "add", "path": path, "value": value} for path, value in (
            (STANDBY, "The limit takes up all but {cut_share} of the fuel cut"),
            ("/slides/7/source", "Source: Harbour Line case; harbour notice of a {limit_cut} cut"),
            ("/slides/6/footnotes/0", "The two oldest ferries are {age_old} old; {on_time} of sailings left on time."),
            ("/slides/6/body/rows/0/1/point", {"placeholder": True, "label": "Yard quote against {refit_cost}"}),
            ("/slides/0/layout", "full"), ("/slides/0/body", {"slots": {"main": matrix}}),
            ("/slides/2/body", {"kind": "risk_shift", "risks": ["r1"]}),
            ("/registers/options/0/name", "Refit for {refit_life} more"),
            ("/registers/options/-", {"id": "opt-d", "name": "Wait, with ferries {age_old} old"}),
            ("/slides/3/body", {"kind": "risk_table"}), ("/slides/4/body", {"kind": "mitigation_levers"}),
            ("/slides/8/body", {"kind": "residual_table"}),
            ("/registers/risks/0/evidence", "Refits last {refit_life}."),
            ("/registers/risks/0/further_actions/0", "Price ferries at {elec_cost}"),
            ("/registers/risks/0/note", "Costs were {cost_25}"),
            ("/registers/levers/0/items/0/desc", "Fuel falls by {fuel_cut}."))]
    spec = _spec(tmp_path, places, name="places")
    book = _book(_write(spec, tmp_path, name="places"))
    label = {point["label"]: dp_id for dp_id, point in spec.points.items()}
    quote = "Yard quote against $12.0M"
    rows = {name: [record["Data point"] for record in _records(book[name], "Data point")] for name in BASE_PAGES}
    assert {name: [label.get(text, text) for text in texts] for name, texts in rows.items()} == {
        "p5 (choice-matrix)": ["lease_cost", "refit_cost", "elec_cost", "refit_life"],
        "p6 (choice-refit)": ["refit_cost", "refit_life", "elec_cost", "lease_cost"],
        "p7 (choice-verdict)": ["lease_cost"], "p9 (risk-insurance)": ["ins_up", "refit_life"],
        "p10 (risk-levers)": ["rev_25", "fuel_cut"],
        "p11 (risk-standby)": ["pax_25", "cut_share", "cut_margin", "fuel_cut", "limit_cut"],
        "p13 (money-earnings)": ["cost_25", "rev_25", "age_old", "on_time", "refit_cost", "pax_25", quote],
        "p14 (money-electric)": ["fuel_cut", "elec_cost", "limit_cut", "refit_cost", "refit_life"],
        "p15 (money-lease)": ["lease_cost", "refit_cost", "elec_cost", "cost_25"]}
    assert _filled(_by_label(book["p14 (money-electric)"])[LIMIT_CUT["label"]]) == {
        "Data point": LIMIT_CUT["label"], "Value": 20, "Unit": "%", "Period": "2030", "Source": WEB["name"],
        "Source type": "web", "Tier": "T1", "Grade": "B", "URL": WEB["url"], "Excerpt": LIMIT_CUT["excerpt"],
        "Locator": LIMIT_CUT["locator"], "Accessed": "2026-12-22", "Used in": "p14 (money-electric)",
        "Checks": OUTSIDE + "\nweb excerpt, not looked up by script"}
    # Used in names only the slides that show the number, not one that lists it as an input, or that names the risk
    # whose evidence holds it
    assert _by_label(book["p9 (risk-insurance)"])[spec.points["refit_life"]["label"]]["Used in"] == ", ".join(
        ["p5 (choice-matrix)", "p6 (choice-refit)", "p9 (risk-insurance)", "p14 (money-electric)"])
    standby = _by_label(book["p11 (risk-standby)"])
    assert standby[CUT_MARGIN["label"]]["Used in"] is None
    assert standby[LIMIT_CUT["label"]]["Used in"] == "p14 (money-electric)"
    # a placeholder has a row too, with its label as the slide shows it, and the Index counts both kinds of row
    assert _filled(_by_label(book["p13 (money-earnings)"])[quote]) == {
        "Data point": quote, "Value": "MISSING", "Checks": PLACEHOLDER_NOTE}
    assert [(record["Numbers with a source"], record["Numbers still missing"])
            for record in _records(book["Index"], "Page") if record["Page"] == 13] == [(6, 1)]
    # material the user gave stands for the case when no source is the case itself, in the Case facts too
    kind = {"op": "replace", "path": "/sources/0/kind", "value": "user_provided"}
    book = _book(_write(_spec(tmp_path, ops + [kind], name="own"), tmp_path, name="own"))
    assert OUTSIDE in _by_label(_page(book, "risk-standby"))[LIMIT_CUT["label"]]["Checks"].split("\n")
    assert [record["Id"] for record in _records(book["Case facts"], "Id")] == [
        *_spec(tmp_path, [], name="own-base").points, "on_time"]
    # outside case mode, or in a case deck made from public sources alone, nothing is labelled and there are no case
    # facts
    public = [{"op": "replace", "path": "/sources/%d/kind" % k, "value": "web"} for k in (0, 3)]
    for mode, change in (("strategy", [{"op": "replace", "path": "/meta/mode", "value": "strategy"}]),
                         ("quick", [{"op": "replace", "path": "/meta/mode", "value": "quick"}]), ("public", public)):
        book = _book(_write(_spec(tmp_path, ops + change, name=mode), tmp_path, name=mode))
        rows = _by_label(_page(book, "risk-standby"))
        assert all(OUTSIDE not in (record["Checks"] or "") for record in rows.values()), mode
        assert all(record["Scope"] is None for record in _records(book["Sources"], "Id")), mode
        assert "Case facts" not in book, mode
