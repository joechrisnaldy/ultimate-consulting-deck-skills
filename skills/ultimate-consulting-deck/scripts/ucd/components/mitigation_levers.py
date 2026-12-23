"""Mitigation levers: one column per lever in the levers register, each under a header naming the lever and counting
its measures, with the measures stacked below, each tagged with chips for the risks it addresses.

The body holds no levers. They are read from registers.levers in register order, two to four of them. icons may name
one icon from the small set per lever, in register order; a lever's icon is ICON otherwise. Each header is a structure
rect holding the white icon and the lever's name with its measure count, "(n)". Below it each measure shows its name
over its description, as blocks.stack_items draws them, then one chip per risk it addresses, numbered as the risk table
numbers it (risk_table.risk_numbers), lowest first; a dashed rule parts the measures. A measure that addresses a risk
the register does not hold has no number to show and is a BodyError, as are fewer than two levers or more than four,
an icons list of another length, or a box too narrow for the columns. Texts may hold {tokens}. A column taller than
the box reports a fit warning. The chips take the highlight fill; the ledger registers their numerals and the counts
as structural, so they use none of the highlight budget (components.base).
"""
import math
from collections.abc import Mapping

from pptx.enum.dml import MSO_LINE_DASH_STYLE as DASH

from ucd.components.base import GHOST_FILL, GHOST_TEXT, BodyError, Ledger, RenderCtx, component, ghost_frame
from ucd.components.risk_table import register_entries, risk_numbers
from ucd.draw import measure
from ucd.draw.blocks import stack_items
from ucd.draw.geometry import Box
from ucd.draw.primitives import chip, icon_circle, line, rect, tb, text_role
from ucd.spec.registers import lever_head

REGISTER = "levers"
LEVERS = (2, 4)  # the fewest and the most columns
ICON = "shield"
COL_GAP = 0.25
MIN_COL_W = 2.0
WIDTH_SLACK = 0.01  # a column this much under MIN_COL_W is drawn: split_55 gives three levers 6.4955 in, not 6.5 in
HEAD_MIN_H = 0.6
HEAD_PT = 12
HEAD_AIR = 0.2  # the header's height beyond its wrapped name
ICON_D = 0.4
PAD = 0.12  # the inset of the header's icon and of the measures from the column's sides
ICON_GAP = 0.1  # between the icon and the lever's name
ITEM_TOP = 0.15  # between the header and the first measure
CHIP_D, CHIP_PT = 0.3, 10
CHIP_STEP = 0.36  # from one chip's centre to the next, across and down
ITEM_GAP = 0.2  # between a measure's chips and the next measure, with the dashed rule in the middle


def _levers(ctx: RenderCtx, body: Mapping) -> list[tuple[Mapping, str]]:
    """Each lever with its icon, after checking the levers, the icons and the risks each measure addresses."""
    levers = register_entries(ctx, REGISTER)
    if not LEVERS[0] <= len(levers) <= LEVERS[1]:
        raise BodyError("mitigation levers draw %d to %d levers, and registers.levers holds %d"
                        % (LEVERS[0], LEVERS[1], len(levers)))
    icons = list(body.get("icons") or [ICON] * len(levers))
    if len(icons) != len(levers):
        raise BodyError("icons names one icon per lever (%d), not %d" % (len(levers), len(icons)))
    numbers = risk_numbers(ctx)
    unknown = sorted({risk for lever in levers for item in lever.get("items") or ()
                      for risk in item.get("addresses") or () if risk not in numbers})
    if unknown:
        raise BodyError("measures address risks the risks register does not hold: %s" % ", ".join(unknown))
    return list(zip(levers, icons))


def _header(ctx: RenderCtx, x: float, y: float, w: float, h: float, icon_name: str, text: str) -> None:
    deck, s = ctx.deck, ctx.slide
    rect(deck, s, x, y, w, h, fill="structure")
    icon_circle(deck, s, x + PAD + ICON_D / 2, y + h / 2, ICON_D, icon_name, fill="structure")
    left = PAD + ICON_D + ICON_GAP
    tb(deck, s, x + left, y, w - left - PAD, h, text, size=HEAD_PT, bold=True, anchor="m",
       color=text_role(deck, "structure"))


def _chips(ctx: RenderCtx, x: float, y: float, w: float, numerals: list[str]) -> float:
    """Draw the chips in rows from (x, y) across w; returns the y below them."""
    per_row = max(1, int((w - CHIP_D) // CHIP_STEP) + 1)
    for k, numeral in enumerate(numerals):
        row, col = divmod(k, per_row)
        chip(ctx.deck, ctx.slide, x + CHIP_D / 2 + col * CHIP_STEP, y + CHIP_D / 2 + row * CHIP_STEP, numeral,
             d=CHIP_D, size=CHIP_PT)
    rows = math.ceil(len(numerals) / per_row)
    return y + (rows - 1) * CHIP_STEP + CHIP_D if rows else y


def _column(ctx: RenderCtx, lever: Mapping, x: float, y: float, w: float, numbers: dict) -> tuple[float, list[str]]:
    """Draw a lever's measures from y down; returns the y below the last and the numerals its chips show."""
    shown = []
    items = list(lever.get("items") or ())
    for k, item in enumerate(items):
        y = stack_items(ctx.deck, ctx.slide, x, y, w, [(ctx.text(item.get("name")), ctx.text(item.get("desc")))],
                        sep=False, gap=0, max_y=math.inf)
        numerals = sorted({numbers[risk] for risk in item.get("addresses") or ()}, key=int)
        y = _chips(ctx, x, y, w, numerals)
        shown += numerals
        if k < len(items) - 1:
            line(ctx.deck, ctx.slide, x, y + ITEM_GAP / 2, x + w, y + ITEM_GAP / 2, color="rule", w=0.5,
                 dash=DASH.DASH)
            y += ITEM_GAP
    return y, shown


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    levers = _levers(ctx, body)
    col_w = (box.w - (len(levers) - 1) * COL_GAP) / len(levers)
    if col_w < MIN_COL_W - WIDTH_SLACK:
        raise BodyError("%d lever columns need a box at least %.2f in wide, not %.2f in"
                        % (len(levers), len(levers) * MIN_COL_W + (len(levers) - 1) * COL_GAP, box.w))
    heads = [ctx.text(lever_head(lever)) for lever, _ in levers]
    text_w = col_w - 2 * PAD - ICON_D - ICON_GAP
    head_h = max([HEAD_MIN_H] + [measure.height_in(head, text_w, HEAD_PT, True) + HEAD_AIR for head in heads])
    numbers = risk_numbers(ctx)
    structural = [head[head.rindex("(") + 1:-1] for head in heads]
    bottoms = []
    for k, ((lever, icon_name), head) in enumerate(zip(levers, heads)):
        x = box.x + k * (col_w + COL_GAP)
        _header(ctx, x, box.y, col_w, head_h, icon_name, head)
        bottom, shown = _column(ctx, lever, x + PAD, box.y + head_h + ITEM_TOP, col_w - 2 * PAD, numbers)
        bottoms.append((bottom, head))
        structural += shown
    bottom, head = max(bottoms)
    ctx.warn_fit("mitigation_levers:", head, bottom - box.y, box.h)
    return Ledger().with_structural(*structural)


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = ["%s: %s" % (ctx.text(lever.get("name")), ", ".join(ctx.text(item.get("name"))
                                                              for item in lever.get("items") or ()))
             for lever in register_entries(ctx, REGISTER)]
    return ghost_frame(ctx, box, "Mitigation levers", lines)


COMPONENT = component("mitigation_levers", render, ghost, highlight_budget=0, text_on_fill=(
    ("inverse", "structure"), ("structure", "highlight"), (GHOST_TEXT, GHOST_FILL)))
