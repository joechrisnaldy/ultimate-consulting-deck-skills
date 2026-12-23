"""Picture: an exhibit that cannot be redrawn, such as a photo, a map or a diagram, shown whole in the middle of its
box, with an optional caption under it.

path names a PNG or JPEG file in the spec folder, such as one extract.py saved in media/. alt says what the picture
shows, for a reader who cannot see it. The picture is never cropped or stretched, and never drawn so large that fewer
than 72 of its pixels fill an inch. No script reads the numbers in a picture. Nothing is drawn in the highlight role.
"""
from collections.abc import Mapping

from PIL import Image

from ucd.components.base import (GHOST_FILL, GHOST_TEXT, BodyError, Ledger, RenderCtx, component, ghost_frame)
from ucd.draw import measure
from ucd.draw.geometry import Box
from ucd.draw.primitives import fit_pic, tb
from ucd.spec.paths import picture_problem

MIN_PPI = 72  # a picture with fewer pixels to the inch looks blurred
CAPTION_PT = 10.5
CAPTION_GAP = 0.1
CAPTION_ROLE = "muted"
MIN_PICTURE_H = 0.5


def _size(ctx: RenderCtx, name: str) -> tuple[int, int]:
    """The picture's width and height in pixels, once every one of them could be read."""
    problem = picture_problem(ctx.spec.root, name)
    if problem is None:
        try:
            with Image.open(ctx.spec.root / name) as picture:
                picture.load()
                return picture.size
        except Exception as exc:  # noqa: BLE001 - Pillow fails in many ways on a damaged file
            problem = "cannot be read (%s)" % type(exc).__name__
    raise BodyError("the picture %s %s" % (name.replace(chr(0), "?"), problem))


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    width, height = _size(ctx, body["path"])
    caption = ctx.text(body.get("caption"))
    under = measure.height_in(caption, box.w, CAPTION_PT) + CAPTION_GAP if caption else 0.0
    room = max(box.h - under, MIN_PICTURE_H)
    shape, _, drawn = fit_pic(ctx.deck, ctx.slide, ctx.spec.root / body["path"], box.x + box.w / 2, box.y + room / 2,
                              min(box.w, width / MIN_PPI), min(room, height / MIN_PPI))
    shape._element.nvPicPr.cNvPr.set("descr", ctx.text(body["alt"]))
    if caption:
        ctx.warn_fit("picture:", caption, MIN_PICTURE_H + under, box.h)
        tb(ctx.deck, ctx.slide, box.x, box.y + room / 2 + drawn / 2 + CAPTION_GAP, box.w, under - CAPTION_GAP, caption,
           size=CAPTION_PT, color=CAPTION_ROLE, align="c", check=False)
    return Ledger()


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = [ctx.text(body.get("alt")), ctx.text(body.get("caption"))]
    return ghost_frame(ctx, box, "Picture", [line for line in lines if line])


COMPONENT = component("picture", render, ghost, highlight_budget=0, text_on_fill=((GHOST_TEXT, GHOST_FILL),))
