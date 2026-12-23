"""Four columns: three or four issues side by side, each a round icon, a heading, bullets and a closing implication.

Each column names its heading (head), an icon from the small set, its bullets and an optional implication. Give every
column an implication or none: the implications sit in boxes along the bottom, captioned Implication. highlight names
the column whose implication box takes the highlight fill, and the ledger records the caption and the implication
drawn on it; the other boxes take the panel fill. The block spans the content width, so the body takes a full-width
box at least MIN_H tall, as layout full gives. Bullets or an implication that need more room than they get report a
fit warning.
"""
from collections.abc import Mapping

from ucd.components.base import (GHOST_FILL, GHOST_TEXT, BodyError, Ledger, RenderCtx, component, ghost_frame)
from ucd.draw.blocks import four_columns
from ucd.draw.geometry import CW, XL, Box

ICON_TOP = 0.55  # from the top of the box to the middle of the icons
IMPL_ROOM = 1.6  # from the top of the implication boxes to the bottom of the box
MIN_H = 4.0  # the bullets keep half an inch
IMPL_LABEL = "Implication"
WIDTH_SLACK = 0.01


def _check(body: Mapping, box: Box) -> list:
    if abs(box.x - XL) > WIDTH_SLACK or abs(box.w - CW) > WIDTH_SLACK or box.h < MIN_H:
        raise BodyError("four columns span the content width and need %.1f in of height, so layout full, not a box "
                        "%.2f by %.2f in" % (MIN_H, box.w, box.h))
    implications = [column.get("implication") for column in body["columns"]]
    given = [text is not None for text in implications]
    if any(given) and not all(given):
        raise BodyError("four columns need an implication in every column or in none")
    heads = [column["head"] for column in body["columns"]]
    if "highlight" in body and (body["highlight"] not in heads or not all(given)):
        raise BodyError("highlight %r must name one of the columns %s, and the columns need implications"
                        % (body["highlight"], ", ".join(heads)))
    return implications if all(given) else []


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    implications = [ctx.text(text) for text in _check(body, box)]
    columns = body["columns"]
    heads = [column["head"] for column in columns]
    marked = heads.index(body["highlight"]) if "highlight" in body else -1  # -1 marks no column
    four_columns(ctx.deck, ctx.slide, [ctx.text(head) for head in heads], [column["icon"] for column in columns],
                 [[ctx.text(item) for item in column["bullets"]] for column in columns], implications,
                 highlight=marked, impl_label=IMPL_LABEL, y_icon=box.y + ICON_TOP, impl_y=box.y + box.h - IMPL_ROOM)
    return Ledger() if marked < 0 else Ledger().with_highlights(IMPL_LABEL, implications[marked])


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = ["%s: %s" % (ctx.text(column.get("head")), "; ".join(ctx.text(item) for item in column.get("bullets", ())))
             for column in body.get("columns", ()) if isinstance(column, Mapping)]
    return ghost_frame(ctx, box, "Issue columns", lines)


COMPONENT = component("four_columns", render, ghost, highlight_budget=2, text_on_fill=(
    ("structure", "highlight"), ("text", "panel"), (GHOST_TEXT, GHOST_FILL)))
