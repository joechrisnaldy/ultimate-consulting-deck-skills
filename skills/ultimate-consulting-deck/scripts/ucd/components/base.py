"""The component contract: what a body kind gives the compiler, what it is handed while drawing, and what it returns.

A component draws one body into one box on a slide. render draws a filled body and ghost a sketch of a body whose
slide is still a ghost. Both return a Ledger: the structural numerals the drawing added, such as a table's row chips,
and the texts it gave the highlight role. A ghost uses no highlight. Spec text reaches a slide through RenderCtx.text,
which writes each {token} as its data point's value and each en or em dash as a hyphen.

The ledger accounts for every mark drawn in the highlight role, a highlight fill by the text on it and a run in the
highlight colour by its text. A numeral chip in the highlight fill, such as a table's number chip or an agenda chip,
is accounted for by its numeral in structural; any other highlight text is listed in highlights. highlight_budget is
the most highlight texts one body of the kind lists: its structural uses of the highlight colour other than numeral
chips.
"""
import json
import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from pptx.enum.dml import MSO_LINE_DASH_STYLE as DASH

from ucd.draw import measure
from ucd.draw.deck import Deck
from ucd.draw.geometry import Box
from ucd.draw.primitives import rect, slide_no, tb
from ucd.draw.report import BuildWarning
from ucd.spec.freeze import freeze
from ucd.spec.load import Spec
from ucd.spec.numbers import TOKEN_RE, format_value, refs_in
from ucd.spec.validate import SCHEMA_DIR

# the skill never writes an en or em dash; one the user typed is reported by U-P1 and drawn as a hyphen
PLAIN_DASHES = {0x2013: "-", 0x2014: "-"}
GHOST_FILL = "panel"
GHOST_LINE = "ghost"
GHOST_TEXT = "structure"
GHOST_PAD = 0.2
PLACEHOLDER_PT = 10  # the size of a placeholder's name where a figure would stand, on as many lines as it needs
GHOST_CAPTION_PT = 12
GHOST_LINE_PT = 11
GHOST_CAPTION_H = 0.3
GHOST_GAP = 0.1  # between the caption and the lines
GHOST_SLACK = 0.1  # the space after each line, which the fit check counts
GHOST_SPACE_AFTER = 3
SNIPPET_CHARS = 50


def is_placeholder(point: Any) -> bool:
    return isinstance(point, Mapping) and point.get("placeholder") is True


class BodyError(ValueError):
    """A body whose parts do not agree, such as a row with more cells than the table has columns."""


def plain(text: str) -> str:
    """text with each en or em dash written as a hyphen."""
    return text.translate(PLAIN_DASHES)


def shown(text: Any, points: Mapping[str, Mapping]) -> str:
    """Spec text as a slide shows it: each {token} of a data point as its formatted value, a token that names no data
    point as written, and every en or em dash as a hyphen. A value that is not a string shows as nothing."""
    if not isinstance(text, str):
        return ""

    def swap(match: "re.Match[str]") -> str:
        point = points.get(match.group(1))
        return match.group(0) if point is None else format_value(point["value"], point["unit"], point.get("decimals"))
    return plain(TOKEN_RE.sub(swap, text))


@dataclass(frozen=True)
class Ledger:
    """What one slide drew that the audits must know: structural numerals, which are not data (page numbers, chip
    numbers), and the texts given the highlight role other than numeral chips, in drawing order."""
    structural: frozenset[str] = frozenset()
    highlights: tuple[str, ...] = ()

    def with_structural(self, *numerals: str) -> "Ledger":
        return replace(self, structural=self.structural | frozenset(numerals))

    def with_highlights(self, *texts: str) -> "Ledger":
        return replace(self, highlights=self.highlights + tuple(texts))

    def merged(self, other: "Ledger") -> "Ledger":
        return Ledger(self.structural | other.structural, self.highlights + other.highlights)


@dataclass(frozen=True)
class RenderCtx:
    """The deck and slide being drawn, the spec, the slide's own spec entry and its page number."""
    deck: Deck
    slide: Any
    spec: Spec
    slide_spec: Mapping
    page_no: int

    def fmt(self, ref: str) -> str:
        """The data point's value as the slide shows it; an id that names no data point shows as {id}."""
        point = self.spec.points.get(ref)
        if point is None:
            return "{%s}" % ref
        return format_value(point["value"], point["unit"], point.get("decimals"))

    def text(self, value: Any) -> str:
        """Spec text with its tokens rendered and its dashes plain (see shown)."""
        return shown(value, self.spec.points)

    def point_text(self, point: Any) -> str:
        """A point as shown: a data_ref as its value, a placeholder as its label in brackets."""
        if not isinstance(point, Mapping):
            return ""
        if is_placeholder(point):
            return "[%s]" % self.text(point.get("label", ""))
        return self.fmt(point.get("data_ref", ""))

    def warn_fit(self, label: str, snippet: str, needed: float, available: float) -> None:
        """Report a fit warning on this slide when a block needs more height than its box gives."""
        if needed > available > 0:
            cut = max(1, math.ceil((needed - available) / needed * 100))
            self.deck.report.add(BuildWarning("fit", slide_no(self.deck, self.slide), label,
                                              snippet[:SNIPPET_CHARS], cut))

    def name_height(self, label: str, name: str, width: float) -> float:
        """The height a placeholder's name takes where a figure would stand, wrapped in a box width wide in bold at
        PLACEHOLDER_PT. A word wider than the box reports a fit warning."""
        widest = max((measure.width_pt(word, PLACEHOLDER_PT, bold=True) for word in measure.words(name)), default=0.0)
        self.warn_fit(label, name, widest / 72, width)
        return measure.height_in(name, width, PLACEHOLDER_PT, bold=True)


@dataclass(frozen=True)
class Component:
    kind: str
    schema: Mapping
    refs: Callable[[Mapping], tuple[str, ...]]
    render: Callable[[RenderCtx, Mapping, Box], Ledger]
    ghost: Callable[[RenderCtx, Mapping, Box], Ledger]
    highlight_budget: int
    text_on_fill: tuple[tuple[str, str], ...]


def fragment(kind: str) -> Mapping:
    """The kind's body schema, read from schema/body/<kind>.json, as read-only data."""
    return freeze(json.loads((SCHEMA_DIR / "body" / (kind + ".json")).read_text(encoding="utf-8")))


def component(kind: str, render: Callable, ghost: Callable, highlight_budget: int,
              text_on_fill: tuple[tuple[str, str], ...], refs: Callable = refs_in) -> Component:
    """A Component whose schema is its kind's fragment file and whose refs default to numbers.refs_in."""
    return Component(kind=kind, schema=fragment(kind), refs=refs, render=render, ghost=ghost,
                     highlight_budget=highlight_budget, text_on_fill=tuple(text_on_fill))


def ghost_frame(ctx: RenderCtx, box: Box, caption: str, lines: list[str]) -> Ledger:
    """A dashed panel over box naming the planned exhibit and listing what it will hold, in quiet roles only."""
    deck, s = ctx.deck, ctx.slide
    rect(deck, s, box.x, box.y, box.w, box.h, fill=GHOST_FILL, line=GHOST_LINE, lw=1.0, dash=DASH.DASH)
    inner = box.inset(min(GHOST_PAD, box.w / 2, box.h / 2))
    tb(deck, s, inner.x, inner.y, inner.w, GHOST_CAPTION_H, caption, size=GHOST_CAPTION_PT, bold=True,
       color=GHOST_TEXT)
    if lines:
        top = GHOST_CAPTION_H + GHOST_GAP
        tb(deck, s, inner.x, inner.y + top, inner.w, max(inner.h - top, 0.0), lines, size=GHOST_LINE_PT,
           color=GHOST_TEXT, space_after=GHOST_SPACE_AFTER)
    return Ledger()
