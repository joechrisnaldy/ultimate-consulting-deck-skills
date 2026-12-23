"""Risk table: every risk in the risks register, one row each: a number chip, the risk's name, its evidence and its
inherent rating on a pill.

The body holds no rows. They are read from registers.risks in register order, so a slide always draws the register as
it stands, and chip k is the k-th risk, the number mitigation levers tag a measure with (risk_numbers). An empty
register is a BodyError. Texts may hold {tokens}.

draw_rows lays out this table, the residual table and the what-changed table with blocks.table. Each row takes the
height its text needs and at least MIN_ROW_H, which holds a number chip or a rating pill with air around it, so the
body box holds eight rows; rows then grow toward an even share of the box, up to ROW_H, as far as the box allows.
Rows that need more height than the box gives close up together to fit it, never past its bottom edge, and report a
fit warning naming the first row, or, when there are more rows than the box holds however short their text, the two
counts. The number chips take the highlight fill; the ledger registers their numerals as
structural, so they use none of the highlight budget (components.base).
"""
import math
from collections.abc import Mapping, Sequence

from ucd.components.base import GHOST_FILL, GHOST_TEXT, BodyError, Ledger, RenderCtx, component, ghost_frame
from ucd.components.table import (FIXED_W, HEAD_AIR, HEAD_GAP, HEAD_MIN_H, HEAD_PAD, HEAD_SIZE, LABEL_AIR,
                                  LABEL_INSET, PAD, ROW_H, SIZE, TEXT_AIR, TEXT_STYLE)
from ucd.components.table import MIN_ROW_H as SHRUNK_ROW_H
from ucd.draw import measure
from ucd.draw.blocks import table
from ucd.draw.geometry import Box

REGISTER = "risks"
HEADERS = ("#", "Risk", "Evidence", "Before action")
ALIGNS = ("c", "l", "l", "c")
NAME_SHARE = 0.38  # of the width the chip and pill columns leave; the evidence takes the rest
MIN_TEXT_W = 1.0  # the least width the name and the evidence columns each keep
MIN_ROW_H = 0.55  # a row holds a number chip (0.36 in) or a rating pill (0.34 in) with air around it
SLACK = 1e-6  # rows that fill the box exactly fit it


def register_entries(ctx: RenderCtx, name: str) -> list[Mapping]:
    """The entries of the register name, in register order."""
    register = (ctx.spec.deck.get("registers") or {}).get(name) or ()
    return [entry for entry in register if isinstance(entry, Mapping)]


def register_risks(ctx: RenderCtx) -> list[Mapping]:
    """The risks register's entries; an empty register is a BodyError."""
    risks = register_entries(ctx, REGISTER)
    if not risks:
        raise BodyError("the risks register holds no risks, so the table has no rows; add the case's risks to "
                        "registers.risks")
    return risks


def risk_numbers(ctx: RenderCtx) -> dict:
    """Each risk id's numeral: its place in the risks register, counted from 1, as the risk table's chips show it."""
    return {risk.get("id"): str(k) for k, risk in enumerate(register_entries(ctx, REGISTER), start=1)}


def _cell_height(kind: str, text: str, width: float, align: str) -> float:
    """The height a cell's text needs in a column width wide; a chip or a pill needs only the row's floor."""
    if kind in FIXED_W:
        return 0.0
    size, bold, spacing = TEXT_STYLE.get(kind, TEXT_STYLE["txt"])
    if kind == "label":
        return measure.height_in(text, width - LABEL_INSET, size, bold, spacing) + LABEL_AIR
    return measure.height_in(text, width - 2 * PAD[align], size, bold, spacing) + TEXT_AIR


def _grown(needed: list[float], even: float, room: float) -> list[float]:
    """Rows grown toward even as far as room allows, each closing the same fraction of its gap to even; every row
    keeps at least what it needs."""
    target = [max(h, even) for h in needed]
    total = math.fsum(needed)
    extra = math.fsum(target) - total
    if extra <= 0:
        return needed
    share = min(1.0, (room - total) / extra)
    return [h + (t - h) * share for h, t in zip(needed, target)]


def _too_tall(rows: Sequence[Sequence[tuple[str, str]]], room: float) -> str:
    """What a fit warning quotes: the first row's text, which can be cut, or the counts when no text can be cut far
    enough, because the rows alone need more than room."""
    if len(rows) * MIN_ROW_H > room + SLACK:
        return "%d rows; the box holds %d" % (len(rows), int((room + SLACK) // MIN_ROW_H))
    return next((text for kind, text in rows[0] if kind not in FIXED_W), rows[0][0][1])


def draw_rows(ctx: RenderCtx, label: str, headers: Sequence[str], widths: Sequence[float],
              rows: Sequence[Sequence[tuple[str, str]]], aligns: Sequence[str], box: Box) -> None:
    """Draw rows of (kind, shown text) cells, as blocks.table draws its cells, under a header band across box, each
    column as wide as widths gives it. The row heights are the module docstring's; label begins the fit warning."""
    head_h = max([HEAD_MIN_H] + [measure.height_in(h, w - HEAD_PAD[a], HEAD_SIZE, True) + HEAD_AIR
                                 for h, w, a in zip(headers, widths, aligns)])
    room = max(box.h - head_h - HEAD_GAP, 0.0)
    needed = [max([MIN_ROW_H] + [_cell_height(kind, text, w, a) for (kind, text), w, a in zip(row, widths, aligns)])
              for row in rows]
    total = math.fsum(needed)  # sum() rounds differently before Python 3.12, which would move the rows
    if total > room + SLACK:
        ctx.warn_fit(label, _too_tall(rows, room), head_h + HEAD_GAP + total, box.h)
        heights = [max(SHRUNK_ROW_H, h * room / total) for h in needed]
    else:
        heights = _grown(needed, min(ROW_H, room / len(rows)), room)
    table(ctx.deck, ctx.slide, list(zip(headers, widths)), [list(row) for row in rows], y0=box.y, hh=head_h,
          rhh=heights, size=SIZE, x0=box.x, x_end=box.x + box.w, aligns=list(aligns), head_size=HEAD_SIZE)


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    risks = register_risks(ctx)
    rest = box.w - FIXED_W["num"] - FIXED_W["pill"]
    if rest < 2 * MIN_TEXT_W:
        raise BodyError("a risk table needs a box at least %.2f in wide, not %.2f in"
                        % (box.w - rest + 2 * MIN_TEXT_W, box.w))
    widths = [FIXED_W["num"], rest * NAME_SHARE, rest * (1 - NAME_SHARE), FIXED_W["pill"]]
    rows = [[("num", str(k)), ("bold", ctx.text(risk.get("name"))), ("txt", ctx.text(risk.get("evidence"))),
             ("pill", risk["inherent"])] for k, risk in enumerate(risks, start=1)]
    draw_rows(ctx, "risk_table:", HEADERS, widths, rows, ALIGNS, box)
    return Ledger().with_structural(*(row[0][1] for row in rows))


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = ["%s: %s" % (ctx.text(risk.get("name")), ctx.text(risk.get("inherent")))
             for risk in register_entries(ctx, REGISTER)]
    return ghost_frame(ctx, box, "Risk table", lines)


COMPONENT = component("risk_table", render, ghost, highlight_budget=0, text_on_fill=(
    ("inverse", "structure"), ("structure", "highlight"), ("structure", "wash_good"), ("structure", "wash_caution"),
    ("structure", "wash_bad"), ("structure", "wash_worst"), (GHOST_TEXT, GHOST_FILL)))
