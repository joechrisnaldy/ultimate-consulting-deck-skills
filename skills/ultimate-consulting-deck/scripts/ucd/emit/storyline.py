"""storyline.md: the deck read as titles only, the answer first.

The document opens with meta.title as its heading and storyline.answer below it. Then each section is a heading, its
title, followed by one line per content slide in it, in deck order (compile.compiler.plan), so a reader can check that
the titles alone tell the story. Content slides in no section follow under "Other slides", and backup slides under
"Backup". Tokens are written as their values and every dash as a hyphen, as the slides show them.
"""
from collections.abc import Mapping
from typing import Any

from ucd.compile.compiler import plan
from ucd.components.base import shown
from ucd.draw.measure import run_text
from ucd.spec.load import Spec

DEFAULT_TITLE = "Storyline"
OTHER = "Other slides"
BACKUP = "Backup"


def _part(spec: Spec, key: str) -> Mapping:
    value = spec.deck.get(key)
    return value if isinstance(value, Mapping) else {}


def one_line(text: Any, spec: Spec) -> str:
    """Spec text as the slide shows it, its runs of white space and line breaks made single spaces. What a run drops is
    dropped here too, as a lone surrogate cannot be written to a UTF-8 file."""
    return " ".join(run_text(shown(text, spec.points)).split())


def _title_line(slide: Mapping, spec: Spec) -> str:
    title = one_line(slide.get("title"), spec)
    return "- " + (title or "(slide %s has no title yet)" % one_line(slide.get("id"), spec))


def storyline_md(spec: Spec) -> str:
    """The titles-only document: the deck's title and answer, then one line per slide under its section's heading."""
    lines = ["# " + (one_line(_part(spec, "meta").get("title"), spec) or DEFAULT_TITLE)]
    answer = one_line(_part(spec, "storyline").get("answer"), spec)
    if answer:
        lines += ["", answer]
    heading = None
    for entry in plan(spec):
        if entry.kind == "divider":
            name = one_line(entry.section.get("title"), spec) or one_line(entry.section.get("id"), spec)
        elif entry.kind == "content" and entry.section is None:
            name = OTHER
        elif entry.kind == "backup":
            name = BACKUP
        else:
            name = heading
        if name != heading or entry.kind == "divider":
            lines += ["", "## " + name, ""]
            heading = name
        if entry.slide is not None:
            lines.append(_title_line(entry.slide, spec))
    return "\n".join(lines) + "\n"
