"""Venn: two overlapping sets on a dark panel, each captioned at its side, with the shared part filled and labelled.

left and right caption the two sets, each a label and an optional text under it; center labels the shared part, a
large label and an optional text. The diagram draws for a dark page, so the box takes the structure fill first. The
circles are as large as the box allows, at most R_MAX, and a box too small for R_MIN is a BodyError. The shared part
takes the highlight fill, and the ledger records the text drawn on it. The captions sit in boxes of fixed size, so
each one that needs more room than its box reports a fit warning. A side caption is centred SIDE_OFFSET radii out from
its circle's centre, where the shared part's edge lies, since the centres are a radius apart; so a caption line wider
than that room on both sides, less LENS_GAP, would run into the shared part, and reports a fit warning too. The room
shrinks with the radius, so a caption that clears the shared part in a full-width box can need one in a narrow slot.
The shared part narrows above and below its middle, and its text is in the panel's own colour, so a line of that text
wider than the part is where the line stands would lose its ends on the panel, and reports a fit warning. So does a
word wider than the part is at its middle, which would break, unless it can break after a hyphen, as Win-win does.
"""
import math
from collections.abc import Mapping

from ucd.components.base import (GHOST_FILL, GHOST_TEXT, BodyError, Ledger, RenderCtx, component, ghost_frame)
from ucd.draw import measure
from ucd.draw.blocks import venn
from ucd.draw.geometry import Box
from ucd.draw.primitives import rect

PANEL = "structure"
PAD = 0.3
R_MAX, R_MIN = 1.7, 0.8
SIDE_OFFSET = 0.55  # venn sets each side caption this share of the radius out from its circle's centre
SIDE_W = 2.0  # venn's side caption boxes
SIDE_LABEL = (22, 0.45)  # venn's side label: bold size and box height
SIDE_TEXT = (11, 0.6)  # venn's side text: size and box height
CENTER = (22, 11, 1.1)  # venn's shared part: the label's bold size, the text's size and the box height
LENS_GAP = 0.05  # kept clear between a side caption and the shared part
NO_ROOM = 0.01  # the room of a line past the shared part's end, above zero as warn_fit needs


def _radius(box: Box) -> float:
    """The largest radius at most R_MAX whose circles, a radius apart, and side captions fit inside the padded box."""
    half_w, half_h = box.w / 2 - PAD, box.h / 2 - PAD
    side = (half_w - SIDE_W / 2) / (0.5 + SIDE_OFFSET)  # the side captions reach out past the circles
    return min(R_MAX, half_h, side, half_w / 1.5)


def _fits(ctx: RenderCtx, parts: list[tuple[str, float, bool]], width: float, height: float) -> None:
    needed = sum(measure.height_in(text, width, size, bold) for text, size, bold in parts if text)
    ctx.warn_fit("venn:", next((text for text, _, _ in parts if text), ""), needed, height)


def _clears_lens(ctx: RenderCtx, text: str, size: float, bold: bool, r: float) -> None:
    """Report a fit warning when the widest line of a side caption runs into the shared part."""
    if not text.strip():
        return
    widest = max(measure.width_pt(line, size, bold) / 72 for line in measure.wrap_lines(text, SIDE_W, size, bold))
    ctx.warn_fit("venn:", text, widest, 2 * (SIDE_OFFSET * r - LENS_GAP))


def _inside_lens(ctx: RenderCtx, parts: list[tuple[str, float, bool]], r: float) -> None:
    """Report a fit warning for each word of the shared part's text wider than the part, r at its middle, and for each
    line wider than the part is at the line's top or bottom edge, whichever is further from the middle. A line that is
    only a piece of such a word is left out, since the warning on the word covers it."""
    broken = []
    for text, size, bold in parts:
        for word in measure.words(text):
            needed = measure.width_pt(word, size, bold) / 72
            ctx.warn_fit("venn:", word, needed, r)
            if needed > r:
                broken.append(word)
    lines = [(line, size, bold) for text, size, bold in parts for line in measure.wrap_lines(text, r, size, bold)]
    top = -sum(size * measure.LINE / 72 for _, size, _ in lines) / 2
    for line, size, bold in lines:
        bottom = top + size * measure.LINE / 72
        reach = max(r * r - max(-top, bottom) ** 2, 0.0)
        if not any(line in word for word in broken):
            ctx.warn_fit("venn:", line, measure.width_pt(line, size, bold) / 72, max(2 * math.sqrt(reach) - r, NO_ROOM))
        top = bottom


def _caption(ctx: RenderCtx, side: Mapping) -> tuple[str, str]:
    return ctx.text(side.get("label", "")), ctx.text(side.get("text", ""))


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    r = _radius(box)
    if r < R_MIN:
        raise BodyError("a Venn diagram needs a box of at least %.2f by %.2f in, not %.2f by %.2f in"
                        % (2 * ((0.5 + SIDE_OFFSET) * R_MIN + SIDE_W / 2 + PAD), 2 * (R_MIN + PAD), box.w, box.h))
    left, right, center = (_caption(ctx, body[key]) for key in ("left", "right", "center"))
    for label, text in (left, right):
        _fits(ctx, [(label, SIDE_LABEL[0], True)], SIDE_W, SIDE_LABEL[1])
        _fits(ctx, [(text, SIDE_TEXT[0], False)], SIDE_W, SIDE_TEXT[1])
        _clears_lens(ctx, label, SIDE_LABEL[0], True, r)
        _clears_lens(ctx, text, SIDE_TEXT[0], False, r)
    shown = center if center[1] else center[:1]  # venn writes one paragraph per entry, the first one large
    parts = list(zip(shown, CENTER[:2], (True, False)))
    _fits(ctx, parts, r, CENTER[2])
    _inside_lens(ctx, parts, r)
    rect(ctx.deck, ctx.slide, box.x, box.y, box.w, box.h, fill=PANEL)
    venn(ctx.deck, ctx.slide, box.x + box.w / 2, box.y + box.h / 2, r, r, left[0], left[1], right[0], right[1],
         center=shown)
    on_fill = "\n".join(shown)  # the text of the box venn draws on the shared part, a line per paragraph
    return Ledger().with_highlights(on_fill) if on_fill.strip() else Ledger()


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = []
    for name, key in (("Left", "left"), ("Right", "right"), ("Shared", "center")):
        side = body.get(key)
        if isinstance(side, Mapping):
            lines.append("%s: %s" % (name, " - ".join(part for part in _caption(ctx, side) if part)))
    return ghost_frame(ctx, box, "Venn diagram", lines)


COMPONENT = component("venn", render, ghost, highlight_budget=1, text_on_fill=(
    ("inverse", PANEL), ("ghost", PANEL), ("structure", "highlight"), (GHOST_TEXT, GHOST_FILL)))
