# Derived from hire-your-mck, (c) 2026 Brian Lee, MIT licence (see LICENSE).
"""Confidence grade of every number (V-05, V-06), shown in the source workbook.

A  T1/T2 source, excerpt re-found on the page, and for title or exec summary numbers a second
   independent source that agrees
B  the excerpt is quoted from the case, the user's own material or one T1/T2 source not yet re-checked or not yet
   confirmed by a second
C  the excerpt was not re-found in the file it quotes, a T3, T4 or untiered source, a page that could not be
   re-checked, or sources that disagree without a reason
E  our estimate: calc and assumptions, basis shown on the slide (B-08)

Stdlib only: it reads a loaded Spec, so ucd.spec never imports the render layer.
"""
from collections.abc import Mapping

from ucd.spec.load import Spec
from ucd.spec.numbers import refs_in

GRADES = {
    "A": "Primary or research source, re-checked on the page, key numbers confirmed by a second source",
    "B": "Quoted from its source: the case, the user's own material, or one good web source not yet confirmed by a "
         "second. A quote from a file whose text was extracted was found there again by script; a web quote with no "
         "saved file was not looked up, nor was a number read from an image",
    "C": "Lower confidence: excerpt not re-found in the file it quotes, a secondary source, a page that could not be "
         "re-checked, or sources that disagree",
    "E": "Team estimate: built from sourced inputs with stated assumptions",
}
NOT_REFOUND = "excerpt not re-found in the file it quotes"
WEB_UNSAVED = "web excerpt, not looked up by script"
WEB_SAVED = "web, quoted from a saved file"
CASE_KINDS = ("case", "user_provided")  # the kinds of source that hold the case
_RANK = "ABCE"


def agrees(a: float, b: float, rel: float = 0.02) -> bool:
    """Two values for the same metric agree within 2%."""
    if a == b:
        return True
    return abs(a - b) <= rel * max(abs(a), abs(b))


def key_refs(spec: Spec) -> frozenset[str]:
    """Numbers the reader takes away: those in action titles and in the executive summary rows."""
    refs = set()
    for slide in spec.slides:
        if slide.get("role") == "content":
            refs |= set(refs_in(slide.get("title") or ""))
    refs |= set(refs_in((spec.deck.get("storyline") or {}).get("exec_rows", ())))
    return frozenset(refs)


def has_case(spec: Spec) -> bool:
    """Whether the deck works from a case: it is in case mode and one of its sources is the case or other material the
    user gave. A case deck made from public sources alone has no case for a number to be outside of."""
    meta = spec.deck.get("meta")
    return isinstance(meta, Mapping) and meta.get("mode") == "case" and any(
        isinstance(source, Mapping) and source.get("kind") in CASE_KINDS for source in spec.sources.values())


def on_web(spec: Spec, dp_id: str) -> bool:
    """Whether a data point rests on a web source: its own source kind is web, or that of a point its derived_from
    names, walked transitively with each point visited once. In a deck that has_case, its slide carries the Outside the
    case label (D6). It reads what it can, so a spec the schema rejected still compiles to its draft."""
    seen: set[str] = set()
    todo = [dp_id]
    while todo:
        ref = todo.pop()
        if ref in seen:
            continue
        seen.add(ref)
        point = spec.points.get(ref)
        if not isinstance(point, Mapping):
            continue
        source_id = point.get("source_id")
        source = spec.sources.get(source_id) if isinstance(source_id, str) else None
        if isinstance(source, Mapping) and source.get("kind") == "web":
            return True
        inputs = point.get("derived_from")
        if isinstance(inputs, (list, tuple)):
            todo += [i for i in inputs if isinstance(i, str)]
    return False


def grade(spec: Spec, dp_id: str, not_refound: frozenset[str] = frozenset()) -> tuple[str, str]:
    """(letter, reason) for one data point. A point in not_refound grades C, unless its excerpt was read from an
    image: the extracted text cannot hold an image's words, so it keeps its source grade."""
    return _grade(spec, dp_id, not_refound, frozenset())


def _grade(spec: Spec, dp_id: str, not_refound: frozenset[str], seen: frozenset[str]) -> tuple[str, str]:
    d = spec.points.get(dp_id)
    if d is None:
        return "C", "unknown data point"
    if d.get("estimate"):
        return "E", "estimate"
    src = spec.sources.get(d.get("source_id"), {})
    if src.get("kind") == "derived":
        # a calculation is as good as its weakest input
        seen = seen | {dp_id}
        ins = [_grade(spec, i, not_refound, seen) for i in d.get("derived_from", ()) if i not in seen]
        if any(g == "E" for g, _ in ins):
            return "E", "built on an estimate"
        worst = max(ins, key=lambda g: _RANK.index(g[0]), default=("B", "derived"))
        return worst[0], f"derived; weakest input: {worst[1]}"
    if dp_id in not_refound and d.get("excerpt_from") != "image":
        return "C", NOT_REFOUND
    ver = d.get("verified") or {}
    if src.get("kind") == "web":
        if src.get("tier") in ("T3", "T4") or not src.get("tier"):
            return "C", f"{src.get('tier') or 'untiered'} source"
        if ver.get("result") in ("not_found", "unreachable"):
            return "C", f"re-check: {ver['result'].replace('_', ' ')}"
    for c in d.get("corroboration", ()):
        if isinstance(c.get("value"), (int, float)) and not agrees(c["value"], d["value"]) and not c.get("note"):
            return "C", f"second source {c.get('source_id')} says {c['value']:g}"
    if src.get("kind") != "web":
        return "B", "user data" if src.get("kind") == "user_provided" else src.get("kind", "")
    if ver.get("result") != "match":
        return "B", WEB_SAVED if src.get("input_id") else WEB_UNSAVED
    if dp_id in key_refs(spec) and not d.get("corroboration"):
        return "B", "key number with one source"
    return "A", "re-checked" + (", corroborated" if d.get("corroboration") else "")
