"""The delivery summary, build.py's last stdout line on a final build: what was written and what the delivery note must
say about it.

summary(result, spec, audits, workbook) gives exactly KEYS:
- ok and draft: whether the deck is final or a draft; pptx, its path; slides, its slide count.
- xlsx: the workbook given, else None. storyline and answers: storyline.md and answers.md beside a final deck when
  they are there, answers only for a case deck, else None.
- fit_warnings: the fit warnings the compile reported. allowed_fits: a {"slide", "reason"} entry, in deck order, for
  each slide whose allow_fit gives a reason, the only kind that lets a fit warning through.
- wide_words: the words the compile reported as wider than their box, which PowerPoint breaks in the middle.
- ink_failures: the fail-level findings of the ink audit, audits["ink"]; audits maps each audit's name to its findings.
- image_numbers: the data points read from an image (excerpt_from image), which no script can re-find.
- estimates: a {"label", "basis"} entry, as the estimate note prints them, for each data point that is an estimate, in
  the spec's order. One that no slide shows is listed too, as image_numbers counts it: the source workbook holds it.
- literals: the literals the slides declare and the names in meta.names that hold a number. placeholders: a
  {"slide", "label"} entry for each placeholder point still open in a slide's body, in deck order.
- ghosts: the ids of the content and backup slides that are not filled yet, in deck order; a deck with one is not a
  finished deck, as the rules for one did not run.
- pictures: a {"slide", "alt"} entry for each picture a slide's body shows, in deck order; no script reads the numbers
  in one.
- dropped: a {"old_slide", "text", "why"} entry for each number of the old deck that a restyled deck leaves out, in the
  order of its map; empty in every other mode.
- defaults_applied: the default ids recorded in qa.checkpoints, in checkpoint order; a default_id that holds several,
  separated by commas, gives each its own entry.
- judged_fails: a {"rule", "note"} entry for each judged rule whose verdict in qa.judged is fail, in the order of
  JUDGED_RULES, whatever the mode.
- pptx_mb: the deck's size in megabytes of 1,000,000 bytes, to two decimals.
Every text it quotes from the spec but a slide id has its dashes written as hyphens.

LIMITS are the keys the user must hear about before delivery, which build.py adds to a draft's line too once its audits
have run.
"""
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from ucd.checks.carried import compare, restyle_block
from ucd.checks.core import Finding
from ucd.checks.judged import JUDGED_RULES
from ucd.checks.rules_restyle import PICTURE
from ucd.checks.rules_storyline import component_bodies
from ucd.compile.chrome import estimate_texts
from ucd.compile.compiler import BuildResult, plan
from ucd.components.base import plain, shown
from ucd.extract.text import ExtractIndex
from ucd.spec.load import Spec
from ucd.spec.notes import is_estimate
from ucd.spec.numbers import listed_names

KEYS = ("ok", "draft", "pptx", "xlsx", "storyline", "answers", "slides", "fit_warnings", "allowed_fits", "wide_words",
        "ink_failures", "image_numbers", "estimates", "literals", "placeholders", "ghosts", "pictures",
        "dropped", "defaults_applied", "judged_fails", "pptx_mb")
LIMITS = ("allowed_fits", "wide_words", "image_numbers", "estimates", "literals", "placeholders", "ghosts",
          "pictures", "dropped", "judged_fails")
STORYLINE_MD = "storyline.md"
ANSWERS_MD = "answers.md"
INK = "ink"
MEGABYTE = 1_000_000


def _part(spec: Spec, key: str) -> Mapping:
    value = spec.deck.get(key)
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list:
    return list(value) if isinstance(value, (list, tuple)) else []


def _beside(result: BuildResult, name: str) -> str | None:
    """The document beside a final deck, when it is there."""
    path = result.pptx.with_name(name)
    return str(path) if not result.draft and path.is_file() else None


def _slides(spec: Spec) -> list[Mapping]:
    """The spec's content and backup slides in deck order."""
    return [entry.slide for entry in plan(spec) if entry.slide is not None]


def _allowed_fits(spec: Spec) -> list[dict]:
    found = []
    for slide in _slides(spec):
        allow = slide.get("allow_fit")
        reason = allow.get("reason") if isinstance(allow, Mapping) else None
        if isinstance(reason, str) and reason.strip():
            found.append({"slide": slide.get("id"), "reason": plain(reason)})
    return found


def _placeholder_labels(node: Any) -> list[Any]:
    if isinstance(node, Mapping):
        own = [node.get("label")] if node.get("placeholder") is True else []
        return own + [label for value in node.values() for label in _placeholder_labels(value)]
    return [label for item in _list(node) for label in _placeholder_labels(item)]


def _placeholders(spec: Spec) -> list[dict]:
    return [{"slide": slide.get("id"), "label": shown(label, spec.points)}
            for slide in _slides(spec) for label in _placeholder_labels(slide.get("body"))]


def _ghosts(spec: Spec) -> list[Any]:
    return [slide.get("id") for slide in _slides(spec) if slide.get("status") != "filled"]


def _pictures(spec: Spec) -> list[dict]:
    return [{"slide": slide.get("id"), "alt": shown(part.get("alt"), spec.points)}
            for slide in _slides(spec) for part in component_bodies(slide.get("body")) if part.get("kind") == PICTURE]


def _dropped(spec: Spec) -> list[dict]:
    index, block = ExtractIndex.for_spec(spec), restyle_block(spec)
    text = index.texts.get(block.get("input_id"), "") if index else ""
    return [{"old_slide": found.slide.number, "text": plain(number.text), "why": plain(why)}
            for found in (compare(spec, text) if block else ()) for number, why in found.left_out]


def _estimates(spec: Spec) -> list[dict]:
    texts = [estimate_texts(spec, ref) for ref in spec.points if is_estimate(spec, ref)]
    return [{"label": label, "basis": basis} for label, basis in texts]


def _defaults(spec: Spec) -> list[str]:
    checkpoints = _part(spec, "qa").get("checkpoints")
    entries = checkpoints.values() if isinstance(checkpoints, Mapping) else ()
    recorded = [entry.get("default_id") for entry in entries if isinstance(entry, Mapping)]
    return [plain(part.strip()) for ids in recorded if isinstance(ids, str) for part in ids.split(",") if part.strip()]


def _judged_fails(spec: Spec) -> list[dict]:
    judged = _part(spec, "qa").get("judged")
    entries = judged if isinstance(judged, Mapping) else {}
    recorded = [(rule_id, entries.get(rule_id)) for rule_id in JUDGED_RULES]
    return [{"rule": rule_id, "note": plain(entry.get("note", ""))} for rule_id, entry in recorded
            if isinstance(entry, Mapping) and entry.get("verdict") == "fail"]


def _fails(findings: Iterable[Finding]) -> int:
    return sum(1 for finding in findings if finding.level == "fail")


def summary(result: BuildResult, spec: Spec, audits: Mapping[str, Iterable[Finding]], workbook: Path | None) -> dict:
    """build.py's last line for result, the compiled deck of spec, with its audits' findings by audit name and its
    workbook."""
    case = _part(spec, "meta").get("mode") == "case"
    return {
        "ok": not result.draft,
        "draft": result.draft,
        "pptx": str(result.pptx),
        "xlsx": str(workbook) if workbook is not None else None,
        "storyline": _beside(result, STORYLINE_MD),
        "answers": _beside(result, ANSWERS_MD) if case else None,
        "slides": len(result.ledgers),
        "fit_warnings": sum(1 for warning in result.report.warnings if warning.kind == "fit"),
        "allowed_fits": _allowed_fits(spec),
        "wide_words": sum(1 for warning in result.report.warnings if warning.kind == "word_too_wide"),
        "ink_failures": _fails(audits.get(INK, ())),
        "image_numbers": sum(1 for point in spec.points.values() if point.get("excerpt_from") == "image"),
        "estimates": _estimates(spec),
        "literals": len(listed_names(spec)) + sum(
            len(_list(slide.get("literals"))) for slide in spec.slides if isinstance(slide, Mapping)),
        "placeholders": _placeholders(spec),
        "ghosts": _ghosts(spec),
        "pictures": _pictures(spec),
        "dropped": _dropped(spec),
        "defaults_applied": _defaults(spec),
        "judged_fails": _judged_fails(spec),
        "pptx_mb": round(result.pptx.stat().st_size / MEGABYTE, 2),
    }
