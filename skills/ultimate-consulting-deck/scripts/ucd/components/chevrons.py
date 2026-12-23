"""Chevrons: a row of process steps across the top of the box, each step's text in a column under it.

Each item names its step (label), drawn in the chevron, and may add a text below. The steps take the structure role;
highlight names the step drawn in the highlight role, and the ledger records its label. A label or text that needs
more room than its chevron or column gives reports a fit warning. A chevron's text area leaves out its notch and its
point, so it is much narrower than the chevron, and in a narrow panel nothing may be left of it; a label with a word
wider than that area, which would break inside the word, reports a fit warning too. A word that can break after a
hyphen, as Go-live does, needs room only for its widest piece.
"""
from collections.abc import Mapping

from ucd.components.base import (GHOST_FILL, GHOST_TEXT, BodyError, Ledger, RenderCtx, component, ghost_frame)
from ucd.draw import measure
from ucd.draw.blocks import chevron_room, chevrons
from ucd.draw.geometry import Box
from ucd.draw.primitives import tb

STEP_H = 0.58
STEP_PT = 12
GAP = 0.12
TEXT_GAP = 0.2  # between the chevrons and the texts under them
TEXT_PT = 11
FILL = "structure"
HIGHLIGHT = "highlight"
NO_ROOM = 0.01  # the room of a step too narrow for any text, above zero as warn_fit needs


def steps_fit(ctx: RenderCtx, kind: str, labels: list[str], total_w: float, h: float, gap: float, size: float) -> None:
    """Report a fit warning, labelled kind, for each label, in bold at size, that needs more height than its chevron's
    text area has in a row total_w wide, and for the widest word of each label when that area is narrower."""
    for k, label in enumerate(labels):
        width, height = chevron_room(k, len(labels), total_w, h, gap)
        width = max(width, NO_ROOM)
        word_w, word = max(((measure.width_pt(w, size, True) / 72, w) for w in measure.words(label)), default=(0.0, ""))
        ctx.warn_fit(kind + ":", word, word_w, width)
        ctx.warn_fit(kind + ":", label, measure.height_in(label, width, size, True), height)


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    items = body["items"]
    names = [item["label"] for item in items]
    if len(set(names)) != len(names):
        raise BodyError("chevron labels must differ, since highlight names one")
    if "highlight" in body and body["highlight"] not in names:
        raise BodyError("highlight %r is not one of the steps %s" % (body["highlight"], ", ".join(names)))
    marked = names.index(body["highlight"]) if "highlight" in body else None
    labels = [ctx.text(name) for name in names]
    colors = tuple(HIGHLIGHT if k == marked else FILL for k in range(len(items)))
    steps_fit(ctx, "chevrons", labels, box.w, STEP_H, GAP, STEP_PT)
    xs, width = chevrons(ctx.deck, ctx.slide, box.x, box.y, box.w, labels, h=STEP_H, gap=GAP, colors=colors,
                         size=STEP_PT)
    top = box.y + STEP_H + TEXT_GAP
    for x, item in zip(xs, items):
        if item.get("text"):
            tb(ctx.deck, ctx.slide, x, top, width, box.y + box.h - top, ctx.text(item["text"]), size=TEXT_PT)
    return Ledger() if marked is None else Ledger().with_highlights(labels[marked])


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = [": ".join(part for part in (ctx.text(item.get("label")), ctx.text(item.get("text"))) if part)
             for item in body.get("items", ()) if isinstance(item, Mapping)]
    return ghost_frame(ctx, box, "Process steps", lines)


COMPONENT = component("chevrons", render, ghost, highlight_budget=1, text_on_fill=(
    ("structure", HIGHLIGHT), ("inverse", FILL), (GHOST_TEXT, GHOST_FILL)))
