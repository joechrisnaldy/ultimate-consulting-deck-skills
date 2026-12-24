"""An old deck read back from the text extract.py wrote for it: its slides, and the numbers each one shows. Stdlib only.

The text gives each shape a locator line [s<N>/<shape name>] and then its lines, with a table's cells between bars and a
chart's values as "Revenue: 2024 = 44.1" (see pptx_text.py). A number is what a reader would take as data (see
spec/typed.py), and in a chart or a table's cell that may be one like 1950, which in a sentence is a year. A list marker
such as "2.", the slide's own number and whatever a footer, date or slide number placeholder holds are none, and neither
is a count of the slide's parts: 1, 2, 3 each alone in its shape, or at the start of a table's rows or of lines that go
on with a capital. The speaker notes are not read for numbers.
"""
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import NamedTuple

from ucd.spec.numbers import YEAR
from ucd.spec.typed import typed_quantities

LISTING = "old-deck.json"  # the file new_spec.py lists the old deck's numbers in
NOTES = "notes"  # the name the locator of a slide's speaker notes gives
LOCATOR = re.compile(r"\[s([0-9]+)/(.*)\]")
FURNITURE = re.compile(r"(?:Slide Number|Date|Footer) Placeholder\b")
ROW_NUMBER = re.compile(r"([0-9]{1,2})(?: (?![a-z])|$)")  # at the start of a line; 3 new ferries counts something
BAR = re.compile(r" ?\| ?")  # between the cells of a table's row
# a heading over dates and years
DATED = re.compile(r"(?i)\b(?:years?|dates?|when|since|launch(?:ed)?|opened|opens|start|due|deadline|founded|built|"
                   r"until)\b")
PLOTTED = re.compile(r"(.*) = (-?[0-9][0-9.]*(?:e[+-]?[0-9]+)?%?)")  # a chart's category and its value
BEHIND = "Values behind the shares: "  # a chart line with values its audience did not see
WORDY = re.compile("[A-Za-z]{2}")
CHIP = re.compile(r"[0-9]{1,2}")
LIST_MARKER = re.compile(r"[0-9]{1,2}[.)] ")
PAGE_NUMBER = r"(?i:(?:page|slide) )?%d(?: ?(?:/|of) ?[0-9]+)?"  # 4, 4 / 12 or Page 4 of 12, alone in its shape


@dataclass(frozen=True)
class OldSlide:
    """One slide: its number, and the name and the lines of each shape with text, in order, the notes last."""
    number: int
    blocks: tuple[tuple[str, tuple[str, ...]], ...]


@dataclass(frozen=True)
class OldNumber:
    """One number of a slide: as written, its value and the unit it is written in, its line and its shape's name.
    plotted marks a chart's value, of which the file may hold more decimals than the slide showed."""
    text: str
    value: float
    unit: str
    line: str
    shape: str
    plotted: bool = False


class _Part(NamedTuple):
    """A piece of a line that is read by itself: with data it may hold a number like 1950, and plotted is as above."""
    line: str
    text: str
    data: bool = False
    plotted: bool = False


def old_slides(text: str, count: int) -> tuple[OldSlide, ...]:
    """The deck's slides 1 to count, also those with no text. A locator for a slide past count is plain text."""
    blocks: dict[int, list[tuple[str, list[str]]]] = {number: [] for number in range(1, count + 1)}
    lines: list[str] = []
    for line in text.splitlines():
        locator = LOCATOR.fullmatch(line)
        if locator and int(locator.group(1)) in blocks:
            lines = []
            blocks[int(locator.group(1))].append((locator.group(2), lines))
        elif line.strip():
            lines.append(line)
    return tuple(OldSlide(number, tuple((name, tuple(held)) for name, held in found))
                 for number, found in blocks.items())


def last_slide(text: str) -> int:
    """The highest slide number a locator of the text gives; 0 for none."""
    return max((int(found.group(1)) for found in map(LOCATOR.fullmatch, text.splitlines()) if found), default=0)


def _counts_up(numbers: list[int]) -> bool:
    return len(numbers) > 1 and numbers == list(range(1, len(numbers) + 1))


def _rows(lines: tuple[str, ...]) -> list[list[str]]:
    """The cells of each line when the lines are a table's rows, else nothing."""
    rows = [BAR.split(line) for line in lines]
    return rows if rows and len(rows[0]) > 1 and len({len(row) for row in rows}) == 1 else []


def _uncounted(blocks: list[tuple[str, tuple[str, ...]]]) -> list[tuple[str, tuple[str, ...]]]:
    """The blocks without the chips that only count: 1, 2, 3, in that order, each alone in a shape of its own."""
    chips = [int(lines[0]) for _, lines in blocks if len(lines) == 1 and CHIP.fullmatch(lines[0])]
    if chips != sorted(chips) or not _counts_up(sorted(set(chips))):
        return blocks
    return [(name, lines) for name, lines in blocks if not (len(lines) == 1 and CHIP.fullmatch(lines[0]))]


def _table_parts(lines: tuple[str, ...], rows: list[list[str]]) -> Iterator[_Part]:
    """The cells of a table. A number like 1950 is data in it, unless its row or column is headed by a word such as year
    or launch, or it heads the column itself: beside another year, or over other numbers."""
    counted = _counts_up([int(row[0]) for row in rows if CHIP.fullmatch(row[0])])
    years = [[YEAR.fullmatch(cell) is not None for cell in row] for row in rows]
    for r, (line, row) in enumerate(zip(lines, rows)):
        for c, cell in enumerate(row):
            if c == 0 and counted and CHIP.fullmatch(cell):
                continue
            heads = sum(years[0]) > 1 or not any(other[c] for other in years[1:])
            yield _Part(line, cell, c > 0 and not (r == 0 and heads) and not DATED.search(rows[0][c] + " " + row[0]))


def _chart_parts(line: str) -> list[_Part]:
    """The series name, the categories in words and the values of a chart's line, or nothing for any other line."""
    name, _, rest = line.partition(": ")
    pairs = [PLOTTED.fullmatch(pair) for pair in rest.split("; ")]
    if not all(pairs):
        return []
    named = [_Part(line, text) for text in (name, *(pair.group(1) for pair in pairs)) if WORDY.search(text)]
    return named + [_Part(line, pair.group(2), data=True, plotted=True) for pair in pairs]


def has_exhibit(slide: OldSlide) -> bool:
    """Whether the slide holds a table or a chart that was read."""
    return any(_rows(lines) or any(map(_chart_parts, lines)) for name, lines in slide.blocks if name != NOTES)


def _parts(lines: tuple[str, ...]) -> Iterator[_Part]:
    """The lines of one shape in the pieces that are read for numbers."""
    rows = _rows(lines)
    if rows:
        yield from _table_parts(lines, rows)
        return
    starts = [ROW_NUMBER.match(line) for line in lines]
    counted = _counts_up([int(start.group(1)) for start in starts if start])
    for line, start in zip(lines, starts):
        if line.startswith(BEHIND):
            continue
        marker = LIST_MARKER.match(line) or (start if counted else None)
        yield from _chart_parts(line) or [_Part(line, line[marker.end():] if marker else line)]


def _is_page_number(slide: OldSlide, lines: tuple[str, ...]) -> bool:
    return re.fullmatch(PAGE_NUMBER % slide.number, " ".join(lines)) is not None


def old_numbers(slide: OldSlide) -> tuple[OldNumber, ...]:
    """The numbers the slide shows, each value and unit once, where it first stands."""
    found: dict[tuple[float, str], OldNumber] = {}
    shown = [(name, lines) for name, lines in slide.blocks if name != NOTES and not FURNITURE.match(name)]
    for name, lines in _uncounted(shown):
        if _is_page_number(slide, lines):
            continue
        for part in _parts(lines):
            for text, value, unit in typed_quantities(part.text, part.data):
                found.setdefault((value, unit), OldNumber(text, value, unit, part.line, name, part.plotted))
    return tuple(found.values())
