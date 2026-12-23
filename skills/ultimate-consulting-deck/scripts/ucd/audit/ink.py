"""Ink audit on the saved deck: every numeral the deck shows is one of the five kinds a slide may show (N-01).

A numeral is the value of a data point the slide shows, as format_value writes it, a label literal (label_literals),
part of a whole name (name_literals) or of a literal its slide declares, a structural numeral the slide's Ledger
records, such as a page number or a chip, or, in the footnote line only, part of the reason a point grades C. The points
a slide shows are those the compiler counts for its notes and tags. Names and declared literals are matched against the
joined text of each paragraph, table cell or chart label, and a numeral inside such a match is accepted, as D5 accepts
it in the spec; a match leaves REMOVED behind, so no label forms across it. A point's label, an estimate's basis and a
source's name are the spec's own text, held to the same rule wherever the page furniture draws them. The reason a point
grades C is the one text the compiler composes with numerals of its own, as in "Lower confidence: ... (T3 source)", so
in the footnote line each such reason counts as a name too.

A literal that a filled slide declares but neither shows nor holds in its own notes is a warning: it allows a number
nobody typed there. A ghost slide draws only part of its text, so it gets none.

The texts read are every paragraph of every shape, groups opened, every table cell, every chart category label and
data-label text, and the notes; never a chart's series values, which come from traced points by construction, and a
waterfall's hidden base series holds running offsets. Each text is read through normalise, so a quantity typed in
full-width or Arabic-Indic digits is read as one.

An en or em dash in any of those texts fails as U-P1, and on a filled deck an [Insert placeholder fails as U-P2, as
those rules fail them in the spec.
"""
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pptx import Presentation

from ucd.audit.layout import Page, footnote_line, pages, placed
from ucd.checks.core import Finding
from ucd.checks.rules_numbers import REMOVED, WHOLE_PHRASE
from ucd.checks.rules_storyline import DASH_NAMES, PLACEHOLDER, filled_deck
from ucd.compile.compiler import BuildResult, Planned, shown_points
from ucd.components.base import shown
from ucd.spec.grade import grade
from ucd.spec.load import Spec
from ucd.spec.numbers import format_value, label_literals, name_literals, normalise, numerals

N01_FIX = ("Write the number as a {token} of a data point in data.json, or reword the text without it. A count or "
           "label that is not data can be declared in the slide's literals with a why, and a name that holds a number, "
           "such as Switch 2, listed in meta.names.")
UNSHOWN_FIX = "Take it out of the slide's literals, or show the text it was declared for."
U_P1_FIX = "Replace each dash with a comma, a colon, a semicolon or parentheses."
U_P2_FIX = "Replace the [Insert ...] text with the real content."


@dataclass(frozen=True)
class Known:
    """What the deck may show, read once from the spec: whole names, the reasons the footnote line gives for points
    that grade C, whether the deck is filled, and the points whose excerpt was not re-found."""
    names: frozenset[str]
    reasons: frozenset[str]
    filled: bool
    not_refound: frozenset[str]


def _chart_texts(chart: Any) -> Iterator[str]:
    """Each category label of each plot, its parent levels' too, then each paragraph of each data label's own text."""
    for plot in chart.plots:
        categories = plot.categories
        yield from (category.label for category in categories)
        for level in categories.levels[1:]:  # the first level holds the leaf categories again
            yield from (category.label for category in level)
    for paragraph in chart._chartSpace.xpath(".//c:ser/c:dLbls/c:dLbl/c:tx/c:rich/a:p"):
        yield "".join(paragraph.xpath(".//a:t/text()"))


def _texts(slide: Any) -> Iterator[tuple[str, bool]]:
    """(text, whether it is the footnote line) for every text the slide shows, one paragraph, table cell or chart
    label at a time, then its notes."""
    for item in placed(slide.shapes):
        shape = item.shape
        if shape.has_text_frame:
            yield from ((paragraph.text, footnote_line(item)) for paragraph in shape.text_frame.paragraphs)
        if getattr(shape, "has_table", False):
            yield from ((cell.text, False) for row in shape.table.rows for cell in row.cells if not cell.is_spanned)
        if getattr(shape, "has_chart", False):
            yield from ((text, False) for text in _chart_texts(shape.chart))
    if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
        yield from ((paragraph.text, False) for paragraph in slide.notes_slide.notes_text_frame.paragraphs)


def _shows(spec: Spec, entry: Planned | None, not_refound: frozenset[str]) -> tuple[str, ...]:
    """The data points a slide shows, as the compiler counts them for the slide's notes and tags: those a point's label
    holds only when the point earns a note that names it, as a point in not_refound does."""
    return () if entry is None else shown_points(spec, entry, not_refound)


def _values(spec: Spec, refs: Iterable[str]) -> frozenset[str]:
    """The numerals of the formatted values of the data points refs names."""
    points = [spec.points[ref] for ref in refs if ref in spec.points]
    shown_values = (format_value(point["value"], point["unit"], point.get("decimals")) for point in points
                    if isinstance(point.get("value"), (int, float)) and not isinstance(point.get("value"), bool))
    return frozenset(numeral.text for text in shown_values for numeral in numerals(text))


def _phrases(texts: Iterable[Any], spec: Spec) -> frozenset[str]:
    """The texts as a slide shows them, normalised: tokens rendered and dashes written as hyphens."""
    return frozenset(normalise(shown(text, spec.points)) for text in texts if isinstance(text, str) and text.strip())


def _reasons(spec: Spec, not_refound: frozenset[str]) -> frozenset[str]:
    """Why each point that grades C does so, as the footnote line writes it in "Lower confidence: label (reason)"."""
    graded = (grade(spec, ref, not_refound) for ref in spec.points)
    return _phrases((reason for letter, reason in graded if letter == "C"), spec)


def _declared(page: Page, spec: Spec) -> frozenset[str]:
    slide = page.entry.slide if page.entry is not None else None
    literals = slide.get("literals", ()) if slide is not None else ()
    return _phrases((literal.get("text") for literal in literals), spec)


def typed(text: str, phrases: frozenset[str], allowed: frozenset[str]) -> list[str]:
    """The numerals of text that are not inside an occurrence of a phrase, not label literals and not allowed."""
    clean = normalise(text)
    for phrase in sorted(sorted(phrases), key=len, reverse=True):  # one order in every run
        clean = re.sub(WHOLE_PHRASE % re.escape(phrase), REMOVED, clean)
    labels = Counter(label_literals(clean))
    found = []
    for numeral in numerals(clean):
        if labels[numeral.text]:
            labels[numeral.text] -= 1
        elif numeral.text not in allowed:
            found.append(numeral.text)
    return found


def _finding(rule: str, page: Page, message: str, fix: str, level: str = "fail") -> Finding:
    return Finding(rule=rule, level=level, slide=page.name, pointer=page.pointer, message=message, fix=fix)


def _unshown(page: Page, spec: Spec, texts: Iterable[str]) -> Iterator[Finding]:
    """A warning for each literal a slide that is no ghost declares and that is in none of the texts it shows nor in its
    spec's notes."""
    slide = page.entry.slide if page.entry is not None else None
    if slide is None or slide.get("status") == "ghost":
        return
    held = [normalise(text) for text in (*texts, shown(slide.get("notes", ""), spec.points))]
    for phrase in sorted(_declared(page, spec)):
        if not any(re.search(WHOLE_PHRASE % re.escape(phrase), text) for text in held):
            yield _finding("N-01", page, "the slide declares the literal \"%s\" but does not show it" % phrase,
                           UNSHOWN_FIX, "warn")


def _page(page: Page, spec: Spec, known: Known) -> Iterator[Finding]:
    phrases = known.names | _declared(page, spec)
    allowed = (_values(spec, _shows(spec, page.entry, known.not_refound))
               | frozenset(numeral.strip() for numeral in page.ledger.structural))
    texts = tuple(_texts(page.slide))
    yield from _unshown(page, spec, (text for text, _ in texts))
    for text, footnote in texts:
        dashes = [name for dash, name in DASH_NAMES if dash in text]
        if dashes:
            yield _finding("U-P1", page, "the slide shows %s in \"%s\"" % (" and ".join(dashes), text), U_P1_FIX)
        if known.filled and PLACEHOLDER in text:
            yield _finding("U-P2", page, "the filled deck still shows the placeholder \"%s\"" % text, U_P2_FIX)
        found = typed(text, phrases | known.reasons if footnote else phrases, allowed)
        if found:
            yield _finding("N-01", page, "the slide shows %s in \"%s\", which is neither a data point's value, a label "
                           "literal such as 2030 or Q3, part of a name or a declared literal, nor a numeral the "
                           "slide draws itself" % (", ".join("'%s'" % numeral for numeral in found), text), N01_FIX)


def audit(pptx: Path, spec: Spec, result: BuildResult) -> tuple[Finding, ...]:
    known = Known(names=_phrases(name_literals(spec), spec), reasons=_reasons(spec, result.not_refound),
                  filled=filled_deck(spec), not_refound=result.not_refound)
    return tuple(finding for page in pages(Presentation(str(pptx)), spec, result)
                 for finding in _page(page, spec, known))
