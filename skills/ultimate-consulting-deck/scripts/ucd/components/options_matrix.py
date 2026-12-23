"""Options matrix: each option scored Good, Fair or Poor on each criterion, with the preferred option framed.
Each cell prints its rating word and a colon before its text, so do not open the text with Yes, No or None, or with a
second colon.

options lists register option ids, each shown as its entry's name (an id the register lacks shows as written) under
the letter of its place in the register, A for the first, so an option keeps its letter on every slide; win names the
preferred one. cells[r][c] scores option c on criterion r, and overall
holds one verdict per option. The block spans the content width, so the body takes a full-width box, as layout full
gives. Rows are at most ROW_H tall and shrink to fit the box down to MIN_ROW_H; below that the matrix reports a fit
warning. The winner's letter chip and its Overall verdict are drawn in the highlight role, and the ledger records
both; the option names stay in the text role.
"""
from collections.abc import Mapping

from ucd.components.base import (GHOST_FILL, GHOST_TEXT, BodyError, Ledger, RenderCtx, component, ghost_frame)
from ucd.draw.blocks import options_matrix
from ucd.draw.geometry import CW, XL, Box

LETTERS = "ABCDEFGHIJ"
LABEL_W = 2.3
HEAD_H = 0.6
ROW_H = 0.7
MIN_ROW_H = 0.3
SIZE = 10
# the block's height besides its criteria rows: the head, the rule and overall row, and the legend
FIXED_H = HEAD_H + 0.15 + 0.1 + 0.42 + 0.14 + 0.24
WIDTH_SLACK = 0.01


def _names(ctx: RenderCtx) -> dict:
    options = (ctx.spec.deck.get("registers") or {}).get("options", ())
    return {entry.get("id"): entry.get("name", "") for entry in options if isinstance(entry, Mapping)}


def _heads(ctx: RenderCtx, body: Mapping) -> list[tuple[str, str]]:
    """(letter, shown name) for every option, in body order. When one of them has no place in the register under a
    letter, all take the letters of the body's order instead, so that no two share one."""
    names, options = _names(ctx), list(body.get("options", ()))
    lettered = dict(zip(names, LETTERS))
    letters = [lettered[option] for option in options] if set(options) <= set(lettered) else LETTERS
    return [(letter, ctx.text(names.get(option, option))) for letter, option in zip(letters, options)]


def _check_shape(body: Mapping, box: Box) -> None:
    options, criteria, cells = body["options"], body["criteria"], body["cells"]
    if abs(box.x - XL) > WIDTH_SLACK or abs(box.w - CW) > WIDTH_SLACK:
        raise BodyError("an options matrix spans the content width, so it needs layout full, not a box %.2f in wide"
                        % box.w)
    if len(options) > len(LETTERS):
        raise BodyError("an options matrix holds at most %d options, not %d" % (len(LETTERS), len(options)))
    if len(cells) != len(criteria) or any(len(row) != len(options) for row in cells):
        raise BodyError("cells needs one row per criterion (%d) and one cell per option (%d) in each row"
                        % (len(criteria), len(options)))
    if len(body["overall"]) != len(options):
        raise BodyError("overall needs one verdict per option (%d), not %d" % (len(options), len(body["overall"])))
    if body["win"] not in options:
        raise BodyError("win %r is not one of the options %s" % (body["win"], ", ".join(options)))


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    _check_shape(body, box)
    heads = _heads(ctx, body)
    criteria = [ctx.text(c) for c in body["criteria"]]
    cells = [[(cell["rating"], ctx.text(cell.get("text", ""))) for cell in row] for row in body["cells"]]
    overall = [ctx.text(verdict) for verdict in body["overall"]]
    win = list(body["options"]).index(body["win"])
    row_h = min(ROW_H, (box.h - FIXED_H) / len(criteria))
    if row_h < MIN_ROW_H:
        row_h = MIN_ROW_H
        ctx.warn_fit("options_matrix:", criteria[0], FIXED_H + len(criteria) * MIN_ROW_H, box.h)
    options_matrix(ctx.deck, ctx.slide, heads, criteria, cells, overall, win, y0=box.y, labw=LABEL_W, rowh=row_h,
                   headh=HEAD_H, size=SIZE)
    return Ledger().with_highlights(heads[win][0], overall[win])


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    heads = _heads(ctx, body)
    win = next((letter + " " + name for (letter, name), option in zip(heads, body.get("options", ()))
                if option == body.get("win")), ctx.text(body.get("win", "")))
    lines = ["Options: " + "; ".join(letter + " " + name for letter, name in heads),
             "Criteria: " + "; ".join(ctx.text(c) for c in body.get("criteria", ())),
             "Preferred: " + win]
    return ghost_frame(ctx, box, "Options matrix", lines)


COMPONENT = component("options_matrix", render, ghost, highlight_budget=2, text_on_fill=(
    ("inverse", "structure"), ("structure", "highlight"), ("structure", "ghost"),
    ("text", "wash_good"), ("text", "wash_caution"), ("text", "wash_bad"), (GHOST_TEXT, GHOST_FILL)))
