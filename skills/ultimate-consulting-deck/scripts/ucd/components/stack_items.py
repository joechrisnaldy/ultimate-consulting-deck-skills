"""Stack items: items down the box, each a bold name over its description, with an optional small tag line.

Each item takes the height its wrapped text needs, and a dashed rule parts one item from the next. Items that run
past the bottom of the box report a fit warning. Nothing is drawn in the highlight role.
"""
from collections.abc import Mapping

from ucd.components.base import GHOST_FILL, GHOST_TEXT, Ledger, RenderCtx, component, ghost_frame
from ucd.draw.blocks import stack_items
from ucd.draw.geometry import Box


def _item(ctx: RenderCtx, item: Mapping) -> tuple:
    shown = (ctx.text(item["name"]), ctx.text(item["desc"]))
    return shown + (ctx.text(item["tag"]),) if item.get("tag") else shown


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    stack_items(ctx.deck, ctx.slide, box.x, box.y, box.w, [_item(ctx, item) for item in body["items"]],
                max_y=box.y + box.h)
    return Ledger()


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = [": ".join(part for part in (ctx.text(item.get("name")), ctx.text(item.get("desc"))) if part)
             for item in body.get("items", ()) if isinstance(item, Mapping)]
    return ghost_frame(ctx, box, "Stacked items", lines)


COMPONENT = component("stack_items", render, ghost, highlight_budget=0, text_on_fill=((GHOST_TEXT, GHOST_FILL),))
