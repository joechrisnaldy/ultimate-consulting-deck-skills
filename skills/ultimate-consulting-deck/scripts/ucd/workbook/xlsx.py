# Derived from hire-your-mck, (c) 2026 Brian Lee, MIT licence (see LICENSE).
"""Spec -> <slug>-sources.xlsx: every number on every content and backup slide, one row each, with its source, grade
and checks (A-07), ported in logic from hire-your-mck's xlsx_render.py onto XlsxWriter.

Sheets, in order: Index (each page sheet with its page, title, status and counts, then the grade legend), one sheet per
content or backup slide named p<page> (<slide id>) and cut to 31 UTF-16 code units, with its page as the deck numbers
it, Calculations (every calculated number and its inputs, each calc a live formula), Sources, Case facts in a deck that
works from a case (every point whose source is the case, or the user's own material when no source is the case) and
Literals (each slide's declared literals, then the names in meta.names that hold a number).

Spec text is only ever written with write_string and formulas only with write_formula, so a label that starts with =
stays text. Only a url that ucd.spec.urls.safe_url passes becomes a link. The workbook uses no colours: headers are
bold, estimates italic, and each number's format comes from its unit. It imports only ucd.spec and xlsxwriter, never
the renderer, so the page numbers and the numbers each slide shows follow compile.compiler here.

Each formula carries the value it computes as its stored result, because LibreOffice shows a workbook's stored results
without recomputing them; Excel recomputes every formula on load.
"""
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import xlsxwriter

from ucd.spec.formula import calc_loops, computed_values, excel_formula, ids_in
from ucd.spec.grade import CASE_KINDS, GRADES, grade, has_case, on_web
from ucd.spec.load import Spec
from ucd.spec.notes import follow_notes
from ucd.spec.numbers import CURRENCY_UNIT, GLUED_UNITS, UnknownToken, listed_names, refs_in, render_text, \
    shown_places
from ucd.spec.registers import shown_entries
from ucd.spec.urls import safe_url

# in_memory keeps XlsxWriter from writing each part, case excerpts included, to the system's temporary folder
OPTIONS = {"strings_to_formulas": False, "strings_to_urls": False, "in_memory": True}
COLUMNS = ("Data point", "Value", "Unit", "Period", "Source", "Source type", "Tier", "Grade", "URL", "Excerpt",
           "Locator", "Accessed", "Used in", "How it was calculated", "Checks")
WIDTHS = (34, 12, 8, 12, 40, 13, 6, 7, 36, 44, 18, 12, 22, 34, 40)
INDEX_COLUMNS = ("Page", "Title", "Status", "Numbers with a source", "Numbers still missing", "Sheet")
INDEX_WIDTHS = (8, 70, 11, 22, 22, 32)
CALC_COLUMNS = ("Id", "Data point", "Value", "Unit", "Period", "Type", "Calculation", "Basis", "Assumptions", "Source")
CALC_WIDTHS = (14, 46, 12, 8, 14, 11, 40, 34, 52, 34)
SOURCE_COLUMNS = ("Id", "Name", "Type", "Tier", "URL", "Accessed", "Input", "Scope")
SOURCE_WIDTHS = (14, 60, 14, 6, 40, 12, 10, 18)
FACT_COLUMNS = ("Id", "Data point", "Value", "Unit", "Period", "Source", "Excerpt", "Locator")
FACT_WIDTHS = (14, 34, 12, 8, 12, 40, 44, 18)
LITERAL_COLUMNS = ("Slide", "Text", "Why")
LITERAL_WIDTHS = (24, 40, 60)
PAGE_HEADER_ROW = 3  # a page sheet's title, its status and a blank row come first
CALC_HEADER_ROW = 3  # as on a page sheet: a title, a note and a blank row
CALC_VALUE_COL = CALC_COLUMNS.index("Value")
CALC_TITLE = "How every calculated number is built: change an input and the numbers built on it update"
CALC_NOTE = "Inputs come from the sources listed; estimates are team calculations, with their assumptions beside them."
LEGEND_TITLE = "Grade: how far each number has been checked (column Grade on every page sheet)"
SHEET_CHARS = 31  # in UTF-16 code units, as Excel and XlsxWriter count them
BAD_SHEET_CHARS = re.compile(r"[\[\]:*?/\\'\x00-\x1f\x7f]")  # those Excel refuses in a sheet name, and the quote
# the characters XML 1.0 cannot hold: control characters but tab and line ends, lone surrogates, U+FFFE and U+FFFF
NOT_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f%s-%s%s%s]" % tuple(map(chr, (0xD800, 0xDFFF, 0xFFFE, 0xFFFF))))
REPLACEMENT = chr(0xFFFD)
OUTSIDE = "Outside the case"
IMAGE_NOTE = "read from an image, not machine-checked"
MISSING = "MISSING"
PLACEHOLDER_NOTE = "data needed: the slide shows a placeholder"
EVERY_SLIDE = "every slide"  # the Slide of a name in meta.names on the Literals sheet
NAME_WHY = "a name that holds a number"


class _Writer:
    """The workbook being written, with one format per set of properties."""

    def __init__(self, out: Path):
        self.book = xlsxwriter.Workbook(str(out), OPTIONS)
        self._formats: dict = {}

    def fmt(self, **props: Any) -> Any:
        """The format with props, top aligned and wrapping unless props say otherwise."""
        key = tuple(sorted(props.items()))
        if key not in self._formats:
            self._formats[key] = self.book.add_format({"valign": "top", "text_wrap": True, **props})
        return self._formats[key]

    def table(self, name: str, columns: tuple, widths: tuple, header_row: int = 0) -> Any:
        """A new sheet with its column widths and its bold header row, frozen below the header."""
        ws = self.book.add_worksheet(name)
        for col, width in enumerate(widths):
            ws.set_column(col, col, width)
        for col, heading in enumerate(columns):
            ws.write_string(header_row, col, heading, self.fmt(bold=True))
        ws.freeze_panes(header_row + 1, 0)
        return ws

    def put(self, ws: Any, row: int, col: int, value: Any, fmt: Any = None) -> None:
        """A number with write_number, anything else but None as text with write_string (_cell_text)."""
        if value is None or value == "":
            return
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            ws.write_number(row, col, value, fmt or self.fmt())
        else:
            ws.write_string(row, col, _cell_text(str(value)), fmt or self.fmt())

    def url(self, ws: Any, row: int, col: int, url: Any, italic: bool = False) -> None:
        """A url safe_url passes as a link, underlined; any other as plain text."""
        if isinstance(url, str) and safe_url(url) is not None:
            ws.write_url(row, col, url, self.fmt(underline=1, italic=italic), string=url)
        else:
            self.put(ws, row, col, url, self.fmt(italic=italic))

    def number(self, ws: Any, row: int, col: int, point: Mapping, italic: bool = False) -> None:
        value = point.get("value")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            ws.write_number(row, col, value, self.fmt(num_format=_number_format(point), italic=italic))
        else:
            self.put(ws, row, col, value, self.fmt(italic=italic))


def _number_format(point: Mapping) -> str:
    """The Excel number format for a point's value, from its unit and decimals as numbers.format_value writes them:
    $18.9M, 58%, 4.2 years. A percent is stored as shown, so its % is a literal; thousands are always grouped."""
    value, unit, decimals = point.get("value", 0), point.get("unit", ""), point.get("decimals")
    places = shown_places(value, decimals)
    digits = "#,##0" + ("." + "0" * places if places else "")
    unit = _savable(unit) if isinstance(unit, str) else ""
    money = CURRENCY_UNIT.fullmatch(unit)
    if money:
        return '"%s"%s' % (money.group(1), digits) + ('"%s"' % money.group(2) if money.group(2) else "")
    if unit in GLUED_UNITS:
        return '%s"%s"' % (digits, unit)
    if unit and not set(unit) & set('"\\'):
        return '%s" %s"' % (digits, unit)
    return digits


def _savable(text: str) -> str:
    """text with each character XML cannot hold as U+FFFD: a spec loaded from a JSON escape such as \\ud800 can hold
    one in a field the deck never draws, and the workbook would fail to save or to open."""
    return NOT_XML.sub(REPLACEMENT, text)


def _cell_text(text: str) -> str:
    """text as a cell stores it: savable, and with a space after a closing </r>, because XlsxWriter writes a string that
    starts with <r> and ends with </r> into the file as rich text markup."""
    text = _savable(text)
    return text + " " if text.startswith("<r>") and text.endswith("</r>") else text


def _utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _part(spec: Spec, key: str) -> Mapping:
    value = spec.deck.get(key)
    return value if isinstance(value, Mapping) else {}


def _filled(calc: Any) -> bool:
    return isinstance(calc, str) and bool(calc.strip())


def _shown_text(spec: Spec, text: Any) -> str:
    """text with its tokens as the slide shows them; an unknown token is left as written."""
    if not isinstance(text, str):
        return ""
    try:
        return render_text(text, spec.points)
    except UnknownToken:
        return text


def _pages(spec: Spec) -> list[tuple[int, Mapping, Any]]:
    """(page, slide, section title) for each content and backup slide, numbered as compile.compiler.plan numbers the
    deck: the cover, an executive summary when the storyline has exec rows, an agenda when there are sections, then per
    section its divider and its content slides, the content slides in no section, the end slide, the backup slides."""
    found = spec.deck.get("sections")
    sections = [s for s in found if isinstance(s, Mapping)] if isinstance(found, (list, tuple)) else []
    rows = _part(spec, "storyline").get("exec_rows")
    has_exec = isinstance(rows, (list, tuple)) and any(isinstance(row, Mapping) for row in rows)
    slides = [slide for slide in spec.slides if isinstance(slide, Mapping)]
    content = [slide for slide in slides if slide.get("role") != "backup"]
    ordered: list[tuple[Mapping | None, Any]] = [(None, None)] * (1 + has_exec + bool(sections))
    for section in sections:
        ordered.append((None, None))  # the divider
        ordered += [(slide, section.get("title")) for slide in content if slide.get("section") == section.get("id")]
    known = [section.get("id") for section in sections]  # a list: a malformed id may not be hashable
    ordered += [(slide, None) for slide in content if slide.get("section") not in known]
    ordered.append((None, None))  # the end slide
    ordered += [(slide, None) for slide in slides if slide.get("role") == "backup"]
    return [(page, slide, title) for page, (slide, title) in enumerate(ordered, start=1) if slide is not None]


def _sheet_name(page: int, slide: Mapping) -> str:
    """p<page> (<slide id>), savable, with the characters a sheet name cannot hold as underscores, cut to 31 UTF-16
    code units: a character above U+FFFF, such as an emoji, counts twice, and one that would be cut in half goes."""
    name = _savable(BAD_SHEET_CHARS.sub("_", "p%d (%s)" % (page, slide.get("id"))))[:SHEET_CHARS]
    while _utf16_len(name) > SHEET_CHARS:
        name = name[:-1]
    return name


def _bodies(body: Any) -> list[Mapping]:
    """The bodies a slide draws: the body, or each of its slots."""
    if not isinstance(body, Mapping):
        return []
    if "slots" not in body:
        return [body]
    slots = body["slots"] if isinstance(body["slots"], Mapping) else {}
    return [part for part in slots.values() if isinstance(part, Mapping)]


def _named(spec: Spec, body: Any) -> list[Mapping]:
    """What the bodies show of the register entries they name or draw, as compile.compiler._named finds it."""
    return [entry for part in _bodies(body) for entry in shown_entries(spec.deck.get("registers"), part)]


def _shown(spec: Spec, slide: Mapping, section_title: Any, not_refound: frozenset[str]) -> list[str]:
    """The data points a content or backup slide shows: in its title, tracker, source line, footnotes and bodies, in
    the register entries its bodies show, in the deck's footer, which every content and backup slide shows, and in the
    labels and bases of the notes those points earn."""
    body = slide.get("body")
    refs = refs_in((slide.get("title", ""), section_title, slide.get("source", ""), slide.get("footnotes", ()), body,
                    _named(spec, body), _part(spec, "meta").get("footer")))
    return [ref for ref in follow_notes(spec, refs, not_refound) if ref in spec.points]


def _with_inputs(spec: Spec, refs: list[str]) -> list[str]:
    """refs, each followed by the points it is derived from, walked transitively, each point once."""
    listed: list[str] = []

    def add(ref: Any) -> None:
        if not isinstance(ref, str) or ref in listed or ref not in spec.points:
            return
        listed.append(ref)
        inputs = spec.points[ref].get("derived_from")
        for item in inputs if isinstance(inputs, (list, tuple)) else ():
            add(item)

    for ref in refs:
        add(ref)
    return listed


def _placeholders(node: Any) -> list[str]:
    """The labels of the placeholder points in a slide's body."""
    if isinstance(node, Mapping):
        own = [str(node.get("label", ""))] if node.get("placeholder") is True else []
        return own + [label for value in node.values() for label in _placeholders(value)]
    if isinstance(node, (list, tuple)):
        return [label for item in node for label in _placeholders(item)]
    return []


def _source(spec: Spec, point: Mapping) -> Mapping:
    source = spec.sources.get(point.get("source_id")) if isinstance(point.get("source_id"), str) else None
    return source if isinstance(source, Mapping) else {}


def _how(spec: Spec, point: Mapping, cell: str | None) -> str:
    """The calc, its inputs and its basis, and for a calculated point the Calculations cell of its live formula. An
    input listed on Calculations holds a typed number there, not a formula, so its cell is not named."""
    calculated = _filled(point.get("calc"))
    parts = [point["calc"]] if calculated else []
    inputs = point.get("derived_from")
    if isinstance(inputs, (list, tuple)) and inputs:
        parts.append("from " + ", ".join(str(item) for item in inputs))
    if isinstance(point.get("basis"), str) and point["basis"].strip():
        parts.append("basis: " + _shown_text(spec, point["basis"]))
    if cell and calculated:
        parts.append("live formula in Calculations!" + cell)
    return "; ".join(parts)


def _checks(spec: Spec, ref: str, why: str, case: bool) -> str:
    """What was done to check the number: Outside the case for a point resting on a web source in a deck that works
    from a case, the reason for its grade, and a note when its excerpt was read from an image."""
    lines = [OUTSIDE] if case and on_web(spec, ref) else []
    lines.append(why)
    if spec.points[ref].get("excerpt_from") == "image":
        lines.append(IMAGE_NOTE)
    return "\n".join(line for line in lines if line)


def _point_row(w: _Writer, ws: Any, row: int, spec: Spec, ref: str, context: dict) -> None:
    point = spec.points[ref]
    source = _source(spec, point)
    letter, why = grade(spec, ref, context["not_refound"])
    italic = bool(point.get("estimate"))
    fmt = w.fmt(italic=italic)
    cells = (_shown_text(spec, point.get("label")), None, point.get("unit"), point.get("period"), source.get("name"),
             source.get("kind"), source.get("tier"), letter, None, point.get("excerpt"), point.get("locator"),
             source.get("accessed"),
             ", ".join(context["used_in"].get(ref, ())), _how(spec, point, context["calc_cells"].get(ref)),
             _checks(spec, ref, why, context["case"]))
    for col, value in enumerate(cells):
        w.put(ws, row, col, value, fmt)
    w.number(ws, row, COLUMNS.index("Value"), point, italic)
    w.url(ws, row, COLUMNS.index("URL"), source.get("url"), italic)


def _page_sheet(w: _Writer, name: str, spec: Spec, slide: Mapping, refs: list[str], context: dict) -> tuple:
    """One slide's sheet: its title and status, then a row per number it shows, each followed by its inputs, then a
    row per placeholder. Returns the shown title, the numbers listed and the placeholders."""
    ws = w.table(name, COLUMNS, WIDTHS, PAGE_HEADER_ROW)
    title = _shown_text(spec, slide.get("title"))
    w.put(ws, 0, 0, title, w.fmt(bold=True, text_wrap=False))
    w.put(ws, 1, 0, "Status: %s" % slide.get("status", ""), w.fmt(text_wrap=False))
    listed = _with_inputs(spec, refs)
    row = PAGE_HEADER_ROW
    for row, ref in enumerate(listed, start=PAGE_HEADER_ROW + 1):
        _point_row(w, ws, row, spec, ref, context)
    missing = _placeholders(slide.get("body"))
    for row, label in enumerate(missing, start=row + 1):
        w.put(ws, row, 0, _shown_text(spec, label))
        w.put(ws, row, COLUMNS.index("Value"), MISSING)
        w.put(ws, row, COLUMNS.index("Checks"), PLACEHOLDER_NOTE)
    return title, listed, missing


def _calc_cells(spec: Spec) -> dict[str, str]:
    """{id: Value cell} for each calculated point and every point its calc or derived_from names, inputs before the
    numbers built from them, in the order the Calculations sheet lists them."""
    need: set[str] = set()
    order: list[str] = []

    def visit(dp_id: Any) -> None:
        if not isinstance(dp_id, str) or dp_id in need or dp_id not in spec.points:
            return
        need.add(dp_id)
        point = spec.points[dp_id]
        inputs = list(point.get("derived_from") or ())
        inputs += ids_in(point["calc"], spec.points) if _filled(point.get("calc")) else []
        for item in inputs:
            visit(item)
        order.append(dp_id)  # inputs before the numbers built from them

    for dp_id, point in spec.points.items():
        if _filled(point.get("calc")):
            visit(dp_id)
    first = CALC_HEADER_ROW + 2  # the Excel row number of the first data row
    return {dp_id: "C%d" % (first + k) for k, dp_id in enumerate(order)}


def _calculations(w: _Writer, spec: Spec, cells: dict[str, str]) -> None:
    """The Calculations sheet. A calc in a loop, which B-08 fails, keeps its typed value: its formula would refer to
    itself."""
    ws = w.table("Calculations", CALC_COLUMNS, CALC_WIDTHS, CALC_HEADER_ROW)
    w.put(ws, 0, 0, CALC_TITLE, w.fmt(bold=True, text_wrap=False))
    w.put(ws, 1, 0, CALC_NOTE, w.fmt(text_wrap=False))
    computed, loops = computed_values(spec.points), calc_loops(spec.points)
    for row, dp_id in enumerate(cells, start=CALC_HEADER_ROW + 1):
        point = spec.points[dp_id]
        italic = bool(point.get("estimate"))
        fmt = w.fmt(italic=italic)
        calc = point.get("calc") if _filled(point.get("calc")) else None
        kind = "estimate" if italic else "calculated" if calc else "input"
        assumptions = point.get("assumptions")
        listed = "\n".join(_shown_text(spec, text) for text in assumptions if isinstance(text, str)) if isinstance(
            assumptions, (list, tuple)) else None
        cells_out = (dp_id, _shown_text(spec, point.get("label")), None, point.get("unit"), point.get("period"), kind,
                     calc, _shown_text(spec, point.get("basis")), listed, _source(spec, point).get("name"))
        for col, value in enumerate(cells_out):
            w.put(ws, row, col, value, fmt)
        if calc and dp_id not in loops:
            ws.write_formula(row, CALC_VALUE_COL, excel_formula(calc, cells),
                             w.fmt(num_format=_number_format(point), italic=italic), computed[dp_id])
        else:
            w.number(ws, row, CALC_VALUE_COL, point, italic)


def _sources(w: _Writer, spec: Spec, case: bool) -> None:
    ws = w.table("Sources", SOURCE_COLUMNS, SOURCE_WIDTHS)
    for row, (source_id, source) in enumerate(spec.sources.items(), start=1):
        scope = OUTSIDE if case and source.get("kind") == "web" else None
        for col, value in enumerate((source_id, source.get("name"), source.get("kind"), source.get("tier"), None,
                                     source.get("accessed"), source.get("input_id"), scope)):
            w.put(ws, row, col, value)
        w.url(ws, row, SOURCE_COLUMNS.index("URL"), source.get("url"))


def _case_facts(w: _Writer, spec: Spec) -> None:
    ws = w.table("Case facts", FACT_COLUMNS, FACT_WIDTHS)
    kinds = ("case",) if any(source.get("kind") == "case" for source in spec.sources.values()) else CASE_KINDS
    facts = [(dp_id, point) for dp_id, point in spec.points.items() if _source(spec, point).get("kind") in kinds]
    for row, (dp_id, point) in enumerate(facts, start=1):
        italic = bool(point.get("estimate"))
        for col, value in enumerate((dp_id, _shown_text(spec, point.get("label")), None, point.get("unit"),
                                     point.get("period"), _source(spec, point).get("name"), point.get("excerpt"),
                                     point.get("locator"))):
            w.put(ws, row, col, value, w.fmt(italic=italic))
        w.number(ws, row, FACT_COLUMNS.index("Value"), point, italic)


def _literals(w: _Writer, spec: Spec) -> None:
    ws = w.table("Literals", LITERAL_COLUMNS, LITERAL_WIDTHS)
    rows = []
    for slide in spec.slides:
        literals = slide.get("literals") if isinstance(slide, Mapping) else None
        rows += [(slide.get("id"), literal.get("text"), literal.get("why"))
                 for literal in (literals if isinstance(literals, (list, tuple)) else ())
                 if isinstance(literal, Mapping)]
    rows += [(EVERY_SLIDE, name, NAME_WHY if why is None else why) for name, why in listed_names(spec)]
    for row, cells in enumerate(rows, start=1):
        for col, value in enumerate(cells):
            w.put(ws, row, col, value)


def _index(w: _Writer, ws: Any, rows: list[tuple]) -> None:
    """A row per page sheet, linked to it, then a blank row and the grade legend."""
    for row, (page, name, title, status, numbers, missing) in enumerate(rows, start=1):
        for col, value in enumerate((page, title, status, numbers, missing)):
            w.put(ws, row, col, value)
        ws.write_url(row, INDEX_COLUMNS.index("Sheet"), "internal:'%s'!A1" % name, w.fmt(underline=1), string=name)
    row = len(rows) + 2
    w.put(ws, row, 1, LEGEND_TITLE, w.fmt(bold=True))
    for row, (letter, text) in enumerate(GRADES.items(), start=row + 1):
        w.put(ws, row, 0, letter)
        w.put(ws, row, 1, text)


def write_workbook(spec: Spec, out: Path, not_refound: frozenset[str] = frozenset()) -> Path:
    """Write the source workbook of spec to out and return out. not_refound names the points whose excerpt was not
    re-found, which grade C (grade.grade)."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    not_refound = frozenset(not_refound)
    pages = [(page, _sheet_name(page, slide), slide, _shown(spec, slide, title, not_refound))
             for page, slide, title in _pages(spec)]
    used_in: dict[str, list[str]] = {}
    for _, name, _, refs in pages:
        for ref in refs:
            used_in.setdefault(ref, []).append(name)
    case = has_case(spec)
    cells = _calc_cells(spec)
    context = {"not_refound": not_refound, "used_in": used_in, "calc_cells": cells, "case": case}
    w = _Writer(out)
    index = w.table("Index", INDEX_COLUMNS, INDEX_WIDTHS)
    rows = []
    for page, name, slide, refs in pages:
        title, listed, missing = _page_sheet(w, name, spec, slide, refs, context)
        rows.append((page, name, title, slide.get("status"), len(listed), len(missing)))
    _index(w, index, rows)
    _calculations(w, spec, cells)
    _sources(w, spec, case)
    if case:
        _case_facts(w, spec)
    _literals(w, spec)
    w.book.close()
    return out
