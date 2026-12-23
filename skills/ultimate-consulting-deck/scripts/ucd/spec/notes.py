"""What a slide shows through its notes. The notes under a slide name some of the points it shows, by their labels, and
the estimates those points are or rest on, by their labels and bases, and a number such a text holds is on the slide
too. These texts count even when the footnote has no room to list them all: it then points to the source workbook,
which prints them. Stdlib only, so the compiler and the source workbook read one account of it.
"""
from collections.abc import Iterable, Mapping
from typing import Any

from ucd.spec.grade import grade
from ucd.spec.load import Spec
from ucd.spec.numbers import refs_in


def is_estimate(spec: Spec, ref: str) -> bool:
    return bool(spec.points[ref].get("estimate"))


def source_of(spec: Spec, ref: str) -> Mapping:
    """The point's source, empty when it has none. It reads what it can, so a source_id that is not text names none."""
    source_id = spec.points[ref].get("source_id")
    return (spec.sources.get(source_id) if isinstance(source_id, str) else None) or {}


def is_derived(spec: Spec, ref: str) -> bool:
    """Whether the point's source is derived, so its derived_from says what it rests on."""
    return source_of(spec, ref).get("kind") == "derived"


def is_calculated(spec: Spec, ref: str) -> bool:
    """Whether the point is derived. An estimate, which has a note of its own, is not counted."""
    return is_derived(spec, ref) and not is_estimate(spec, ref)


def rests_on(spec: Spec, ref: str) -> tuple[str, ...]:
    """The point and those its derived_from leads to at any depth, each once, the nearest first. As in its grade, only
    a derived point rests on others. An id no point has leads nowhere, and neither does a derived_from that is not a
    list."""
    seen: list[str] = []
    todo = [ref]
    while todo:
        item = todo.pop(0)
        if item in seen or item not in spec.points:
            continue
        seen.append(item)
        inputs = spec.points[item].get("derived_from")
        if is_derived(spec, item) and isinstance(inputs, (list, tuple)):
            todo += [i for i in inputs if isinstance(i, str)]
    return tuple(seen)


def estimates_behind(spec: Spec, ref: str) -> tuple[str, ...]:
    """The estimates the point rests on, in the order of rests_on: itself when it is one, then the nearest first."""
    return tuple(item for item in rests_on(spec, ref) if is_estimate(spec, item))


def noted_texts(spec: Spec, ref: str, not_refound: frozenset[str],
                left_out: frozenset[str] = frozenset()) -> tuple[Any, ...]:
    """The texts that the notes the point earns print, as the spec writes them: its label when a note names it, and the
    label and the basis of each estimate it is or rests on. The calculation and estimate notes skip those left_out."""
    if ref not in spec.points:
        return ()
    named = is_calculated(spec, ref) and ref not in left_out or grade(spec, ref, not_refound)[0] == "C"
    estimates = [spec.points[item] for item in estimates_behind(spec, ref) if item not in left_out]
    return (*([spec.points[ref].get("label")] if named else []),
            *(point.get(key) for point in estimates for key in ("label", "basis")))


def follow_notes(spec: Spec, refs: Iterable[str], not_refound: frozenset[str],
                 left_out: frozenset[str] = frozenset()) -> tuple[str, ...]:
    """refs, each once, and the points that the notes they earn show, as noted_texts reads them. A point such a note
    adds may earn a note of its own, whose texts are read too, until none adds another."""
    known = tuple(dict.fromkeys(refs))
    noted = [text for ref in known for text in noted_texts(spec, ref, not_refound, left_out)]
    found = tuple(dict.fromkeys([*known, *refs_in(noted)]))
    return found if len(found) == len(known) else follow_notes(spec, found, not_refound, left_out)
