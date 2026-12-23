"""What changed: for a decision question, one row per change: what changed on a solid label, how things stood before,
how they stand now, and why.

Each row names its label, from, to and why, and any of them may hold {tokens}. The from text is set quiet and the to
text in bold, so a row reads as a move from one state to the next. The rows are laid out by risk_table.draw_rows, so a
row takes the height its text needs, and rows that need more height than the box gives close up together and report a
fit warning. Nothing is drawn in the highlight role.
"""
from collections.abc import Mapping

from ucd.components.base import GHOST_FILL, GHOST_TEXT, Ledger, RenderCtx, component, ghost_frame
from ucd.components.risk_table import draw_rows
from ucd.draw.geometry import Box

HEADERS = ("What changed", "From", "To", "Why")
ALIGNS = ("l", "l", "l", "l")
SHARES = (0.2, 0.25, 0.25, 0.3)  # of the box's width


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    rows = [[("label", ctx.text(row["label"])), ("grey", ctx.text(row["from"])), ("bold", ctx.text(row["to"])),
             ("txt", ctx.text(row["why"]))] for row in body["rows"]]
    draw_rows(ctx, "what_changed:", HEADERS, [box.w * share for share in SHARES], rows, ALIGNS, box)
    return Ledger()


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = ["%s: from %s to %s" % (ctx.text(row.get("label")), ctx.text(row.get("from")), ctx.text(row.get("to")))
             for row in body.get("rows", ())]
    return ghost_frame(ctx, box, "What changed", lines)


COMPONENT = component("what_changed", render, ghost, highlight_budget=0, text_on_fill=(
    ("inverse", "structure"), (GHOST_TEXT, GHOST_FILL)))
