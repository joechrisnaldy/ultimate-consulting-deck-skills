"""What a restyled deck keeps of the old one, worked out from the old deck's extracted text. Stdlib only.

The spec's restyle block maps each old slide to the new slides that carry it, and names each number left out with a
reason. compare() reads the old slides' numbers and finds each one on those new slides or on the executive summary: as
a data point they show, inside a literal they declare, or written as a word such as three. A point shows a number when
the slide prints the same figure, or the same rounded by no more than a hundredth; a chart's value, of which the file
holds more decimals than its label showed, may lose up to a tenth to rounding. Scales and currencies are compared, and
so are percent and none; other units are not. Numbers inside a name of the deck, such as Switch 2, are no data, and the
speaker notes are read on neither side.
"""
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, NamedTuple

from ucd.checks.rules_numbers import phrases, without
from ucd.extract.old_deck import OldNumber, OldSlide, old_numbers, old_slides
from ucd.spec.load import Spec
from ucd.spec.numbers import SHARE_UNIT, format_value, name_literals, normalise, refs_in, rounding_error, shown_places
from ucd.spec.registers import shown_entries
from ucd.spec.typed import currency, factor, typed_quantities

ROUNDING = 0.01  # how far, as a share of the old number, a rounded one may lie from it
CHART_ROUNDING = 0.1  # the same for a chart's value, when it is right to the last place the new slide prints
# a calc that only moves a number to another scale, as in raw / 1000
SCALING = re.compile(r"\s*([a-z][a-z0-9_]*)\s*[*/]\s*10*(?:\.0*)?\s*")
WORDS = ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
WORD_OF = {float(value): word for value, word in enumerate(WORDS, start=2)}  # one is as often a pronoun as a count
DOWNWARD = re.compile(r"(?i)\b(?:fall|fell|drop|down|declin|decreas|los[ste]|losing|lower|less|few|cut|sav|shr[aiu]nk|"
                      r"reduc|negative|minus|below|under|short|deficit|cost|outflow|contract|worse|slip|slid)")
SLIDE_TEXT = ("title", "source", "footnotes", "body")


class _Shown(NamedTuple):
    """A number a new slide shows: as printed, its unit, half a unit of its last place, and the text around it."""
    value: float
    unit: str
    step: float
    said: str


@dataclass(frozen=True)
class Carried:
    """One entry of the map: its place in it, the old slide, whether a new slide it leads to is still a ghost, the
    numbers neither shown nor named as left out, each number left out with the reason, and those shown with the other
    sign and no word that says so."""
    index: int
    slide: OldSlide
    waiting: bool
    missing: tuple[OldNumber, ...]
    left_out: tuple[tuple[OldNumber, str], ...]
    turned: tuple[OldNumber, ...]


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


def _typed(text: str) -> frozenset[tuple[float, str]]:
    return frozenset((quantity.value, quantity.unit) for quantity in typed_quantities(text, data=True))


def names_number(text: str, number: OldNumber) -> bool:
    """Whether the text, typed by the agent, names the old number: by value and unit, or just as the old slide does."""
    return (number.value, number.unit) in _typed(text) or normalise(text) == number.text


def _same_kind(ours: str, theirs: str) -> bool:
    """Whether two units may stand for the same thing: a share is no count, and a dollar no euro."""
    if (theirs == "%" and not SHARE_UNIT.search(ours)) or (ours == "%" and theirs not in ("", "%")):
        return False
    return not (currency(ours) and currency(theirs)) or currency(ours) == currency(theirs)


def _same(shown: _Shown, number: OldNumber) -> bool:
    """Whether the slide shows the old number, whichever way its sign goes. A number typed without a scale or a unit, as
    in a table, may have one that its slide states elsewhere, so it may be the same figure in the new unit's scale."""
    if not _same_kind(shown.unit, number.unit):
        return False
    old, ours = abs(number.value) * factor(number.unit), factor(shown.unit)
    for scale in {ours} if re.search("[A-Za-z%]", number.unit) else {1, ours}:
        off = abs(abs(shown.value) * scale - old)
        rounded = number.plotted and off <= shown.step * scale and off <= CHART_ROUNDING * old
        if rounded or off <= ROUNDING * old + 1e-9:
            return True
    return False


def _strings(node: Any) -> Iterable[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, Mapping):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            yield from _strings(value)


def _printed(spec: Spec, ref: str, texts: tuple[str, ...]) -> list[_Shown]:
    """What a slide shows of a data point: the point as printed, and the one it only moves to another scale."""
    point = spec.points[ref]
    value, unit, decimals = point["value"], point["unit"], point.get("decimals")
    said = " ".join([point.get("label", ""), *(text for text in texts if "{%s}" % ref in text)])
    step = 0.5 * 10 ** -shown_places(value, decimals)
    found = [_Shown(float(format_value(value, "", decimals).replace(",", "")), unit, step, said)]
    scaled = SCALING.fullmatch(point.get("calc") or "")
    base = spec.points.get(scaled.group(1)) if scaled else None
    if base and rounding_error(value, decimals) <= CHART_ROUNDING * abs(value):
        found.append(_Shown(base["value"], base["unit"], 0, said))
    return found


def _shown_by(spec: Spec, slides: list[Mapping]) -> tuple[list[_Shown], tuple[str, ...], frozenset[str]]:
    """What the new slides and the executive summary show: their data points, their literals, and the words of their
    text."""
    story = spec.deck.get("storyline") or {}
    shown = [story.get("answer", ""), story.get("exec_rows", ())]
    for slide in slides:
        body = slide.get("body") or {}
        parts = list(body["slots"].values()) if "slots" in body else [body]
        shown += [[slide.get(key, "") for key in SLIDE_TEXT],
                  [shown_entries(spec.deck.get("registers"), part) for part in parts]]
    texts = tuple(_strings(shown))
    return ([found for ref in refs_in(shown) if ref in spec.points for found in _printed(spec, ref, texts)],
            tuple(entry["text"] for slide in slides for entry in slide.get("literals", ())),
            frozenset(word for text in texts for word in re.findall(r"[a-z]+", text.lower())))


def _is_turned(number: OldNumber, shown: list[_Shown]) -> bool:
    """Whether each place that shows the number gives it the other sign, and no word there says it went down."""
    same = [found for found in shown if _same(found, number)]
    return bool(same and number.value) and all(
        (found.value < 0) != (number.value < 0) and not DOWNWARD.search(number.line + " " + found.said)
        for found in same)


def _carried(spec: Spec, index: int, entry: Mapping, old: OldSlide) -> Carried:
    to = entry["to"]
    slides = [slide for slide in spec.slides if slide.get("id") in to or not to]
    shown, literals, words = _shown_by(spec, slides)
    numbers = old_numbers(old)
    unseen = [number for number in numbers
              if not any(_same(found, number) for found in shown)
              and not any(names_number(text, number) for text in literals)
              and not (number.unit == "" and WORD_OF.get(number.value) in words)]
    reasons = {number: drop["why"] for number in unseen for drop in entry.get("dropped", ())
               if names_number(drop["text"], number)}
    if not to:
        reasons = {**{number: entry.get("why", "") for number in unseen}, **reasons}
    waiting = bool(to) and any(slide.get("status") != "filled" for slide in slides)
    return Carried(index, old, waiting, tuple(number for number in unseen if number not in reasons),
                   tuple((number, reasons[number]) for number in unseen if number in reasons),
                   tuple(number for number in numbers if to and _is_turned(number, shown)))


def compare(spec: Spec, text: str) -> tuple[Carried, ...]:
    """One Carried for each entry of the map whose old slide exists, in the map's order."""
    slides = {slide.number: slide for slide in slides_of(spec, text)}
    return tuple(_carried(spec, index, entry, slides[entry["from"]])
                 for index, entry in enumerate(restyle_block(spec).get("slides", ())) if entry["from"] in slides)
