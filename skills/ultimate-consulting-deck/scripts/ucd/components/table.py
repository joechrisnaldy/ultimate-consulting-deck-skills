"""Table: a header band over rows of cells, with number chips, rating pills and numbers aligned right. A `num` cell is
a chip with its row's number, or a short label, and a `pill` cell is a rating word, so neither takes a `point`: put a
number in a `label`, `bold`, `txt` or `grey` cell, which shows its `text` or its `point`, never both. A pill's word sets
its colour. `High` and `Medium-High` are red and `Low` is green, as for a risk or a cost; `Yes` is green and `No` is
red. Where high is good, as in a chance of success, rate with `Strong`, `Fair` and `Weak`, or `Good`, `Fair` and
`Poor`.

columns names each column. A pill is drawn on its rating's wash role, a label is a solid caption, and grey is quiet
text such as n/a. A cell's point shows its value, or a placeholder's label in brackets, and an empty or blank text
beside it is ignored. A point in a num or pill cell, a {token} in a num cell and any other text beside a point are each
a BodyError naming the row and the column, because the slide would leave out what its body holds: its footnotes and
tags count every point in the body as shown. A chip label wider than the chip reports a fit warning. A column whose
cells are all num or all pill gets a fixed width, and the other columns share the rest by the length of their text,
none narrower than its widest word while the rest have room to give. A column of numbers aligns right unless aligns
says otherwise.
Rows take the height their text needs, and at least an even share of the box up to ROW_H. Where the box has too little
room for both, as when one row needs more than its share, each row takes what it needs and an equal part of what is
left. When the rows need more than the box gives, they shrink together, each to no less than MIN_ROW_H, and the table
reports a fit warning. The number chips take the highlight fill; the ledger registers their numerals as structural, so
they use none of the highlight budget (components.base).
"""
import math
import re
from collections.abc import Mapping

from ucd.components.base import BodyError, Ledger, RenderCtx, component, ghost_frame
from ucd.draw import measure
from ucd.draw.blocks import table
from ucd.draw.geometry import Box
from ucd.spec.numbers import TOKEN_RE

SIZE = 11
HEAD_SIZE = 11
HEAD_MIN_H = 0.45
HEAD_GAP = 0.05  # the block leaves this between the header and the first row
ROW_H = 1.0
CHIP_ROW_H = 0.45  # a row of chips and pills only
# the shortest row a shrunk table draws: the block insets a label box 0.14 and a text box 0.1 of the row's height,
# so every shape keeps a height above zero
MIN_ROW_H = 0.2
TEXT_AIR = 0.2  # a text cell's height beyond its wrapped lines: the block's inset and some air
FIXED_W = {"num": 0.7, "pill": 1.7}
CHIP_D, CHIP_PT = 0.36, 12  # the number chip blocks.table draws: its diameter in inches, and its label's bold size
CHIP_CELLS = {"num": "a chip holding a row number or a short label", "pill": "a rating word"}  # they show no value
SHARE = (8, 60)  # characters a text column's width share counts, at least and at most
MIN_TEXT_W = 1.0
PAD = {"l": 0.12, "c": 0.04, "r": 0.04}  # the block's inset on each side of a text cell, by alignment
HEAD_PAD = {"l": 0.24, "c": 0.06, "r": 0.06}
HEAD_SPLIT = 0.04  # the gap the block leaves before every header but the first
HEAD_AIR = 0.12  # the header's inset above and below its text, and some air
LABEL_INSET = 0.36  # width a label cell keeps beside its caption
LABEL_AIR = 0.3
PILL_PT, PILL_INSET = 10, 0.44  # a pill's bold size, and the width its column keeps beside its word
WORD_AIR = 0.02  # spare width beside a column's widest word: one exactly as wide as its box breaks on the page
WEB = re.compile(r"[^\W\d_]\.[^\W\d_]|://")  # in a word that is a web address, which may break after a slash
AFTER_SLASH = re.compile(r"(?<=/)(?=[^\W\d_])")
TEXT_STYLE = {"bold": (SIZE + 0.5, True, 1.02), "label": (11.5, True, 1.0), "txt": (SIZE, False, 1.04),
              "grey": (SIZE, False, 1.04)}


def _check_cell(row: int, column: int, cell: Mapping) -> None:
    """Refuse a num or pill cell that holds a point, or a num cell whose text holds a {token}: a chip or a pill cannot
    show a data value. Refuse a point beside a text that is not blank too: a cell shows one of them."""
    kind = cell.get("kind")
    where = "table row %d, column %d" % (row + 1, column + 1)
    if kind in CHIP_CELLS and "point" in cell:
        raise BodyError("%s: a %s cell is %s and shows no point; put the point in a txt or bold cell"
                        % (where, kind, CHIP_CELLS[kind]))
    text = cell.get("text")
    if kind == "num" and isinstance(text, str) and TOKEN_RE.search(text):
        raise BodyError("%s: a num cell is %s, not a data value; put the {token} in a txt or bold cell"
                        % (where, CHIP_CELLS[kind]))
    if "point" in cell and isinstance(text, str) and text.strip():
        raise BodyError("%s: a %s cell shows its text or its point, not both; take one out, or write the number in the "
                        "text as a {token}" % (where, kind))


def _cell_text(ctx: RenderCtx, row: int, column: int, cell: Mapping) -> str:
    _check_cell(row, column, cell)
    kind = cell.get("kind")
    if kind == "num":
        return ctx.text(cell["text"]) if "text" in cell else str(row + 1)
    if kind == "pill":
        return cell.get("text", "")
    if "point" in cell:
        return ctx.point_text(cell["point"])
    return ctx.text(cell.get("text", ""))


def _grid(ctx: RenderCtx, body: Mapping) -> tuple[list[str], list[list[tuple[str, str]]]]:
    """The shown headers and the rows as (kind, shown text) cells, after checking every row has one cell per column."""
    headers = [ctx.text(h) for h in body["columns"]]
    rows = body["rows"]
    bad = [k + 1 for k, row in enumerate(rows) if len(row) != len(headers)]
    if bad:
        raise BodyError("table rows %s need one cell per column (%d)" % (", ".join(map(str, bad)), len(headers)))
    if "aligns" in body and len(body["aligns"]) != len(headers):
        raise BodyError("aligns needs one entry per column (%d), not %d" % (len(headers), len(body["aligns"])))
    return headers, [[(cell["kind"], _cell_text(ctx, r, c, cell)) for c, cell in enumerate(row)]
                     for r, row in enumerate(rows)]


def _aligns(body: Mapping, columns: int) -> list[str]:
    if "aligns" in body:
        return list(body["aligns"])
    aligns = []
    for j in range(columns):
        cells = [row[j] for row in body["rows"]]
        values = [cell for cell in cells if "data_ref" in (cell.get("point") or {})]
        if {cell["kind"] for cell in cells} <= FIXED_W.keys():
            aligns.append("c")
        elif values and all("point" in cell or cell["kind"] == "grey" for cell in cells):
            aligns.append("r")  # a column of numbers, with n/a and placeholders among them
        else:
            aligns.append("l")
    return aligns


def _head_inset(column: int, align: str) -> float:
    """The width a header's box keeps beside its text."""
    return HEAD_PAD[align] + (HEAD_SPLIT if column else 0.0)


def _widest_word(column: int, header: str, cells: list, align: str) -> float:
    """The width a column needs for its widest single word to stay on one line, with the room its cell keeps beside
    it. A web address needs only its longest part between slashes, so that it does not take the room of the other
    columns, and a pill needs its whole text."""
    def widths(text: str, size: float, bold: bool, inset: float) -> list[float]:
        parts = [part for word in measure.words(text)
                 for part in (AFTER_SLASH.split(word) if WEB.search(word) else [word])]
        return [measure.width_pt(part, size, bold) / 72 + inset for part in parts]
    needs = widths(header, HEAD_SIZE, True, _head_inset(column, align))
    for kind, text in cells:
        size, bold, _ = TEXT_STYLE.get(kind, TEXT_STYLE["txt"])
        if kind == "pill":
            needs.append(measure.width_pt(text, PILL_PT, True) / 72 + PILL_INSET)
        else:
            needs += widths(text, size, bold, LABEL_INSET if kind == "label" else 2 * PAD[align])
    return max(needs, default=0.0) + WORD_AIR


def _shared(rest: float, shares: Mapping, least: Mapping) -> dict:
    """rest split by shares, with each column that would get less than its least raised to it and the others sharing
    what is left; where rest cannot hold every least, each column gets the same share of its own."""
    needed = math.fsum(least.values())
    if needed >= rest:
        return {j: rest * need / needed for j, need in least.items()}
    raised: dict = {}
    while True:
        open_shares = {j: share for j, share in shares.items() if j not in raised}
        left = rest - math.fsum(raised.values())
        split = {j: left * share / sum(open_shares.values()) for j, share in open_shares.items()}
        short = {j: least[j] for j, width in split.items() if width < least[j]}
        if not short:
            return {**raised, **split}
        raised = {**raised, **short}


def _widths(headers: list[str], rows: list, aligns: list[str], total: float) -> list[float]:
    """The width of each column. A column of chips or pills has its own, and the others share the rest by the length
    of their text, none below its least. Where that leaves too little for them, every column gives way alike, unless
    a word would break that the least widths keep whole."""
    fixed, shares = {}, {}
    for j, header in enumerate(headers):
        kinds = {row[j][0] for row in rows}
        if len(kinds) == 1 and kinds <= FIXED_W.keys():
            fixed[j] = FIXED_W[next(iter(kinds))]
        else:
            longest = max(len(text) for text in [header] + [row[j][1] for row in rows])
            shares[j] = min(max(longest, SHARE[0]), SHARE[1])
    rest = total - math.fsum(fixed.values())
    least = {j: _widest_word(j, headers[j], [row[j] for row in rows], aligns[j]) for j in shares}
    weights = [fixed.get(j, MIN_TEXT_W) for j in range(len(headers))]
    even = [total * w / math.fsum(weights) for w in weights]
    breaks = any(even[j] < need for j, need in least.items())
    if shares and (rest >= MIN_TEXT_W * len(shares) or (breaks and math.fsum(least.values()) <= rest)):
        widths = {**fixed, **_shared(rest, shares, least)}
        return [widths[j] for j in range(len(headers))]
    return even


def _cell_height(kind: str, text: str, width: float, align: str) -> float:
    if kind in FIXED_W:
        return CHIP_ROW_H
    size, bold, spacing = TEXT_STYLE.get(kind, TEXT_STYLE["txt"])
    if kind == "label":
        return measure.height_in(text, width - LABEL_INSET, size, bold, spacing) + LABEL_AIR
    return measure.height_in(text, width - 2 * PAD[align], size, bold, spacing) + TEXT_AIR


def _check_chips(ctx: RenderCtx, rows: list) -> None:
    """Report a fit warning for each chip label wider than the chip, which the chip would spill."""
    for kind, text in (cell for row in rows for cell in row):
        if kind == "num":
            ctx.warn_fit("table:", text, measure.width_pt(text, CHIP_PT, bold=True) / 72, CHIP_D)


def _chips(rows: list) -> tuple[str, ...]:
    """The shown text of each num cell, a row number or a chip label: render and ghost both draw it, and both ledgers
    register it as structural."""
    return tuple(text for row in rows for kind, text in row if kind == "num")


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    headers, rows = _grid(ctx, body)
    _check_chips(ctx, rows)
    aligns = _aligns(body, len(headers))
    widths = _widths(headers, rows, aligns, box.w)
    head_h = max([HEAD_MIN_H] + [measure.height_in(h, w - _head_inset(j, a), HEAD_SIZE, True) + HEAD_AIR
                                 for j, (h, w, a) in enumerate(zip(headers, widths, aligns))])
    room = box.h - head_h - HEAD_GAP
    needed = [max(_cell_height(kind, text, w, a) for (kind, text), w, a in zip(row, widths, aligns)) for row in rows]
    height = math.fsum(needed)  # sum() rounds differently before Python 3.12, which would move the rows
    heights = [max(min(ROW_H, room / len(rows)), h) for h in needed]
    if height > room:
        ctx.warn_fit("table:", headers[0] or rows[0][0][1], head_h + HEAD_GAP + height, box.h)
        heights = [max(MIN_ROW_H, h * room / height) for h in needed]
    elif math.fsum(heights) > room:
        heights = [h + (room - height) / len(rows) for h in needed]
    table(ctx.deck, ctx.slide, list(zip(headers, widths)), rows, y0=box.y, hh=head_h, rhh=heights, size=SIZE,
          x0=box.x, x_end=box.x + box.w, aligns=aligns, head_size=HEAD_SIZE)
    return Ledger().with_structural(*_chips(rows))


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    headers = [ctx.text(h) for h in body.get("columns", ())]
    rows = [[(cell.get("kind"), _cell_text(ctx, r, c, cell)) for c, cell in enumerate(row)]
            for r, row in enumerate(body.get("rows", ()))]
    lines = [" | ".join(headers)] if headers else []
    lines += [" | ".join(text for _, text in row) for row in rows]
    return ghost_frame(ctx, box, "Table", lines).with_structural(*_chips(rows))


COMPONENT = component("table", render, ghost, highlight_budget=0, text_on_fill=(
    ("inverse", "structure"), ("structure", "highlight"), ("structure", "wash_good"), ("structure", "wash_caution"),
    ("structure", "wash_bad"), ("structure", "wash_worst"), ("structure", "panel")))
