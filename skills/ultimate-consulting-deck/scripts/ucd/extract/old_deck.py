"""An old deck read back from the text extract.py wrote for it: its slides, and the numbers each one shows. Stdlib only.

The text gives each shape a locator line [s<N>/<shape name>] and then its lines (see pptx_in.py). A number is what a
reader would take as data. A label such as Q3 or 2026, a list marker such as "2.", the slide's own number and
whatever a footer, date or slide number placeholder holds are none, and neither is a count of the slide's parts: 1, 2, 3
each alone in its shape, or at the start of a table's rows. The speaker notes are not read for numbers.
"""
import re
from dataclasses import dataclass

from ucd.spec.numbers import Quantity, typed_quantities

NOTES = "notes"  # the name the locator of a slide's speaker notes gives
LOCATOR = re.compile(r"\[s([0-9]+)/(.*)\]")
FURNITURE = re.compile(r"(?:Slide Number|Date|Footer) Placeholder\b")
ROW_NUMBER = re.compile(r"([0-9]{1,2})(?: |$)")  # at the start of a line, a table's row perhaps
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
    """One number of a slide: as written, its value and the unit it is written in, its line and its shape's name."""
    text: str
    value: float
    unit: str
    line: str
    shape: str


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


def _uncounted(blocks: list[tuple[str, tuple[str, ...]]]) -> list[tuple[str, tuple[str, ...]]]:
    """The blocks without the numbers that only count: 1, 2, 3 alone in shapes of their own, or before a table's rows."""
    chips = {lines for _, lines in blocks if len(lines) == 1 and CHIP.fullmatch(lines[0])}
    kept = [(name, lines) for name, lines in blocks
            if not (lines in chips and _counts_up(sorted({int(chip) for chip, in chips})))]
    found = []
    for name, lines in kept:
        rows = [ROW_NUMBER.match(line) for line in lines]
        counted = _counts_up([int(row.group(1)) for row in rows if row])
        found.append((name, tuple(line[row.end():] if counted and row else line for line, row in zip(lines, rows))))
    return found


def _is_page_number(slide: OldSlide, lines: tuple[str, ...]) -> bool:
    return re.fullmatch(PAGE_NUMBER % slide.number, " ".join(lines)) is not None


def _quantities(line: str) -> tuple[Quantity, ...]:
    marker = LIST_MARKER.match(line)
    return typed_quantities(line[marker.end():] if marker else line)


def old_numbers(slide: OldSlide) -> tuple[OldNumber, ...]:
    """The numbers the slide shows, each value and unit once, where it first stands."""
    found: dict[tuple[float, str], OldNumber] = {}
    shown = [(name, lines) for name, lines in slide.blocks if name != NOTES and not FURNITURE.match(name)]
    for name, lines in _uncounted(shown):
        if _is_page_number(slide, lines):
            continue
        for line in lines:
            for text, value, unit in _quantities(line):
                found.setdefault((value, unit), OldNumber(text, value, unit, line, name))
    return tuple(found.values())
