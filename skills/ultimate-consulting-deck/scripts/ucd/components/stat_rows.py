"""Stat rows: one row per item, a big figure in a left column with its label and a line of text beside it.

Each item's point is its figure, shown as its formatted value, or a placeholder's name in brackets, which is written
small and wrapped in the figure's column; label and text explain it. Rows are STEP apart, closer when the box is short,
but never closer than MIN_STEP: rows that need more height than the box gives report a fit warning. A figure wider than
its column reports a fit warning too, and so does a placeholder's name taller than the figure's box, and a text that
runs down onto the rule under its row. The figures take the structure role, so the rows use no highlight.
"""
from collections.abc import Mapping

from ucd.components.base import (
    GHOST_FILL, GHOST_TEXT, PLACEHOLDER_PT, Ledger, RenderCtx, component, ghost_frame, is_placeholder)
from ucd.draw import measure
from ucd.draw.blocks import stat_rows
from ucd.draw.geometry import Box

STEP = 1.6
FIGURE_H = 0.85  # the height of stat_rows' box for a figure
MIN_STEP = 0.9  # over FIGURE_H, and the text keeps two lines
BIG_W = 1.85
BIG_PT = 30
TEXT_PT, TEXT_SPACING = 11, 1.03  # stat_rows' text beside the figure
TEXT_LEFT, TEXT_TOP = 0.09, 0.4  # where that text starts: past the figure's column, and down from the top of its row
RULE_UP = 0.07  # stat_rows' rule under a row stands this far above the next row
RULE_GAP = 0.02  # kept clear between a text and the rule under it


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    stats = [(ctx.point_text(item["point"]), ctx.text(item["label"]), ctx.text(item.get("text", "")))
             for item in body["items"]]
    step = min(STEP, box.h / len(stats))
    if step < MIN_STEP:
        ctx.warn_fit("stat_rows:", stats[0][1], len(stats) * MIN_STEP, box.h)
        step = MIN_STEP
    missing = [is_placeholder(item["point"]) for item in body["items"]]
    for (figure, _, _), gap in zip(stats, missing):
        if gap:
            ctx.warn_fit("stat_rows:", figure, ctx.name_height("stat_rows:", figure, BIG_W), FIGURE_H)
        else:
            ctx.warn_fit("stat_rows:", figure, measure.width_pt(figure, BIG_PT, bold=True) / 72, BIG_W)
    room = step - RULE_UP - TEXT_TOP - RULE_GAP
    for _, _, text in stats[:-1]:  # the last row has no rule under it
        ctx.warn_fit("stat_rows:", text, measure.height_in(text, box.w - BIG_W - TEXT_LEFT, TEXT_PT,
                                                           spacing=TEXT_SPACING), room)
    stat_rows(ctx.deck, ctx.slide, box.x, box.y, box.w, stats, step=step, big_w=BIG_W,
              big_size=[PLACEHOLDER_PT if gap else BIG_PT for gap in missing])
    return Ledger()


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = ["%s %s" % (ctx.point_text(item.get("point")), ctx.text(item.get("label")))
             for item in body.get("items", ()) if isinstance(item, Mapping)]
    return ghost_frame(ctx, box, "Big numbers", lines)


COMPONENT = component("stat_rows", render, ghost, highlight_budget=0, text_on_fill=((GHOST_TEXT, GHOST_FILL),))
