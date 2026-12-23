"""What a restyled deck keeps of the old one, worked out from the old deck's extracted text. Stdlib only.

The spec's restyle block maps each old slide to the new slides that carry it, and names each number left out with a
reason. compare() reads the old slides' numbers and finds each one on those new slides or on the executive summary: as
a data point they show, inside a literal they declare, or written as a word such as three. A point shows a number when
it is the same figure, or the same rounded by no more than a hundredth. Numbers inside a name of the deck, such as
Switch 2, are no data, and the speaker notes are read on neither side.
"""
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from ucd.checks.rules_numbers import phrases, without
from ucd.extract.old_deck import OldNumber, OldSlide, old_numbers, old_slides
from ucd.spec.load import Spec
from ucd.spec.numbers import (excerpt_doubt, excerpt_numbers, name_literals, refs_in, typed_quantities, unit_scale_of,
                              value_in_excerpt)
from ucd.spec.registers import shown_entries

ROUNDING = 0.01  # how far, as a share of the old number, a rounded one may lie from it
WORDS = ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
WORD_OF = {float(value): word for value, word in enumerate(WORDS, start=2)}  # one is as often a pronoun as a count
SLIDE_TEXT = ("title", "source", "footnotes", "body")


@dataclass(frozen=True)
class Carried:
    """One entry of the map: its place in it, the old slide, whether a new slide it leads to is still a ghost, the
    numbers neither shown nor named as left out, and each number left out with the reason."""
    index: int
    slide: OldSlide
    waiting: bool
    missing: tuple[OldNumber, ...]
    left_out: tuple[tuple[OldNumber, str], ...]


def restyle_block(spec: Spec) -> Mapping:
    block = spec.deck.get("restyle")
    return block if isinstance(block, Mapping) else {}


def _deck_text(spec: Spec, text: str) -> str:
    """The old deck's text without the names of the new deck, line by line, so its locators stay."""
    names = phrases(name_literals(spec))
    return "\n".join(line if line.startswith("[s") else without(line, names) for line in text.splitlines()) if names \
        else text


def slides_of(spec: Spec, text: str) -> tuple[OldSlide, ...]:
    """The old deck's slides, as many as the restyle block says it has."""
    return old_slides(_deck_text(spec, text), restyle_block(spec).get("old_slides", 0))


def named_quantities(text: str) -> frozenset[tuple[float, str]]:
    return frozenset((quantity.value, quantity.unit) for quantity in typed_quantities(text))


def _same(point: Mapping, number: OldNumber) -> bool:
    """Whether the point shows the old number."""
    value, unit = abs(point["value"]), point["unit"]
    if not value_in_excerpt(value, unit, number.text) or excerpt_doubt(value, unit, number.text) == "percent":
        return False
    return any(abs(abs(old) - new) <= ROUNDING * abs(old) + 1e-9 for raw, absolute in excerpt_numbers(number.text)
               for old, new in ((raw, value), (absolute, value * unit_scale_of(unit))))


def _strings(node: Any) -> Iterable[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, Mapping):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            yield from _strings(value)


def _shown_by(spec: Spec, slides: list[Mapping]) -> tuple[list[Mapping], frozenset, frozenset[str]]:
    """What the new slides and the executive summary show: their data points, the quantities in their literals, and the
    words of their text."""
    story = spec.deck.get("storyline") or {}
    shown = [story.get("answer", ""), story.get("exec_rows", ())]
    for slide in slides:
        body = slide.get("body") or {}
        parts = list(body["slots"].values()) if "slots" in body else [body]
        shown += [[slide.get(key, "") for key in SLIDE_TEXT],
                  [shown_entries(spec.deck.get("registers"), part) for part in parts]]
    points = [spec.points[ref] for ref in refs_in(shown) if ref in spec.points]
    literals = [entry["text"] for slide in slides for entry in slide.get("literals", ())]
    return (points, frozenset(found for text in literals for found in named_quantities(text)),
            frozenset(word for text in _strings(shown) for word in re.findall(r"[a-z]+", text.lower())))


def _carried(spec: Spec, index: int, entry: Mapping, old: OldSlide) -> Carried:
    slides = [slide for slide in spec.slides if slide.get("id") in entry["to"]]
    points, literals, words = _shown_by(spec, slides)
    unseen = [number for number in old_numbers(old)
              if not any(_same(point, number) for point in points) and (number.value, number.unit) not in literals
              and not (number.unit == "" and WORD_OF.get(number.value) in words)]
    reasons = {key: drop["why"] for drop in entry.get("dropped", ()) for key in named_quantities(drop["text"])}
    if not entry["to"]:
        reasons = {**{(number.value, number.unit): entry.get("why", "") for number in unseen}, **reasons}
    left_out = tuple((number, reasons[number.value, number.unit]) for number in unseen
                     if (number.value, number.unit) in reasons)
    missing = tuple(number for number in unseen if (number.value, number.unit) not in reasons)
    return Carried(index, old, any(slide.get("status") != "filled" for slide in slides), missing, left_out)


def compare(spec: Spec, text: str) -> tuple[Carried, ...]:
    """One Carried for each entry of the map whose old slide exists, in the map's order."""
    slides = {slide.number: slide for slide in slides_of(spec, text)}
    return tuple(_carried(spec, index, entry, slides[entry["from"]])
                 for index, entry in enumerate(restyle_block(spec).get("slides", ())) if entry["from"] in slides)
