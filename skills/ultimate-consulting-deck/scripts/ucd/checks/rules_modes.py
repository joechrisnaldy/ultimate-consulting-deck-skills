"""The rule of each mode other than case: what its deck must be made of. Stdlib only.

U-S1 checks a strategy deck's storyline type, its sections and the content slides in each, and U-S2 that a quick deck is
one to five slides and nothing else. Both run on ghost slides too. B-04 owns the exec rows of sections.
"""
from collections import Counter
from typing import Iterator, Mapping

from ucd.checks.core import CheckContext, Finding, rule
from ucd.spec.load import Spec

STRATEGY_SECTIONS = (3, 7)
STRATEGY_SLIDES = (1, 5)  # the content slides of one section
QUICK_SLIDES = (1, 5)
NEEDS_OPTIONS = "decision"  # the storyline type that is about nothing but a choice


def _fail(rule_id: str, pointer: str, message: str, fix: str, slide: str | None = None) -> Finding:
    return Finding(rule=rule_id, level="fail", slide=slide, pointer=pointer, message=message, fix=fix)


def _content(spec: Spec) -> list[tuple[int, Mapping]]:
    """(index, slide) of each content slide."""
    return [(k, slide) for k, slide in enumerate(spec.slides) if slide.get("role") != "backup"]


def _type_findings(spec: Spec) -> Iterator[Finding]:
    kind = (spec.deck.get("storyline") or {}).get("type")
    if not kind:
        yield _fail("U-S1", "/storyline", "a strategy deck has no storyline.type",
                    "Set storyline.type to the storyline the deck follows; references/modes/strategy.md lists them.")
    if kind == NEEDS_OPTIONS and not (spec.deck.get("registers") or {}).get("options"):
        yield _fail("U-S1", "/registers/options", "a deck of storyline type decision lists no options",
                    "List the options in registers.options and mark one as the winner, or choose another storyline.")


def homeless_slides(rule_id: str, spec: Spec, known: set) -> Iterator[Finding]:
    """A content slide that names no section, or one that does not exist: it would be drawn after the last section."""
    for k, slide in _content(spec):
        section = slide.get("section")
        if not section:
            yield _fail(rule_id, "/slides/%d" % k, "slide %s names no section" % slide["id"],
                        "Set the slide's section to the one whose message it proves.", slide["id"])
        elif section not in known:
            yield _fail(rule_id, "/slides/%d/section" % k, "slide %s names section %r, which does not exist"
                        % (slide["id"], section),
                        "Use the id of the section whose message the slide proves, or add the section.", slide["id"])


@rule("U-S1", "fail", "mode", ("strategy",))
def strategy_deck_follows_a_storyline(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """storyline.type is set, and a deck of type decision lists options; the deck has 3 to 7 sections, each with 1 to 5
    content slides; and every content slide names one of them."""
    yield from _type_findings(spec)
    sections = spec.deck.get("sections") or ()
    fewest, most = STRATEGY_SECTIONS
    if not fewest <= len(sections) <= most:
        yield _fail("U-S1", "/sections", "the deck has %d sections; a strategy deck has %d to %d"
                    % (len(sections), fewest, most), "Merge sections that make one point, or split one that makes two.")
    counts = Counter(slide.get("section") for _, slide in _content(spec))
    fewest, most = STRATEGY_SLIDES
    for k, section in enumerate(sections):
        if not fewest <= counts[section["id"]] <= most:
            yield _fail("U-S1", "/sections/%d" % k, "section %s has %d content slides; it needs %d to %d"
                        % (section["id"], counts[section["id"]], fewest, most),
                        "Add a slide that proves the section's message, merge the section into another, or move slides "
                        "to the backup.")
    yield from homeless_slides("U-S1", spec, {section["id"] for section in sections})


@rule("U-S2", "fail", "mode", ("quick",))
def quick_deck_is_slides_alone(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A quick deck has 1 to 5 content slides, and no sections and no exec rows, which it would leave out without a
    word."""
    fewest, most = QUICK_SLIDES
    count = len(_content(spec))
    if not fewest <= count <= most:
        yield _fail("U-S2", "/slides", "the deck has %d content slides; a quick deck has %d to %d"
                    % (count, fewest, most), "Keep the slides that carry the message, or set meta.mode to strategy for "
                    "a longer deck with a storyline.")
    rows = (spec.deck.get("storyline") or {}).get("exec_rows")
    for pointer, given, name in (("/sections", spec.deck.get("sections"), "sections"),
                                 ("/storyline/exec_rows", rows, "exec rows")):
        if given:
            yield _fail("U-S2", pointer, "the spec has %s, which a quick deck does not draw" % name,
                        "Remove them, or set meta.mode to strategy for a deck with a storyline.")
