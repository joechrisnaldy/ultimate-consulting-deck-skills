"""Highlight audit on the saved deck: a slide draws in the highlight role only the texts its Ledger records, and no
more of them than its budget (H-01).

A text in the highlight role is what one text frame draws in the highlight colour, a chart point filled with it, by its
data label, or a shape filled with it, by its own text, or when it holds none, by the texts of the text shapes drawn on
it; a filled shape with no text on it, such as a marker on a highlighted line, adds none, as test_components counts.
A text the slide's Ledger records as structural, such as a number chip, is not a highlight. Each other text must be one
the Ledger records as a highlight, each recorded text standing for one drawn text, so a highlight no component declared
fails even when the budget has room. The budget of a content slide is the sum of its components' highlight budgets; a
navigation slide draws only what its Ledger records. The Ledger holds a text as the spec writes it, and the slide holds
it as drawn, each line a paragraph and control characters dropped, so both are compared in one form (_drawn).
"""
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pptx import Presentation

from ucd.audit.layout import Page, Placed, fill_hex, inside, pages, placed, run_hex, text_of
from ucd.audit.palette import theme_for
from ucd.checks.core import Finding
from ucd.compile.compiler import BuildResult
from ucd.components import by_kind
from ucd.draw import measure
from ucd.spec.load import Spec

FIX = ("Keep one message in the highlight role: draw the others in the text or structure role, or move them to their "
       "own slide.")


def _drawn(text: str) -> str:
    """text as the drawing functions clean it, its lines and spaces run together as one line."""
    return " ".join(measure.paragraph_text(text).split())


def _coloured(shape: Any, colour: str) -> str:
    """What the shape's text frame draws in colour, a line per paragraph."""
    paragraphs = shape.text_frame.paragraphs if shape.has_text_frame else ()
    return "\n".join("".join(run.text for run in paragraph.runs if run_hex(run) == colour) for paragraph in paragraphs)


def _points(slide: Any, colour: str) -> list[str]:
    """The data-label text of each chart point filled with colour."""
    found = []
    for item in placed(slide.shapes):
        if not getattr(item.shape, "has_chart", False):
            continue
        for series in item.shape.chart._chartSpace.xpath(".//c:ser"):
            for idx in series.xpath("./c:dPt[c:spPr/a:solidFill/a:srgbClr/@val='%s']/c:idx/@val" % colour):
                label = series.xpath("./c:dLbls/c:dLbl[c:idx/@val='%s']/c:tx//a:t/text()" % idx)
                found.append("".join(label))
    return found


def marks(slide: Any, colour: str) -> list[str]:
    """Every text the slide draws in the highlight colour, as _drawn writes it."""
    items = placed(slide.shapes)
    found = []
    for k, item in enumerate(items):
        own = text_of(item.shape)
        if fill_hex(item.shape) == colour:
            on = [text_of(other.shape) for other in items[k + 1:] if _on(other, item)]
            found += [own] if own.strip() else on
        coloured = _coloured(item.shape, colour)
        found += [coloured] if coloured.strip() else []
    return [_drawn(text) for text in found + _points(slide, colour)]


def _on(other: Placed, item: Placed) -> bool:
    return other.shape.has_text_frame and bool(text_of(other.shape).strip()) and inside(other.box, item.box)


def _budget(page: Page) -> int:
    slide = page.entry.slide if page.entry is not None else None
    if slide is None:
        return len(page.ledger.highlights)
    body = slide.get("body")
    if not isinstance(body, Mapping):
        return 0
    parts = body["slots"].values() if isinstance(body.get("slots"), Mapping) else [body]
    return sum(by_kind(part.get("kind")).highlight_budget for part in parts if isinstance(part, Mapping))


def _page(page: Page, colour: str) -> Finding | None:
    structural = {numeral.strip() for numeral in page.ledger.structural}
    drawn = [text for text in marks(page.slide, colour) if text not in structural]
    recorded = Counter(_drawn(text) for text in page.ledger.highlights)
    extra = []
    for text in drawn:
        if recorded[text]:
            recorded[text] -= 1
        else:
            extra.append(text)
    budget = _budget(page)
    if not extra and len(drawn) <= budget:
        return None
    if len(drawn) > budget:
        message = "the slide draws %d texts in the highlight role, more than its budget of %d: %s" % (
            len(drawn), budget, ", ".join("\"%s\"" % text for text in extra or drawn))
    else:
        message = "the slide draws %s in the highlight role, which none of its components records as a highlight" % (
            ", ".join("\"%s\"" % text for text in extra))
    return Finding(rule="H-01", level="fail", slide=page.name, pointer=page.pointer, message=message, fix=FIX)


def audit(pptx: Path, spec: Spec, result: BuildResult) -> tuple[Finding, ...]:
    colour = theme_for(spec).hex("highlight").lstrip("#").upper()
    found = (_page(page, colour) for page in pages(Presentation(str(pptx)), spec, result))
    return tuple(finding for finding in found if finding is not None)
