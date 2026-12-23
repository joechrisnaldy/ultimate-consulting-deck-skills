"""Slide chrome: the title, tracker, source line, footnotes and page number, and the tags a slide earns.

The footnote line holds the slide's own footnotes, then "Team calculation: ..." naming each shown point whose source
is derived, then "Estimate: ..." giving the label and the basis of each estimate shown, which the calculations leave
out, and of each estimate a shown point rests on, then "Lower confidence: ..." naming each shown point that grades C
and why. One line sits where furniture.chrome writes it; a longer one keeps that line's bottom edge and grows upward,
so it never reaches the rule, the source line or the page number. It has room for two lines below the body box. When
it needs more, a sentence that points to the source workbook takes the place of the calculations that have a calc, or
another that of the estimates the slide shows only in a note or only rests on, or both do, and a point that only the
text left out holds earns no note. The rest stays whole, and a line that still needs more is a fit warning. Tags sit in
a row at the top left, above the title: DRAFT: CHECK FAILED on every slide of a draft, ILLUSTRATIVE: DATA NEEDED on a
slide whose body holds a placeholder point, and Outside the case, in a deck that works from a case (grade.has_case), on
a slide that shows a point resting on a web source (grade.on_web), or whose notes leave out a text that holds one, as
the source workbook prints that text. The page number is a structural numeral, so the slide's ledger registers it.
"""
import math
import re
from collections.abc import Iterable, Mapping
from typing import Any

from ucd.components.base import SNIPPET_CHARS, Ledger, shown
from ucd.draw import measure
from ucd.draw.deck import Deck
from ucd.draw.furniture import content_slide, pill
from ucd.draw.geometry import BODY, XL
from ucd.draw.primitives import FIT_SLACK_IN, report_glyphs, slide_no, tb
from ucd.draw.report import BuildWarning
from ucd.spec.grade import grade, has_case, on_web
from ucd.spec.load import Spec
from ucd.spec.notes import estimates_behind, follow_notes, is_calculated, is_estimate

DRAFT_TAG = ("DRAFT: CHECK FAILED", "bad")
DATA_TAG = ("ILLUSTRATIVE: DATA NEEDED", "caution")
OUTSIDE_TAG = ("Outside the case", "ghost")
TAG_Y = 0.08
TAG_H = 0.24
TAG_PT = 8
TAG_PAD = 0.3  # width a tag keeps beside its text
TAG_GAP = 0.1
# where furniture.chrome writes the footnote line, one line high; a longer line keeps its bottom edge, above the rule
# at 7.06, and has room up to the body box's bottom edge
FOOTNOTE_X, FOOTNOTE_Y, FOOTNOTE_W, FOOTNOTE_H = XL, 6.83, 11.0, 0.18
FOOTNOTE_PT = 8
FOOTNOTE_ROLE = "muted"
FOOTNOTE_LABEL = "footnote:"  # names the footnote line in a fit warning
FOOTNOTE_BOTTOM = FOOTNOTE_Y + FOOTNOTE_H
FOOTNOTE_ROOM = FOOTNOTE_BOTTOM - (BODY.y + BODY.h)  # two lines at 8 pt
FOOTNOTE_MOST = FOOTNOTE_ROOM + FIT_SLACK_IN  # a line that needs more than this overruns
TEAM_CALCULATION = "Team calculation: %s."
WORKINGS = "the source workbook shows each figure and its formula"  # in place of a list there is no room for
REST = "for the rest, "  # opens WORKINGS when the note still names calculations that have no calc
ESTIMATE = "Estimate: %s."
BEHIND = "the source workbook lists every estimate these figures rest on, with its basis"  # as WORKINGS, for estimates
LOWER_CONFIDENCE = "Lower confidence: %s."
ABBREVIATION = re.compile(r"\.[^\W\d]\.$")  # a text that ends in one, such as U.S., keeps its full stop


def _phrase(spec: Spec, ref: str, key: str) -> str:
    """The point's text at key as a note prints it: tokens rendered, and no full stop but an abbreviation's."""
    text = shown(spec.points[ref].get(key), spec.points).strip()
    return text if ABBREVIATION.search(text) else text.rstrip(".")


def _label(spec: Spec, ref: str) -> str:
    """The name a note gives the point: its label, or its id when the label is blank."""
    return _phrase(spec, ref, "label") or ref


def estimate_texts(spec: Spec, ref: str) -> tuple[str, str]:
    """An estimate's label and basis, as the estimate note prints them."""
    return _label(spec, ref), _phrase(spec, ref, "basis")


def _guess(spec: Spec, ref: str) -> str:
    """What the estimate note says of an estimate: its label, then its basis."""
    return ", ".join(filter(None, estimate_texts(spec, ref)))


def _has_calc(spec: Spec, ref: str) -> bool:
    """Whether the point has a calc, which the source workbook shows as a formula."""
    calc = spec.points[ref].get("calc")
    return isinstance(calc, str) and bool(calc.strip())


def _note(template: str, parts: list[str]) -> list[str]:
    """The note that lists the parts, or none. It ends in one full stop, whether or not its last part brings one."""
    return [template % "; ".join(parts).removesuffix(".")] if parts else []


def _needed(notes: list[str]) -> float:
    """The height of the footnote line that holds the notes."""
    return measure.height_in(" ".join(notes), FOOTNOTE_W, FOOTNOTE_PT)


def _earned(spec: Spec, refs: tuple[str, ...], not_refound: frozenset[str], left_out: frozenset[str]) -> list[str]:
    """The notes that refs, and the points those notes show, earn. WORKINGS stands in for the calculations left_out,
    BEHIND for the estimates."""
    known = [ref for ref in follow_notes(spec, refs, not_refound, left_out) if ref in spec.points]
    calculated = [ref for ref in known if is_calculated(spec, ref)]
    estimates = list(dict.fromkeys(estimate for ref in known for estimate in estimates_behind(spec, ref)))
    derived = [_label(spec, ref) for ref in calculated if ref not in left_out]
    if len(derived) < len(calculated):
        derived.append((REST if derived else "") + WORKINGS)
    guessed = [_guess(spec, ref) for ref in estimates if ref not in left_out]
    if len(guessed) < len(estimates):
        guessed.append(BEHIND)
    graded = [(ref, grade(spec, ref, not_refound)) for ref in known]
    low = ["%s (%s)" % (_label(spec, ref), reason) for ref, (letter, reason) in graded if letter == "C"]
    return _note(TEAM_CALCULATION, derived) + _note(ESTIMATE, guessed) + _note(LOWER_CONFIDENCE, low)


def notes_for(spec: Spec, own: Any, refs: Iterable[str], not_refound: frozenset[str]) -> list[str]:
    """The footnotes a slide shows: its own, then the team calculation, estimate and lower-confidence notes earned by
    refs, the points it shows outside its notes. Notes that overrun the footnote line leave out the calculations that
    have a calc, whose formula the workbook shows, or else the estimates not in refs, or else both: the first of these
    that fits, or the shortest when none does."""
    notes = [shown(note, spec.points) for note in (own if isinstance(own, (list, tuple)) else ()) if
             isinstance(note, str) and note.strip()]
    refs = tuple(refs)
    worked = frozenset(ref for ref in spec.points if is_calculated(spec, ref) and _has_calc(spec, ref))
    behind = frozenset(ref for ref in spec.points if is_estimate(spec, ref) and ref not in refs)
    tried = [notes + _earned(spec, refs, not_refound, left_out)
             for left_out in (frozenset(), worked, behind, worked | behind)]
    return next((line for line in tried if _needed(line) <= FOOTNOTE_MOST),
                min(tried, key=lambda line: len(" ".join(line))))


def footnote_line(deck: Deck, s: Any, notes: list[str], color: str = FOOTNOTE_ROLE) -> None:
    """Write the notes as the slide's footnote line in the color role. A line that needs more than FOOTNOTE_ROOM would
    run into the body box, so it reports a fit warning, which keeps the file a draft unless the slide has allow_fit."""
    if not notes:
        return
    text = " ".join(notes)
    number = slide_no(deck, s)
    needed = _needed(notes)
    h = max(needed, FOOTNOTE_H)
    # one line sits at the top of furniture.chrome's box, as it does there; a longer one is anchored at its bottom edge
    tb(deck, s, FOOTNOTE_X, FOOTNOTE_BOTTOM - h, FOOTNOTE_W, h, text, size=FOOTNOTE_PT, color=color,
       anchor="b" if needed > FOOTNOTE_H else "t", check=False)
    report_glyphs(deck, text, number=number)
    if needed > FOOTNOTE_MOST:
        cut = max(1, math.ceil((needed - FOOTNOTE_ROOM) / needed * 100))
        deck.report.add(BuildWarning("fit", number, FOOTNOTE_LABEL, text[:SNIPPET_CHARS], cut))


def content_page(deck: Deck, spec: Spec, slide_spec: Mapping, tracker: str | None, page_no: int) -> tuple[Any, Ledger]:
    """Open a content or backup slide with its title and chrome, all but the footnote line, which the compiler writes
    once it knows every point the slide shows; returns the slide and a ledger holding the page number."""
    s = content_slide(deck, shown(slide_spec.get("title", ""), spec.points), tracker=tracker,
                      source=shown(slide_spec.get("source", ""), spec.points) or None, page_no=page_no)
    return s, Ledger().with_structural(str(page_no))


def _holds_placeholder(node: Any) -> bool:
    if isinstance(node, Mapping):
        return node.get("placeholder") is True or any(_holds_placeholder(value) for value in node.values())
    if isinstance(node, (list, tuple)):
        return any(_holds_placeholder(item) for item in node)
    return False


def tags_for(spec: Spec, refs: Iterable[str], body: Any, draft: bool) -> list[tuple[str, str]]:
    """The (text, fill role) tags a slide earns, in the order they are drawn."""
    tags = [DRAFT_TAG] if draft else []
    if _holds_placeholder(body):
        tags.append(DATA_TAG)
    if has_case(spec) and any(on_web(spec, ref) for ref in refs):
        tags.append(OUTSIDE_TAG)
    return tags


def draw_tags(deck: Deck, s: Any, tags: list[tuple[str, str]]) -> None:
    """Draw the tags left to right from the content margin, each a pill in its fill role."""
    x = XL
    for text, fill in tags:
        w = measure.width_pt(text, TAG_PT, bold=True) / 72 + TAG_PAD
        pill(deck, s, x, TAG_Y, w, TAG_H, text, fill, size=TAG_PT)
        x += w + TAG_GAP
