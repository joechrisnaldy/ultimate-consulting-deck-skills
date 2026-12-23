"""The deck's slides in order, worked out from the spec alone, so that the deck and its source workbook number their
pages alike.

plan(spec) gives them: cover, executive summary (when the storyline has exec rows), agenda (when there are sections),
then per section its divider followed by its content slides in spec order, then any content slide that names no
section, then the end slide, then the backup slides in spec order. meta.dividers false leaves the dividers out. A quick
deck is its content slides and then its backup slides, with nothing generated around them.
"""
from collections.abc import Mapping
from dataclasses import dataclass

from ucd.spec.load import Spec


@dataclass(frozen=True)
class Planned:
    """One slide of the deck: kind is cover, exec_summary, agenda, divider, content, end or backup. slide is the
    spec's slide for content and backup, section the section of a divider or of a content slide, number the
    divider's number."""
    kind: str
    slide: Mapping | None = None
    section: Mapping | None = None
    number: int = 0


def _part(spec: Spec, key: str) -> Mapping:
    value = spec.deck.get(key)
    return value if isinstance(value, Mapping) else {}


def sections(spec: Spec) -> list[Mapping]:
    found = spec.deck.get("sections")
    return [s for s in found if isinstance(s, Mapping)] if isinstance(found, (list, tuple)) else []


def exec_rows(spec: Spec) -> list[Mapping]:
    rows = _part(spec, "storyline").get("exec_rows")
    return [row for row in rows if isinstance(row, Mapping)] if isinstance(rows, (list, tuple)) else []


def _story(spec: Spec, content: list[Mapping]) -> list[Planned]:
    """The generated slides and the content slides, from the cover to the end slide."""
    found = sections(spec)
    dividers = _part(spec, "meta").get("dividers") is not False
    planned = [Planned("cover")]
    planned += [Planned("exec_summary")] if exec_rows(spec) else []
    planned += [Planned("agenda")] if found else []
    for number, section in enumerate(found, start=1):
        planned += [Planned("divider", section=section, number=number)] if dividers else []
        planned += [Planned("content", slide=slide, section=section)
                    for slide in content if slide.get("section") == section.get("id")]
    known = [section.get("id") for section in found]  # a list: a malformed id may not be hashable
    planned += [Planned("content", slide=slide) for slide in content if slide.get("section") not in known]
    return [*planned, Planned("end")]


def plan(spec: Spec) -> tuple[Planned, ...]:
    """The deck's slides in order; the page number of each is its position counted from 1."""
    slides = [slide for slide in spec.slides if isinstance(slide, Mapping)]
    content = [slide for slide in slides if slide.get("role") != "backup"]
    quick = _part(spec, "meta").get("mode") == "quick"
    planned = [Planned("content", slide=slide) for slide in content] if quick else _story(spec, content)
    return (*planned, *(Planned("backup", slide=slide) for slide in slides if slide.get("role") == "backup"))
