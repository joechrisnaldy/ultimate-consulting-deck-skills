"""Band: the slide's key message as one wide strip in the highlight role, with an optional icon at its left.

The strip is as tall as its wrapped text needs, at least MIN_H, and sits in the middle of its box. Text that needs
more height than the box gives is drawn at the box's height, and the text box reports the fit warning.
"""
from collections.abc import Mapping

from ucd.components.base import (GHOST_CAPTION_H, GHOST_FILL, GHOST_GAP, GHOST_LINE_PT, GHOST_PAD, GHOST_SLACK,
                                 GHOST_TEXT, Ledger, RenderCtx, component, ghost_frame)
from ucd.draw import measure
from ucd.draw.furniture import band
from ucd.draw.geometry import Box

SIZE = 13.5
SPACING = 1.05
PAD_Y = 0.25
MIN_H = 0.9
TEXT_INSET = {True: 1.1, False: 0.48}  # width the strip keeps beside its text, with an icon and without
FILL = "highlight"
TEXT = "structure"


def _strip(box: Box, text: str, with_icon: bool) -> Box:
    needed = measure.height_in(text, box.w - TEXT_INSET[with_icon], SIZE, spacing=SPACING) + 2 * PAD_Y
    h = min(max(needed, MIN_H), box.h)
    return Box(box.x, box.y + (box.h - h) / 2, box.w, h)


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    text = ctx.text(body.get("text", ""))
    icon_name = body.get("icon")
    strip = _strip(box, text, bool(icon_name))
    band(ctx.deck, ctx.slide, strip.y, strip.h, text, fill=FILL, color=TEXT, size=SIZE, icon_name=icon_name,
         x=strip.x, w=strip.w)
    return Ledger().with_highlights(text)


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    text = ctx.text(body.get("text", ""))
    needed = (2 * GHOST_PAD + GHOST_CAPTION_H + GHOST_GAP + GHOST_SLACK
              + measure.height_in(text, box.w - 2 * GHOST_PAD, GHOST_LINE_PT))
    h = min(max(needed, MIN_H), box.h)
    return ghost_frame(ctx, Box(box.x, box.y + (box.h - h) / 2, box.w, h), "Band", [text])


COMPONENT = component("band", render, ghost, highlight_budget=1,
                      text_on_fill=((TEXT, FILL), (GHOST_TEXT, GHOST_FILL)))
