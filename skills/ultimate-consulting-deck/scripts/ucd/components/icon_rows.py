"""Icon rows: one row per item, a round icon at the left with a bold label and a line of text beside it.

Each item names an icon from the small set, a label and an optional text. Rows spread down the box, between MIN_STEP
and MAX_STEP apart, and the text under each label takes the rest of its row. Rows that need more height than the box
gives report a fit warning. The icons sit on the structure role, so the rows use no highlight.
"""
from collections.abc import Mapping

from ucd.components.base import GHOST_FILL, GHOST_TEXT, Ledger, RenderCtx, component, ghost_frame
from ucd.draw.blocks import icon_rows
from ucd.draw.geometry import Box

MIN_STEP = 0.82  # the label's line and two lines of text
MAX_STEP = 1.6
TEXT_TOP = 0.3  # from the top of a row to its text, with the space under the text


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    items = [(item["icon"], ctx.text(item["label"]), ctx.text(item.get("text", ""))) for item in body["items"]]
    step = min(MAX_STEP, box.h / len(items))
    if step < MIN_STEP:
        ctx.warn_fit("icon_rows:", items[0][1], len(items) * MIN_STEP, box.h)
        step = MIN_STEP
    icon_rows(ctx.deck, ctx.slide, box.x, box.y, box.w, items, step=step, text_h=step - TEXT_TOP)
    return Ledger()


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = [": ".join(part for part in (ctx.text(item.get("label")), ctx.text(item.get("text"))) if part)
             for item in body.get("items", ()) if isinstance(item, Mapping)]
    return ghost_frame(ctx, box, "Icon rows", lines)


COMPONENT = component("icon_rows", render, ghost, highlight_budget=0, text_on_fill=((GHOST_TEXT, GHOST_FILL),))
