"""answers.md, for a case deck: each discussion question with its bottom-line answer and the slides that support it.

A question maps to a section as rule U-C1 reads it: the section its section field names, or else the first section
whose question field names it. Its answer is the text of the first exec row of that section, which the executive
summary shows; the Bottom line row names no section, so it answers no single question. The supporting slides are the
slides of that section in deck order (compile.compiler.plan): its content slides, then any backup slide that names
it. Tokens are written as their values and every dash as a hyphen.
"""
from collections.abc import Mapping
from typing import Any

from ucd.compile.compiler import plan
from ucd.emit.storyline import DEFAULT_TITLE, one_line
from ucd.spec.load import Spec

NO_ROW = "none yet; the executive summary has no row for section %s"
NO_SECTION = "none yet; the question names no section"
NO_SLIDES = "none"


def _list(value: Any) -> list[Mapping]:
    return [item for item in value if isinstance(item, Mapping)] if isinstance(value, (list, tuple)) else []


def _part(spec: Spec, key: str) -> Mapping:
    value = spec.deck.get(key)
    return value if isinstance(value, Mapping) else {}


def _section_of(question: Mapping, sections: list[Mapping]) -> Any:
    return question.get("section") or next(
        (section.get("id") for section in sections if section.get("question") == question.get("id")), None)


def _block(spec: Spec, number: int, question: Mapping, sections: list[Mapping], slides: list[Mapping]) -> list[str]:
    section_id = _section_of(question, sections)
    rows = _list(_part(spec, "storyline").get("exec_rows"))
    row = next((row for row in rows if section_id is not None and row.get("section") == section_id), None)
    if section_id is None:
        answer = NO_SECTION
    elif row is None:
        answer = NO_ROW % one_line(section_id, spec)
    else:
        answer = one_line(row.get("text"), spec)
    ids = [one_line(slide.get("id"), spec) for slide in slides
           if section_id is not None and slide.get("section") == section_id]
    return ["## %d. %s" % (number, one_line(question.get("text"), spec)), "Answer: " + answer,
            "Slides: " + (", ".join(ids) or NO_SLIDES)]


def answers_md(spec: Spec) -> str:
    """The answers document: a heading per question, in storyline order, with its answer and supporting slide ids."""
    sections = _list(spec.deck.get("sections"))
    slides = [entry.slide for entry in plan(spec) if entry.slide is not None]
    parts = ["# Answers: " + (one_line(_part(spec, "meta").get("title"), spec) or DEFAULT_TITLE)]
    for number, question in enumerate(_list(_part(spec, "storyline").get("questions")), start=1):
        parts += _block(spec, number, question, sections, slides)
    return "\n\n".join(parts) + "\n"
