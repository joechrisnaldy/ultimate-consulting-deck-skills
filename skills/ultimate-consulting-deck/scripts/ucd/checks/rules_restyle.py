"""What a deck takes over from elsewhere: pictures, in every mode, and an old deck, in restyle mode. Stdlib only.

U-I1 checks that each picture a slide's body names is a PNG or JPEG file in the spec folder. U-S3 checks the map from
the old deck's slides to the new ones, and U-S4 that each number the old deck shows is carried over or named as left
out; both read the text extract.py wrote for the old deck, so the comparison cannot be skipped (see carried.py).
"""
import json
from collections import Counter
from typing import Iterator, Mapping

from ucd.checks.carried import compare, names_number, restyle_block, slides_of
from ucd.checks.core import CheckContext, Finding, rule
from ucd.checks.rules_storyline import ALL_MODES, component_bodies
from ucd.extract.old_deck import LISTING, OldNumber, last_slide, old_numbers
from ucd.spec.load import Spec
from ucd.spec.paths import picture_problem

PICTURE = "picture"  # the body kind
DECK_KIND = "pptx"  # the kind of input a restyle starts from
RESTYLE = ("restyle",)
MOST_NAMED = 6  # how many missing numbers one message names
LINE_CHARS = 90
START_AGAIN = "new_spec.py --mode restyle --from <the old deck> writes the input, the map and the block."


def _fail(rule_id: str, pointer: str, message: str, fix: str, slide: str | None = None) -> Finding:
    return Finding(rule=rule_id, level="fail", slide=slide, pointer=pointer, message=message, fix=fix)


@rule("U-I1", "fail", "picture", ALL_MODES)
def pictures_are_in_the_spec_folder(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """Each picture a slide's body names is a PNG or JPEG file in the spec folder."""
    for index, slide in enumerate(spec.slides):
        for body in component_bodies(slide.get("body")):
            path = body.get("path")
            named = body.get("kind") == PICTURE and isinstance(path, str)
            problem = picture_problem(spec.root, path) if named else None
            if problem:
                yield _fail("U-I1", "/slides/%d/body" % index, "the picture %s %s" % (path, problem),
                            "Name a PNG or JPEG file by its path from the spec folder, such as media/in-1-s04-1.png; "
                            "extract.py saves an old deck's pictures there.", slide["id"])


def _old_input(spec: Spec) -> Mapping | None:
    wanted = restyle_block(spec).get("input_id")
    return next((entry for entry in spec.deck.get("inputs", ()) if entry["id"] == wanted), None)


def _old_text(spec: Spec, ctx: CheckContext) -> str:
    """The old deck's extracted text, or nothing for a deck without text, such as one of pictures alone."""
    entry = _old_input(spec)
    return (ctx.extracted.texts.get(entry["id"], "") if ctx.extracted else "") if entry else ""


def _listed_text(spec: Spec) -> bool:
    """Whether old-deck.json, which new_spec.py wrote beside the spec, gives a title or a number of the old deck."""
    try:
        slides = json.loads((spec.root / LISTING).read_text(encoding="utf-8"))["slides"]
        return any(slide["title"] or slide["numbers"] for slide in slides)
    except (OSError, ValueError, LookupError, TypeError):  # it is the agent's to keep or remove
        return False


def _source_findings(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """What is wrong with the input the restyle block names."""
    block, entry = restyle_block(spec), _old_input(spec)
    if entry is None:
        yield _fail("U-S3", "/restyle/input_id", "the restyle block names input %r, which does not exist"
                    % block["input_id"], "Use the id of the old deck in inputs. " + START_AGAIN)
    elif entry.get("kind", "").lower() != DECK_KIND:
        yield _fail("U-S3", "/restyle/input_id", "input %s is of kind %r, and a restyle starts from a .pptx file"
                    % (entry["id"], entry.get("kind", "")), "Ask the user for the deck as a .pptx file.")
    elif entry.get("text_path") and entry["id"] not in (ctx.extracted.texts if ctx.extracted else {}):
        yield _fail("U-S3", "/restyle/input_id", "the text of input %s, %s, cannot be read, so nothing is compared"
                    % (entry["id"], entry["text_path"]), "Run extract.py on the old deck again. " + START_AGAIN)
    elif not entry.get("text_path") and _listed_text(spec):
        yield _fail("U-S3", "/restyle/input_id", "input %s has no text_path, and %s says the old deck has text, so "
                    "nothing is compared" % (entry["id"], LISTING), "Set text_path to inputs/%s.txt." % entry["id"])
    elif entry.get("text_path") and not last_slide(_old_text(spec, ctx)):
        yield _fail("U-S3", "/restyle/input_id", "the text of input %s, %s, names no slide, so it is not the old deck's"
                    % (entry["id"], entry["text_path"]), "Run extract.py once with the old deck first and every other "
                    "file after it; each run numbers its files from in-1 and replaces what is there.")
    elif last_slide(_old_text(spec, ctx)) > block["old_slides"]:
        yield _fail("U-S3", "/restyle/old_slides", "the text of input %s holds slide %d, and old_slides is %d"
                    % (entry["id"], last_slide(_old_text(spec, ctx)), block["old_slides"]),
                    "Set old_slides to the old deck's slide count, pages in inventory.json.")


def _map_findings(spec: Spec) -> Iterator[Finding]:
    """Old slides that are not in the map, are in it twice, or do not exist."""
    block = restyle_block(spec)
    listed = Counter(entry["from"] for entry in block["slides"])
    for index, entry in enumerate(block["slides"]):
        if not 1 <= entry["from"] <= block["old_slides"]:
            yield _fail("U-S3", "/restyle/slides/%d/from" % index, "there is no old slide %d; the old deck has %d"
                        % (entry["from"], block["old_slides"]), "Remove the entry, or correct its from.")
    for number in range(1, block["old_slides"] + 1):
        if listed[number] != 1:
            yield _fail("U-S3", "/restyle/slides", "old slide %d is %s" % (
                number, "in the map twice" if listed[number] else "not in the map"),
                "Give each old slide one entry: the new slides that carry it in to, or an empty to and a why.")


def _entry_findings(spec: Spec, text: str) -> Iterator[Finding]:
    """An entry that leads to no slide of the deck, or that leaves something out without a reason or by mistake."""
    ours = {slide["id"] for slide in spec.slides}
    old = {slide.number: slide for slide in slides_of(spec, text)}
    for index, entry in enumerate(restyle_block(spec)["slides"]):
        at, name = "/restyle/slides/%d" % index, "old slide %d" % entry["from"]
        gone = [slide_id for slide_id in entry["to"] if slide_id not in ours]
        if gone:
            yield _fail("U-S3", at + "/to", "%s leads to %s, which the deck does not have" % (name, ", ".join(gone)),
                        "Use the ids of the new slides that carry it.")
        if not entry["to"] and not entry.get("why", "").strip():
            yield _fail("U-S3", at, "%s leads to no new slide and has no why" % name,
                        "Name the new slides that carry it, or say in why it is left out; the user reads the reason.")
        shows = old_numbers(old[entry["from"]]) if entry["from"] in old else ()
        for k, drop in enumerate(entry.get("dropped", ())):
            if not any(names_number(drop["text"], number) for number in shows):
                yield _fail("U-S3", "%s/dropped/%d" % (at, k), "%s does not show %s" % (name, drop["text"]),
                            "Write the number as the old slide does, such as $3.2 million, or remove the entry.")
            elif not drop["why"].strip():
                yield _fail("U-S3", "%s/dropped/%d" % (at, k), "%s of %s is left out and has no why"
                            % (drop["text"], name), "Say why it is left out; the user reads the reason.")


@rule("U-S3", "fail", "restyle", RESTYLE)
def every_old_slide_is_mapped(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """The restyle block names the old deck, a .pptx input with its extracted text, and maps each of its slides once:
    to new slides of the deck, or to none with a reason. Each number it names as left out is one the old slide shows,
    with a reason."""
    if not restyle_block(spec):
        yield _fail("U-S3", "", "the spec has no restyle block, so nothing is compared with the old deck", START_AGAIN)
        return
    yield from _source_findings(spec, ctx)
    yield from _map_findings(spec)
    yield from _entry_findings(spec, _old_text(spec, ctx))


def _named(number: OldNumber) -> str:
    line = number.line if len(number.line) <= LINE_CHARS else number.line[:LINE_CHARS].rstrip() + "..."
    return "%s (in \"%s\")" % (number.text, line)


@rule("U-S4", "fail", "restyle", RESTYLE)
def every_old_number_is_accounted_for(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """Each number an old slide shows is on a new slide it leads to, or on the executive summary, or is named in the
    entry's dropped with a reason. An old slide is compared once every new slide it leads to is filled. A number shown
    with the other sign gets a warning unless a word beside it says which way it went."""
    text = _old_text(spec, ctx)
    if last_slide(text) > restyle_block(spec).get("old_slides", 0):  # U-S3 finds it, and the numbers would be misplaced
        return
    for found in compare(spec, text):
        if found.missing and not found.waiting:
            more = len(found.missing) - MOST_NAMED
            entry = restyle_block(spec)["slides"][found.index]
            yield _fail("U-S4", "/restyle/slides/%d" % found.index, "old slide %d shows %s%s, and %s does not"
                        % (found.slide.number, "; ".join(_named(number) for number in found.missing[:MOST_NAMED]),
                           " and %d more" % more if more > 0 else "", ", ".join(entry["to"])),
                        "Record each as a data point that quotes its line, and show it on one of those slides, or add "
                        "the slide that shows it to the entry's to. For one shown rounded, keep the full value and set "
                        "decimals. For one left out, add {\"text\", \"why\"} to the entry's dropped. For one that is "
                        "part of a name, such as Switch 2, add the name to meta.names.")
        if found.turned and not found.waiting:
            entry = restyle_block(spec)["slides"][found.index]
            yield Finding(rule="U-S4", level="warn", slide=None, pointer="/restyle/slides/%d" % found.index,
                          message="old slide %d shows %s, and %s shows it with the other sign" % (
                              found.slide.number, "; ".join(map(_named, found.turned[:MOST_NAMED])),
                              ", ".join(entry["to"])),
                          fix="Give the data point the old sign, or say in words which way it went, such as fell.")
