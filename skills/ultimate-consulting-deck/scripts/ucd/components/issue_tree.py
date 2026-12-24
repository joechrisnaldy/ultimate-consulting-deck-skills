"""Issue tree of a deep deck: the question, the branches it was taken apart into, and the claims of each branch, all
but the question from registers.branches.

show picks what stands beside each claim: how it is tested, before the work, or its verdict and what was found, after
it. A branch that was cut stands in grey with its reason. The body holds the question alone; the claims come from the
register through registers.drawn_rows, so every tree of a deck draws the same ones.

A branch's box is as tall as its rows, and lines join the question to each box and each box to its rows. Rows take the
height their text needs and grow evenly while the box has room. A tree that needs more height than the box gives closes
up to fit it, never past its bottom edge, and reports one fit warning: the counts when there are more rows than the box
holds however short their text, else the text that adds the most height.
"""
import math
from collections.abc import Mapping
from types import MappingProxyType
from typing import NamedTuple

from ucd.components.base import GHOST_FILL, GHOST_TEXT, BodyError, Ledger, RenderCtx, component, ghost_frame
from ucd.draw import measure
from ucd.draw.furniture import pill
from ucd.draw.geometry import Box
from ucd.draw.primitives import line, rect, shape_text, tb
from ucd.spec.registers import drawn_rows

MIN_W = 10.0
QUESTION_W, BRANCH_W, PILL_W = 1.95, 2.75, 1.05
GAP = 0.36  # between the columns, where the lines run
CELL_GAP = 0.16  # between a claim and what stands beside it
CLAIM_SHARE = {"tests": 0.5, "verdicts": 0.46}  # of the width the claims and the texts beside them share
HEAD_H = 0.34
GROUP_GAP = 0.14
GAPS_H = 4 * GROUP_GAP  # all the gaps together, so that more branches leave as much room for rows as five do
FOOT = 0.08  # left free under the last branch, so that its box does not touch the footnotes
SIZE, HEAD_SIZE, QUESTION_SIZE, PILL_SIZE = 10.5, 10.5, 13, 9.5
PAD, AIR = 0.12, 0.14  # beside the text of a box, and above and below a text together
PILL_H = 0.25
MIN_ROW_H = 0.32  # one line of text, or a pill, with air around it
GROWTH = 0.3  # the most a row grows past what its text needs
SLACK = 1e-6
HEADS = {"tests": ("How it is tested",), "verdicts": ("Verdict", "What was found")}
PILLS = MappingProxyType({"Open": "panel", "Holds": "wash_good", "Partly holds": "wash_caution", "Fails": "wash_bad"})


class _Column(NamedTuple):
    x: float
    w: float


class _Columns(NamedTuple):
    question: _Column
    branch: _Column
    rows: _Column  # a cut branch's reason runs across it
    claim: _Column
    pill: _Column  # of no width in a tree of tests
    beside: _Column


class _Group(NamedTuple):
    """A branch as drawn: its claim, whether it was cut, its rows as (claim, pill word, text beside), the height each
    row takes, the most height that one text adds to a row of one line, with that text, and whether the tree fits, so
    that each text is measured on its own only when it does."""
    claim: str
    cut: bool
    rows: tuple[tuple[str, str, str], ...]
    heights: tuple[float, ...]
    tallest: tuple[float, str]
    fits: bool = True


def _columns(box: Box, show: str) -> _Columns:
    branch_x = box.x + QUESTION_W + GAP
    x = branch_x + BRANCH_W + GAP
    width = box.x + box.w - x
    pill_w = PILL_W if show == "verdicts" else 0.0
    share = width - CELL_GAP - (pill_w + CELL_GAP if pill_w else 0.0)
    claim_w = share * CLAIM_SHARE[show]
    pill_x = x + claim_w + CELL_GAP
    beside_x = pill_x + (pill_w + CELL_GAP if pill_w else 0.0)
    return _Columns(_Column(box.x, QUESTION_W), _Column(branch_x, BRANCH_W), _Column(x, width), _Column(x, claim_w),
                    _Column(pill_x, pill_w), _Column(beside_x, share - claim_w))


def _height(text: str, width: float, bold: bool = False) -> float:
    return measure.height_in(text, width, SIZE, bold) + AIR if text else 0.0


def _group(ctx: RenderCtx, branch: Mapping, columns: _Columns) -> _Group:
    """The branch with the heights its rows need, stretched when its own box needs more."""
    claim, cut = ctx.text(branch["claim"]), "cut" in branch
    if cut:
        rows = (("", "", ctx.text(branch["cut"])),)
        texts = [[(_height(rows[0][2], columns.rows.w), rows[0][2])]]
    else:
        rows = tuple((ctx.text(leaf["claim"]), leaf.get("verdict", ""), ctx.text(leaf.get("finding", leaf.get("test"))))
                     for leaf in branch["leaves"]) or (("", "", ""),)
        texts = [[(_height(row[0], columns.claim.w, bold=True), row[0]), (_height(row[2], columns.beside.w), row[2])]
                 for row in rows]
    needed = [max(MIN_ROW_H, *(height for height, _ in row)) for row in texts]
    short = max(0.0, _height(claim, columns.branch.w - 2 * PAD, bold=True) - math.fsum(needed))
    added = [(height - MIN_ROW_H, text) for row in texts for height, text in row] + [(short, claim)]
    return _Group(claim, cut, rows, tuple(h + short / len(needed) for h in needed), max(added, key=lambda one: one[0]))


def _gap(groups: list[_Group]) -> float:
    """The space between two branches."""
    return min(GROUP_GAP, GAPS_H / max(1, len(groups) - 1))


def _fitted(ctx: RenderCtx, groups: list[_Group], box: Box) -> list[_Group]:
    """The groups with the row heights they are drawn at: grown evenly into the room there is, or closed up, with a fit
    warning, when they need more."""
    count = sum(len(group.rows) for group in groups)
    room = box.h - HEAD_H - FOOT - _gap(groups) * (len(groups) - 1)
    total = math.fsum(h for group in groups for h in group.heights)
    if total > room + SLACK:
        holds = int((room + SLACK) // MIN_ROW_H)
        ctx.warn_fit("issue_tree:", "%d rows; the box holds %d" % (count, holds) if count > holds
                     else max(group.tallest for group in groups)[1], total + box.h - room, box.h)
        return [group._replace(heights=tuple(h * max(room, 0.1) / total for h in group.heights), fits=False)
                for group in groups]
    extra = min(GROWTH, (room - total) / count)
    return [group._replace(heights=tuple(h + extra for h in group.heights)) for group in groups]


def _cell(ctx: RenderCtx, column: _Column, y: float, h: float, text: str, check: bool, bold: bool = False) -> None:
    if text:
        tb(ctx.deck, ctx.slide, column.x, y, column.w, h, text, size=SIZE, bold=bold, anchor="m", check=check)


def _rows(ctx: RenderCtx, group: _Group, columns: _Columns, top: float) -> None:
    """A group's rows from top down, each joined to the branch's box, with a thin line between two of them."""
    y, edge = top, columns.branch.x + columns.branch.w
    for k, ((claim, word, beside), h) in enumerate(zip(group.rows, group.heights)):
        if k:
            line(ctx.deck, ctx.slide, columns.rows.x, y, columns.rows.x + columns.rows.w, y, color="rule")
        line(ctx.deck, ctx.slide, edge, y + h / 2, columns.rows.x - 0.08, y + h / 2, color="muted", w=1.0)
        _cell(ctx, columns.claim, y, h, claim, group.fits, bold=True)
        _cell(ctx, columns.rows if group.cut else columns.beside, y, h, beside, group.fits)
        if word:
            pill_h = min(PILL_H, h)
            pill(ctx.deck, ctx.slide, columns.pill.x, y + (h - pill_h) / 2, PILL_W, pill_h, word, PILLS[word],
                 size=PILL_SIZE, outline="rule" if PILLS[word] == "panel" else None)
        y += h


def _heads(ctx: RenderCtx, columns: _Columns, show: str, y: float) -> None:
    places = [columns.question, columns.branch, columns.claim, columns.pill, columns.beside]
    if show == "tests":
        places.remove(columns.pill)
    for column, text in zip(places, ("Question", "What must be true", "Claim", *HEADS[show])):
        tb(ctx.deck, ctx.slide, column.x, y, column.w, HEAD_H - 0.1, text, size=HEAD_SIZE, bold=True, color="secondary")


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    branches = drawn_rows(ctx.spec.deck.get("registers"), body)
    if not branches:
        raise BodyError("an issue tree draws registers.branches, which holds no branch")
    if box.w < MIN_W:
        raise BodyError("an issue tree needs the width of the slide; set the slide's layout to full, or leave it out")
    deck, slide, show, question = ctx.deck, ctx.slide, body["show"], ctx.text(body["question"])
    columns = _columns(box, show)
    groups = _fitted(ctx, [_group(ctx, branch, columns) for branch in branches], box)
    _heads(ctx, columns, show, box.y)
    y, middles = box.y + HEAD_H, []
    for group in groups:
        h = math.fsum(group.heights)
        shape = rect(deck, slide, columns.branch.x, y, BRANCH_W, h, fill="panel" if group.cut else "secondary",
                     line="rule" if group.cut else None)
        shape_text(deck, shape, group.claim, size=SIZE, bold=True, align="l", ml=PAD, mt=0, check=group.fits)
        _rows(ctx, group, columns, y)
        middles.append(y + h / 2)
        y += h + _gap(groups)
    _question(ctx, question, columns, middles, box)
    return Ledger()


def _question(ctx: RenderCtx, text: str, columns: _Columns, middles: list[float], box: Box) -> None:
    """The question's box, level with the middle of the branches, and the lines from it to each branch."""
    deck, slide, column = ctx.deck, ctx.slide, columns.question
    needed = measure.height_in(text, column.w - 2 * PAD, QUESTION_SIZE, bold=True) + 2 * AIR
    h, middle = min(max(needed, 1.0), box.h - HEAD_H), (middles[0] + middles[-1]) / 2
    top = min(max(middle - h / 2, box.y + HEAD_H), box.y + box.h - h)
    shape = rect(deck, slide, column.x, top, column.w, h, fill="structure")
    shape_text(deck, shape, text, size=QUESTION_SIZE, bold=True, align="l", ml=PAD, mt=0)
    spine = column.x + column.w + GAP / 2
    line(deck, slide, column.x + column.w, middle, spine, middle, color="muted", w=1.0)
    line(deck, slide, spine, middles[0], spine, middles[-1], color="muted", w=1.0)
    for y in middles:
        line(deck, slide, spine, y, columns.branch.x, y, color="muted", w=1.0)


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = [ctx.text(body.get("question"))]
    for branch in drawn_rows(ctx.spec.deck.get("registers"), body):
        held = [branch["cut"]] if "cut" in branch else [leaf["claim"] for leaf in branch["leaves"]]
        lines.append(ctx.text("%s: %s" % (branch["claim"], "; ".join(held))))
    return ghost_frame(ctx, box, "Issue tree", lines)


COMPONENT = component("issue_tree", render, ghost, highlight_budget=0, text_on_fill=(
    ("inverse", "structure"), ("inverse", "secondary"), ("text", "panel"), ("structure", "wash_good"),
    ("structure", "wash_caution"), ("structure", "wash_bad"), (GHOST_TEXT, GHOST_FILL)))
