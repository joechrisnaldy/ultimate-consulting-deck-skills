"""Navigation slides generated from the storyline and the sections: cover, executive summary, agenda, dividers, end.

The cover and the end slide carry meta.title and meta.kicker. The executive summary is titled "Executive summary: " and
storyline.answer, with one row per exec row; its source line names the sources of the numbers these show and of those
the notes they earn print, or leave to the source workbook, and then of the quoted numbers a calculated one of them
rests on, as many as the line has room for. The agenda lists the section titles, and each divider names its section and
the question it answers. Every slide but the cover and the end slide shows its page number and the footer. The page
number, the agenda chips and the divider numeral are structural numerals, which each slide's ledger registers. refs
names the data points each slide's deck text shows, the footer aside, for the notes and tags they earn
(compile.compiler.shown_points).
"""
from collections.abc import Iterable, Mapping
from typing import Any

from ucd.components.base import Ledger, shown
from ucd.draw import measure, nav
from ucd.draw.deck import Deck
from ucd.spec.load import Spec
from ucd.spec.notes import follow_notes, is_derived, rests_on, source_of
from ucd.spec.numbers import refs_in

SOURCE_PREFIX = "Source: "
SOURCE_W, SOURCE_PT = 8.6, 8  # the width and size furniture.chrome gives the source line
SOURCE_ROWS = 2  # the most its frame and the slack hold
OTHERS = "others in the source workbook"  # ends a source line that has no room for every name
EXEC_PREFIX = "Executive summary: "
# the slides draw.nav paints on BARE_FILL with no chrome: no rules, footer or page number
BARE = frozenset({"cover", "end"})
BARE_FILL = "structure"


def _part(spec: Spec, key: str) -> Mapping:
    value = spec.deck.get(key)
    return value if isinstance(value, Mapping) else {}


def sections(spec: Spec) -> list[Mapping]:
    found = spec.deck.get("sections")
    return [s for s in found if isinstance(s, Mapping)] if isinstance(found, (list, tuple)) else []


def exec_rows(spec: Spec) -> list[Mapping]:
    rows = _part(spec, "storyline").get("exec_rows")
    return [row for row in rows if isinstance(row, Mapping)] if isinstance(rows, (list, tuple)) else []


def _names(spec: Spec, refs: Iterable[str]) -> tuple[Any, ...]:
    """The name, as the spec writes it, of each point's source."""
    return tuple(source_of(spec, ref).get("name") for ref in refs)


def _source_line(spec: Spec, names: Iterable[Any]) -> str | None:
    named = [name for name in dict.fromkeys(shown(name, spec.points) for name in names) if name]
    return SOURCE_PREFIX + "; ".join(named) if named else None


def _source_names(spec: Spec, not_refound: frozenset[str]) -> tuple[Any, ...]:
    """The names the executive summary's source line holds, as the spec writes them: of the source of each data point
    that the answer, the rows and the notes they earn show, then of each quoted point these rest on. When they need
    more than SOURCE_ROWS, OTHERS takes the place of as many of the latter as it must. The spec has no field that
    shortens the line, so where even that is too long the first ones stand alone."""
    told = [ref for ref in follow_notes(spec, refs_in((_part(spec, "storyline").get("answer", ""), exec_rows(spec))),
                                        not_refound) if ref in spec.points]
    own = _names(spec, told)
    quoted = [item for ref in told for item in rests_on(spec, ref) if not is_derived(spec, item)]
    every = own + _names(spec, dict.fromkeys(quoted))
    tried = (every, *((*every[:end], OTHERS) for end in range(len(every) - 1, len(own) - 1, -1)))
    return next((names for names in tried
                 if measure.line_count(_source_line(spec, names) or "", SOURCE_W, SOURCE_PT) <= SOURCE_ROWS), own)


def refs(spec: Spec, kind: str, section: Mapping | None, not_refound: frozenset[str]) -> tuple[str, ...]:
    """The data points the deck text of a generated slide shows, the footer aside. section is a divider's."""
    meta = _part(spec, "meta")
    if kind == "cover":
        return refs_in((meta.get("title"), meta.get("kicker")))
    if kind == "exec_summary":
        return refs_in((_part(spec, "storyline").get("answer"), exec_rows(spec), _source_names(spec, not_refound)))
    if kind == "agenda":
        return refs_in([entry.get("title") for entry in sections(spec)])
    if kind == "divider":
        return refs_in((section.get("title"), _question(spec, section.get("question"))))
    return refs_in(meta.get("kicker"))


def _last(deck: Deck) -> Any:
    return deck.prs.slides[deck.idx() - 1]


def _kicker(spec: Spec) -> str | None:
    return shown(_part(spec, "meta").get("kicker"), spec.points) or None


def cover(deck: Deck, spec: Spec) -> tuple[Any, Ledger]:
    meta = _part(spec, "meta")
    kicker = _kicker(spec)
    s = nav.cover(deck, shown(meta.get("title"), spec.points), kicker=kicker)
    return s, Ledger().with_highlights(*([kicker] if kicker else []))


def exec_summary(deck: Deck, spec: Spec, page_no: int, not_refound: frozenset[str]) -> tuple[Any, Ledger]:
    rows = [(shown(row.get("label"), spec.points), shown(row.get("text"), spec.points)) for row in exec_rows(spec)]
    answer = shown(_part(spec, "storyline").get("answer"), spec.points)
    s = nav.exec_summary(deck, answer, rows, _source_line(spec, _source_names(spec, not_refound)), page_no,
                         prefix=EXEC_PREFIX)
    # the title's prefix and the last row's label chip are drawn in the highlight role
    return s, Ledger().with_structural(str(page_no)).with_highlights(EXEC_PREFIX.strip(), rows[-1][0])


def agenda(deck: Deck, spec: Spec, page_no: int) -> tuple[Any, Ledger]:
    numerals = nav.agenda(deck, [shown(section.get("title"), spec.points) for section in sections(spec)], page_no)
    # the chips take the highlight fill; as numeral chips they are accounted for in structural (components.base)
    return _last(deck), Ledger().with_structural(str(page_no), *numerals)


def _question(spec: Spec, question_id: Any) -> Any:
    """The text of the storyline question question_id names, as the spec writes it."""
    questions = _part(spec, "storyline").get("questions")
    found = next((q for q in (questions if isinstance(questions, (list, tuple)) else ())
                  if isinstance(q, Mapping) and q.get("id") == question_id), {})
    return found.get("text")


def divider(deck: Deck, spec: Spec, section: Mapping, number: int, page_no: int) -> tuple[Any, Ledger]:
    numeral = nav.divider(deck, number, shown(section.get("title"), spec.points), page_no,
                          question=shown(_question(spec, section.get("question")), spec.points) or None)
    return _last(deck), Ledger().with_structural(str(page_no), numeral)


def end(deck: Deck, spec: Spec) -> tuple[Any, Ledger]:
    kicker = _kicker(spec)
    s = nav.end_slide(deck, kicker=kicker)
    return s, Ledger().with_highlights(*([kicker] if kicker else []))
