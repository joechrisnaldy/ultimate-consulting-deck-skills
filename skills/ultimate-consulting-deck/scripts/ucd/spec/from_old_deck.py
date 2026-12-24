"""The files a restyled deck starts from, worked out from what extract.py read of the old one. Stdlib only.

Each old slide becomes one ghost slide, in the old order, and the map in deck.json leads from the one to the other. An
first slide that reads as a cover, and a last one that only says thank you, lead nowhere, since the new deck draws its
own. old-deck.json lists each old slide's title, pictures and numbers. A number stands there as a data point that only
needs its label, so nobody types it again.
"""
import re
from typing import Any

from ucd.extract.old_deck import LISTING, NOTES, OldNumber, OldSlide, has_exhibit, old_numbers, old_slides

SOURCE = {"id": "src-old", "kind": "user_provided", "name": "Original deck"}
SHORT_LINES = 4  # a cover or a closing slide has at most this many lines, each of at most SHORT_WORDS words
SHORT_WORDS = 12
SLIDES_PER_SECTION = 4
MAX_SECTIONS = 7  # the executive summary has a row for each
MAX_DECIMALS = 3  # as a data point allows
COVER = "the old cover; the new deck draws its own"
CLOSING = "the old closing slide; the new deck draws its own"
TITLE = "[Insert what this old slide says; %s has its title and numbers]" % LISTING
GOODBYE = re.compile(r"(?i)(?:many )?(?:thank(?:s| you)\b.*|(?:any |your )?questions(?: (?:and|&) answers)?|"
                     r"q ?(?:&|and) ?a|contacts?(?: us| details)?|(?:the )?end|merci\b.*|(?:vielen )?dank\b.*|"
                     r"danke\b.*|fragen|gracias\b.*)"
                     r"[ ?!.]*")
FIGURE = re.compile(r"\.([0-9]+)")


def _lines(slide: OldSlide) -> list[str]:
    return [line for name, lines in slide.blocks if name != NOTES for line in lines]


def _is_short(slide: OldSlide) -> bool:
    """Whether the slide could be a cover or a goodbye: a few short lines, no table or chart, and no figure. A small
    whole number without a unit is none, since it may belong to a name, such as Switch 2."""
    lines = _lines(slide)
    return (0 < len(lines) <= SHORT_LINES and all(len(line.split()) <= SHORT_WORDS for line in lines)
            and not has_exhibit(slide)
            and not any(number.unit or number.value % 1 or number.value >= 100 for number in old_numbers(slide)))


def _left_out(slides: tuple[OldSlide, ...]) -> dict[int, str]:
    """Why the first or the last slide leads to no new one; a deck of short slides alone keeps them all."""
    found = {}
    if _is_short(slides[0]):
        found[slides[0].number] = COVER
    if len(slides) > 1 and _is_short(slides[-1]) and GOODBYE.fullmatch(_lines(slides[-1])[0]):
        found[slides[-1].number] = CLOSING
    return found if len(found) < len(slides) else {}


def _slide_id(number: int) -> str:
    return "old-%02d" % number


def _point(slide: OldSlide, k: int, number: OldNumber) -> dict[str, Any]:
    decimals = len(FIGURE.search(number.text).group(1)) if FIGURE.search(number.text) else 0
    return {"id": "s%02d_%d" % (slide.number, k), "label": "", "value": number.value, "unit": number.unit,
            **({"decimals": decimals} if 1 < decimals <= MAX_DECIMALS else {}), "source_id": SOURCE["id"],
            "excerpt": number.line, "locator": "slide %d, %s" % (slide.number, number.shape)}


def _listed(slide: OldSlide, images: list[str]) -> dict[str, Any]:
    titled = [lines for name, lines in slide.blocks if name.startswith("Title")]
    lines = titled[0] if titled else tuple(_lines(slide)[:1])
    ours = re.compile(r"media/.+-s%02d-[0-9]+\.(?:png|jpg)" % slide.number)
    return {"slide": slide.number, "title": " ".join(lines),
            "pictures": [name for name in images if ours.fullmatch(name)],
            "numbers": [_point(slide, k, number) for k, number in enumerate(old_numbers(slide), start=1)]}


def _sections(count: int) -> list[int]:
    """How many slides each section gets: about SLIDES_PER_SECTION, as evenly as the count allows."""
    sections = min(MAX_SECTIONS, max(1, round(count / SLIDES_PER_SECTION)))
    return [count // sections + (k < count % sections) for k in range(sections)]


def restyle_files(base: dict, file: str, entry: dict, text: str) -> dict[str, Any]:
    """The JSON document of each file of the new spec, by its path in the spec folder. base is a deck.json without
    content, file the old deck's name, entry what the inventory says of it, and text its extracted text."""
    slides = old_slides(text, entry["pages"])
    left_out = _left_out(slides)
    kept = [slide.number for slide in slides if slide.number not in left_out]
    ids = [section for section, size in enumerate(_sections(len(kept)), start=1) for _ in range(size)]
    sections = ["s%d" % k for k in range(1, max(ids) + 1)]
    path = {"text_path": entry["text_path"]} if entry["text_path"] else {}
    rows = [{"label": "[Insert the topic]", "text": "[Insert what the old deck concludes on it]", "section": section}
            for section in sections]
    deck = {**base, "meta": {**base["meta"], "mode": "restyle", "dividers": False},
            "inputs": [{"id": entry["id"], "file": file, "kind": entry["kind"], **path}],
            "storyline": {"answer": "[Insert the old deck's own answer as one sentence]",
                          "exec_rows": [*rows, {"label": "Bottom line",
                                                "text": "[Insert the old deck's own recommendation]"}]},
            "sections": [{"id": section, "title": "[Insert a short section title]"} for section in sections],
            "restyle": {"input_id": entry["id"], "old_slides": len(slides), "slides": [
                {"from": slide.number, "to": [], "why": left_out[slide.number]} if slide.number in left_out else
                {"from": slide.number, "to": [_slide_id(slide.number)]} for slide in slides]}}
    ghosts = [{"id": _slide_id(number), "role": "content", "section": "s%d" % section, "status": "ghost",
               "title": TITLE, "source": "Source: [Insert the source the old slide names, or Original deck]"}
              for number, section in zip(kept, ids)]
    return {"deck.json": deck, "data.json": {"data_points": [], "sources": [{**SOURCE, "input_id": entry["id"]}]},
            LISTING: {"slides": [_listed(slide, entry["images"]) for slide in slides]},
            **{"slides/%02d.json" % k: slide for k, slide in enumerate(ghosts, start=1)}}
