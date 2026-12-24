# Derived from hire-your-mck, (c) 2026 Brian Lee, MIT licence (see LICENSE).
"""Storyline and title rules. Stdlib only.

A-01, A-02, A-04, A-05, A-07, A-09, A-12 and B-04 are ported from hire-your-mck's check.py, with this spec's field
names: highlight, count_word and clauses sit on the slide. U-T1 to U-T3 and U-P1 to U-P3 are this skill's own rules.
A-01 owns unresolved tokens in titles and A-07 every other unresolved reference, mistyped tokens included (a brace
left once the well-formed tokens are taken out); the other rules render an unknown token as written, so they neither
crash on it nor report it twice. A slotted body is read as its slots, in slot order.
"""
import re
from collections import Counter
from types import MappingProxyType
from typing import Any, Iterator, Mapping

from ucd.checks.core import CheckContext, Finding, rule
from ucd.draw.measure import paragraph_text, run_text, wrap_lines
from ucd.spec.formula import ids_in
from ucd.spec.load import Spec
from ucd.spec.numbers import TOKEN_RE, format_value
from ucd.spec.registers import REGISTER_KINDS, REGISTER_LISTS, branch_is_cut, drawn_rows, verdict_of

ALL_MODES = ("case", "strategy", "deep", "restyle", "quick")
STORY_MODES = ("case", "strategy", "deep", "restyle")  # the modes whose deck has an executive summary
TITLED_ROLES = ("content", "backup")

# U-T1 to U-T3: the title box
TITLE_WIDTH_IN = 12.11
TITLE_PT = 25
TITLE_MAX_LINES = 2
TITLE_WORDS = (8, 20)
EXEC_TITLE_PREFIX = "Executive summary: "

# A-04 and A-05
COUNTED_LISTS = ("options", "rows", "items", "risks", "levers")
TWO_PART_LAYOUTS = ("split_50", "split_55", "split_60", "split_band", "panels_2")

# A-09 (check.py 155-172): the first form whose pattern matches names a title's shape
TITLE_FORMS = (
    (", so", re.compile(r",\s+so\b", re.I)),
    ("colon", re.compile(r":")),
    ("dash", re.compile(r"\s[-" + chr(0x2013) + chr(0x2014) + r"]\s")),
    (", and", re.compile(r",\s+and\b", re.I)),
    (", but", re.compile(r",\s+but\b|\bhowever\b", re.I)),
    (", while", re.compile(r"\bwhile\b|\bwhereas\b", re.I)),
    (", with", re.compile(r",\s+with\b", re.I)),
    (", which", re.compile(r",\s+which\b", re.I)),
)
PLAIN_FORMS = ("one clause", "other")
MIN_TITLES_FOR_SHAPES = 8
SO_SHARE_LIMIT = 0.1
FORM_SHARE_LIMIT = 0.25

# A-12 (check.py 388-397): shown characters per slide
EXHIBIT_KINDS = frozenset({"table", "options_matrix", "column_bar", "waterfall", "slope", "risk_shift", "plan_grid",
                           "chevrons", "venn", "what_changed", "risk_table", "residual_table", "picture", "issue_tree"})
STATEMENT_KINDS = frozenset({"band"})
THIN_EXHIBIT = 300
THIN_OTHER = 450
CROWDED = 1300
# body values that are codes, not shown
CODE_KEYS = frozenset({"kind", "icon", "icons", "aligns", "rating", "win", "path", "show"})
UNSEEN_KEYS = CODE_KEYS | {"alt"}  # and a text that only a screen reader reads out
DRAWN_CODES = MappingProxyType({"options_matrix": frozenset({"rating"})})  # codes a body kind draws as words

# U-P1 and U-P2
DASH_NAMES = ((chr(0x2013), "an en dash"), (chr(0x2014), "an em dash"))
PLACEHOLDER = "[Insert"
# keys whose value names another entry of the spec (A-07), with the word a dangling one is reported under
ID_KEYS = MappingProxyType({"source_id": "source", "input_id": "input", "derived_from": "data point"})
# A-01 and A-07: a brace left once the well-formed {tokens} are taken out belongs to a mistyped token
STRAY_BRACE = re.compile(r"[{}]")
# the texts of a data point that a slide's notes or the source workbook prints
PRINTED = ("label", "basis", "assumptions")
TOKEN_SHAPE = "a token is a lowercase data point id in braces, such as {lease_cost}"
STRAY_BRACE_FIX = ("Write the token as the data point's id in braces, in lowercase letters, digits and underscores "
                   "and starting with a letter; rename a data point whose id does not fit, or remove the stray brace.")


def _escape(key: str) -> str:
    return key.replace("~", "~0").replace("/", "~1")


def _leaves(node: Any, pointer: str, key: str | None = None) -> Iterator[tuple[str, str | None, str]]:
    """(pointer, key, text) for every string under node; an item of a list reports the list's key."""
    if isinstance(node, str):
        yield pointer, key, node
    elif isinstance(node, Mapping):
        for name, value in node.items():
            yield from _leaves(value, "%s/%s" % (pointer, _escape(name)), name)
    elif isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            yield from _leaves(value, "%s/%d" % (pointer, index), key)


def _keys(node: Any, pointer: str) -> Iterator[tuple[str, str]]:
    """(pointer of the object, key) for every key of every object under node."""
    if isinstance(node, Mapping):
        for name, value in node.items():
            yield pointer, name
            yield from _keys(value, "%s/%s" % (pointer, _escape(name)))
    elif isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            yield from _keys(value, "%s/%d" % (pointer, index))


def _document_parts(spec: Spec) -> Iterator[tuple[str | None, str, Any]]:
    """(slide id or None, pointer, node) for the deck, each slide, each data point and each source."""
    yield None, "", spec.deck
    for index, slide in enumerate(spec.slides):
        yield slide.get("id"), "/slides/%d" % index, slide
    for name, entries in (("data_points", spec.points), ("sources", spec.sources)):
        for index, entry in enumerate(entries.values()):
            yield None, "/%s/%d" % (name, index), entry


def _document_leaves(spec: Spec) -> Iterator[tuple[str | None, str, str | None, str]]:
    """(slide id or None, pointer, key, text) for every string of the merged document."""
    for slide_id, base, node in _document_parts(spec):
        for pointer, key, text in _leaves(node, base):
            yield slide_id, pointer, key, text


def _at(rule_id: str, level: str, index: int, slide: Mapping, field: str, message: str, fix: str) -> Finding:
    """A finding on the slide at index, pointing at field, or at the whole slide when field is empty."""
    pointer = "/slides/%d" % index + ("/" + field if field else "")
    return Finding(rule=rule_id, level=level, slide=slide.get("id"), pointer=pointer, message=message, fix=fix)


def _titled(spec: Spec) -> Iterator[tuple[int, Mapping]]:
    """(index, slide) for every content and backup slide."""
    return ((index, slide) for index, slide in enumerate(spec.slides) if slide.get("role") in TITLED_ROLES)


def filled_deck(spec: Spec) -> bool:
    """True when the deck has a content or backup slide and every one of them has status filled. U-P2, U-Q1 and
    U-Q2 run only on a filled deck."""
    titled = [slide for _, slide in _titled(spec)]
    return bool(titled) and all(slide.get("status") == "filled" for slide in titled)


def component_bodies(body: Any) -> list[Mapping]:
    """The component bodies of a slide's body: the body itself, or each slot of a slotted body in slot order."""
    if not isinstance(body, Mapping):
        return []
    slots = body.get("slots")
    if isinstance(slots, Mapping):
        return [part for part in slots.values() if isinstance(part, Mapping)]
    return [body]


def _stray_brace(text: str) -> bool:
    """True when text holds a brace outside its well-formed {tokens}."""
    return STRAY_BRACE.search(TOKEN_RE.sub("", text)) is not None


def _value_text(point: Mapping) -> str:
    return format_value(point["value"], point["unit"], point.get("decimals"))


def _shown(text: str, spec: Spec) -> str:
    """text with each {token} of a defined data point rendered; an unknown token stays as written."""
    def swap(match: "re.Match[str]") -> str:
        point = spec.points.get(match.group(1))
        return match.group(0) if point is None else _value_text(point)
    return TOKEN_RE.sub(swap, text)


def _register_names(spec: Spec) -> dict:
    registers = spec.deck.get("registers") or {}
    return {key: {entry["id"]: entry["name"] for entry in registers.get(key, ())} for key in REGISTER_LISTS}


def _register_rows(part: Mapping, spec: Spec) -> tuple[str, list] | None:
    """For a body of a kind that draws a register's rows (REGISTER_KINDS), the register's name and its rows."""
    register = REGISTER_KINDS.get(part.get("kind"))
    if register is None:
        return None
    rows = (spec.deck.get("registers") or {}).get(register)
    return register, list(rows) if isinstance(rows, (list, tuple)) else []


def _body_shown(body: Any, spec: Spec) -> list[str]:
    """The texts a body shows, slot by slot for a slotted body: strings with tokens rendered, each data_ref as its
    formatted value, each id in an options, risks or levers list as its register entry's name, and the rating word
    an options matrix draws in each cell. A body of a kind that draws a register's rows shows what registers.drawn_rows
    gives, but the ids a measure addresses. Other codes such as kind and icon are left out, and so is a data_ref that
    names no data point."""
    names = _register_names(spec)
    shown = []
    for part in component_bodies(body):
        rows = drawn_rows(spec.deck.get("registers"), part)
        shown += [_shown(text, spec) for _, key, text in _leaves(rows, "") if key != "addresses"]
        drawn = DRAWN_CODES.get(part.get("kind"), frozenset())
        for _, key, text in _leaves(part, ""):
            if key in UNSEEN_KEYS and key not in drawn:
                continue
            if key == "data_ref":
                point = spec.points.get(text)
                if point is not None:
                    shown.append(_value_text(point))
            elif key in names:
                shown.append(names[key].get(text, text))
            else:
                shown.append(_shown(text, spec))
    return shown


def _fit_problem(text: str) -> str | None:
    """Why text fails as a title at 25 pt bold in the content width, or None when it fits (the U-T2 test)."""
    lines = wrap_lines(text, TITLE_WIDTH_IN, TITLE_PT, bold=True)
    if len(lines) > TITLE_MAX_LINES:
        return "takes %d lines at %d pt bold in %.2f in; the most is %d" % (len(lines), TITLE_PT, TITLE_WIDTH_IN,
                                                                           TITLE_MAX_LINES)
    if len(lines) > 1 and len(lines[-1].split()) == 1:
        return "ends on a last line of one word (%r)" % lines[-1]
    return None


@rule("A-01", "fail", "storyline", ALL_MODES)
def title_tokens_resolve(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """Every {token} in a title names a defined data point, and no brace is left outside the well-formed tokens
    (check.py 347-360)."""
    for index, slide in enumerate(spec.slides):
        title = slide.get("title", "")
        for name in dict.fromkeys(TOKEN_RE.findall(title)):
            if name not in spec.points:
                yield _at("A-01", "fail", index, slide, "title", "title token {%s} names no data point" % name,
                          "Add a data point with the id %s to data.json, or use the id of an existing one." % name)
        if _stray_brace(title):
            yield _at("A-01", "fail", index, slide, "title",
                      "the title holds a brace that is not part of a token; " + TOKEN_SHAPE, STRAY_BRACE_FIX)


@rule("A-02", "fail", "storyline", ALL_MODES)
def highlight_is_shown(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A filled slide declares a highlight, and it appears in the title or the body, whatever its capitals (check.py
    362-364, 412-415)."""
    for index, slide in enumerate(spec.slides):
        if slide.get("status") != "filled":
            continue
        highlight = slide.get("highlight", "")
        if not highlight.strip():
            yield _at("A-02", "fail", index, slide, "highlight", "the filled slide declares no highlight",
                      "Set highlight to the number or words the reader should see first, such as a {token} of the "
                      "title.")
            continue
        shown = _shown(highlight, spec).casefold()
        if shown not in _shown(slide.get("title", ""), spec).casefold() and \
                not any(shown in text.casefold() for text in _body_shown(slide.get("body"), spec)):
            yield _at("A-02", "fail", index, slide, "highlight",
                      "highlight %r appears in neither the title nor the body" % highlight,
                      "Highlight a number or words the title or the body shows, or add them to the title.")


@rule("A-04", "warn", "storyline", ALL_MODES)
def count_word_matches_body(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """count_word equals the length of the body's first list among options, rows, items, risks and levers, or for a
    body of a kind that draws a register's rows, the number of rows in that register; for an issue tree, the branches
    that were kept, the claims, or, where it shows the verdicts, the claims with one verdict, since a title may count
    any of them; in a slotted body, the first such list in slot order (check.py 437-442)."""
    for index, slide in enumerate(spec.slides):
        count = slide.get("count_word")
        if count is None:
            continue
        found = next(filter(None, (_counted(part, spec) for part in component_bodies(slide.get("body")))), None)
        if found is not None and count not in found[1]:
            yield _at("A-04", "warn", index, slide, "count_word", "count_word is %d but %s" % (count, found[0]),
                      "Make the count in the title match the body, then set count_word to it.")


def _tree_counts(spec: Spec, verdicts_shown: bool) -> tuple[str, set[int]]:
    """The size of the issue tree in words, and what a title can count in it."""
    branches = (spec.deck.get("registers") or {}).get("branches") or ()
    kept = [branch for branch in branches if not branch_is_cut(branch)]
    verdicts = Counter(verdict_of(leaf) for branch in kept for leaf in branch.get("leaves") or ())
    claims = sum(verdicts.values())
    return ("the issue tree has %d branches and %d claims" % (len(kept), claims),
            {len(kept), claims, *(verdicts.values() if verdicts_shown else ())})


def _counted(part: Mapping, spec: Spec) -> tuple[str, set[int]] | None:
    """What A-04 counts in a body, in words, and the numbers a title may give: the size of the register a register kind
    draws, those of an issue tree, or the length of the first list."""
    if part.get("kind") == "issue_tree":
        return _tree_counts(spec, part.get("show") == "verdicts")
    register = _register_rows(part, spec)
    if register is not None:
        return "the %s register the body draws has %d" % (register[0], len(register[1])), {len(register[1])}
    key = next((key for key in COUNTED_LISTS if isinstance(part.get(key), (list, tuple))), None)
    return None if key is None else ("the body's %s list has %d" % (key, len(part[key])), {len(part[key])})


@rule("A-05", "warn", "storyline", ALL_MODES)
def two_clauses_get_two_parts(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A title of two clauses sits on a layout of two parts (check.py 444)."""
    for index, slide in enumerate(spec.slides):
        layout = slide.get("layout")
        if slide.get("clauses") == 2 and layout not in TWO_PART_LAYOUTS:
            yield _at("A-05", "warn", index, slide, "clauses",
                      "the title has two clauses but the layout %s is not one of two parts" % (layout or "(none)"),
                      "Use %s so each clause gets its part, or rewrite the title as one clause."
                      % ", ".join(TWO_PART_LAYOUTS))


def _unresolved_text_refs(spec: Spec) -> Iterator[Finding]:
    """Every data_ref, and every {token} or stray brace outside the slide titles, of the deck and the slides, and of
    each data point's label, basis and assumptions, which a slide's notes or the source workbook prints."""
    places = [(None, "", spec.deck)] + [(slide, "/slides/%d" % i, slide) for i, slide in enumerate(spec.slides)]
    places += [(None, "/data_points/%d" % i, {key: point[key] for key in PRINTED if key in point})
               for i, point in enumerate(spec.points.values())]
    for slide, base, node in places:
        for pointer, key, text in _leaves(node, base):
            if slide is not None and pointer == base + "/title":
                continue  # A-01 owns the tokens of titles
            names = (text,) if key == "data_ref" else TOKEN_RE.findall(text)
            for name in dict.fromkeys(names):
                if name not in spec.points:
                    what = "data_ref %r" % name if key == "data_ref" else "token {%s}" % name
                    yield Finding(rule="A-07", level="fail", slide=slide.get("id") if slide else None,
                                  pointer=pointer, message="%s names no data point" % what,
                                  fix="Add a data point with the id %s to data.json, or use the id of an existing "
                                      "one." % name)
            if key != "data_ref" and _stray_brace(text):
                yield Finding(rule="A-07", level="fail", slide=slide.get("id") if slide else None, pointer=pointer,
                              message="the text holds a brace that is not part of a token; " + TOKEN_SHAPE,
                              fix=STRAY_BRACE_FIX)


def _unresolved_ids(spec: Spec) -> Iterator[Finding]:
    """Every source_id, input_id and derived_from id anywhere in the document."""
    known = {"source": spec.sources, "data point": spec.points,
             "input": {entry.get("id") for entry in spec.deck.get("inputs", ())}}
    for slide_id, pointer, key, text in _document_leaves(spec):
        noun = ID_KEYS.get(key)
        if noun and text not in known[noun]:
            yield Finding(rule="A-07", level="fail", slide=slide_id, pointer=pointer,
                          message="%s %r names no %s" % (key, text, noun),
                          fix="Add the %s %s, or use the id of an existing one." % (noun, text))


def _derived_with_no_inputs(spec: Spec) -> Iterator[Finding]:
    """Every point of a derived source whose derived_from is missing or empty, so its grade and its labels would miss
    the numbers it is built on (check.py 459-460). An estimate whose calc names no data point rests on its assumptions
    alone, so it has none to list."""
    for index, point in enumerate(spec.points.values()):
        source = spec.sources.get(point["source_id"]) or {}
        assumed = point.get("estimate") and not ids_in(point.get("calc", ""), spec.points)
        if source.get("kind") == "derived" and not point.get("derived_from") and not assumed:
            yield Finding(rule="A-07", level="fail", slide=None, pointer="/data_points/%d/derived_from" % index,
                          message="%s is derived but lists no inputs" % point["id"],
                          fix="List in derived_from the id of every data point it is built on.")


@rule("A-07", "fail", "storyline", ALL_MODES)
def refs_resolve(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """Every data_ref, every {token} outside titles and every source_id, input_id and derived_from id resolves, a
    derived point lists its inputs in derived_from unless it is an estimate built on assumptions alone, and no text of
    the deck, of a slide outside its title or of a data point's label or basis holds a brace outside its tokens
    (check.py 451-475)."""
    yield from _unresolved_text_refs(spec)
    yield from _unresolved_ids(spec)
    yield from _derived_with_no_inputs(spec)


def _form(title: str) -> str:
    return next((name for name, pattern in TITLE_FORMS if pattern.search(title)),
                "one clause" if "," not in title else "other")


@rule("A-09", "warn", "storyline", ALL_MODES)
def title_shapes_vary(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """With 8 or more content titles, no shape takes more than a quarter of them (", so" a tenth), and no three
    in a row share one (check.py 155-172)."""
    titled = [(i, slide) for i, slide in enumerate(spec.slides) if slide.get("role") == "content"]
    if len(titled) < MIN_TITLES_FOR_SHAPES:
        return
    forms = [_form(slide.get("title", "")) for _, slide in titled]
    for form, n in Counter(forms).items():
        limit = SO_SHARE_LIMIT if form == ", so" else FORM_SHARE_LIMIT
        if form not in PLAIN_FORMS and n / len(forms) > limit:
            yield Finding(rule="A-09", level="warn", slide=None, pointer="/slides",
                          message="%d of %d titles use the '%s' form; reference decks write 55%% of titles as one "
                                  "clause, 13%% with a colon and under 6%% each with a dash, ', and' or ', but'"
                                  % (n, len(forms), form),
                          fix="Vary the sentence shape of some of these titles.")
    for k in range(2, len(forms)):
        if forms[k] == forms[k - 1] == forms[k - 2] and forms[k] not in PLAIN_FORMS:
            index, slide = titled[k]
            yield _at("A-09", "warn", index, slide, "title", "three titles in a row use the '%s' form" % forms[k],
                      "Give one of the three titles another sentence shape.")


def _shown_chars(slide: Mapping, spec: Spec) -> int:
    """Characters a reader sees: the title with its tokens rendered, the body's text, the source and footnotes."""
    texts = [_shown(slide.get("title", ""), spec), _shown(slide.get("source", ""), spec)]
    texts += [_shown(note, spec) for note in slide.get("footnotes", ())]
    texts += _body_shown(slide.get("body"), spec)
    return sum(len(text) for text in texts)


@rule("A-12", "warn", "storyline", ALL_MODES)
def slide_density(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A filled content or backup slide shows at least 300 characters when its body, or one of its slots, is an
    exhibit, or 450 otherwise, and at most 1,300, counting every slot. A slide whose body, or every slot, is a band is
    a statement slide and is skipped; a slotted body with no slots is measured like any body that is not an exhibit
    (check.py 388-397)."""
    for index, slide in _titled(spec):
        body = slide.get("body")
        kinds = [part.get("kind") for part in component_bodies(body)]
        statement = bool(kinds) and all(kind in STATEMENT_KINDS for kind in kinds)
        if slide.get("status") != "filled" or not isinstance(body, Mapping) or statement:
            continue
        chars = _shown_chars(slide, spec)
        low = THIN_EXHIBIT if any(kind in EXHIBIT_KINDS for kind in kinds) else THIN_OTHER
        if chars < low:
            yield _at("A-12", "warn", index, slide, "",
                      "the slide shows about %d characters, under the %d it needs to read as finished; reference "
                      "slides run 670 to 1,110" % (chars, low),
                      "Add what the reader needs to follow the point: fuller body text, a footnote or the source.")
        elif chars > CROWDED:
            yield _at("A-12", "warn", index, slide, "",
                      "the slide shows about %d characters; above %d it reads as crowded" % (chars, CROWDED),
                      "Shorten the claims and the texts beside them, or merge claims." if "issue_tree" in kinds else
                      "Cut the text, or split the slide in two.")


@rule("B-04", "fail", "storyline", STORY_MODES)
def exec_rows_cover_sections(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """Every section has exactly one exec row whose section names it, and no exec row names a missing section
    (check.py 319-333)."""
    sections = spec.deck.get("sections", ())
    rows = (spec.deck.get("storyline") or {}).get("exec_rows", ())
    known = {section["id"] for section in sections}
    for k, row in enumerate(rows):
        if "section" in row and row["section"] not in known:
            yield Finding(rule="B-04", level="fail", slide=None, pointer="/storyline/exec_rows/%d/section" % k,
                          message="exec row %r names section %r, which does not exist" % (row["label"],
                                                                                         row["section"]),
                          fix="Point the row at an existing section id, or add the section.")
    for index, section in enumerate(sections):
        count = sum(1 for row in rows if row.get("section") == section["id"])
        if count != 1:
            yield Finding(rule="B-04", level="fail", slide=None, pointer="/sections/%d" % index,
                          message="section %s has %d exec rows; it needs exactly one" % (section["id"], count),
                          fix="Give the section one exec row whose section is %s." % section["id"])


@rule("U-T1", "fail", "title", ALL_MODES)
def title_length(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A content or backup title has 8 to 20 words, counted in the text drawn with its tokens rendered, and does not
    end with a period as written, so a unit that ends in a period does not count as one."""
    low, high = TITLE_WORDS
    for index, slide in _titled(spec):
        words = len(paragraph_text(_shown(slide.get("title", ""), spec)).split())
        if not low <= words <= high:
            yield _at("U-T1", "fail", index, slide, "title",
                      "the title has %d words; a title has %d to %d" % (words, low, high),
                      "Write the slide's point as one sentence of %d to %d words." % (low, high))
        if slide.get("title", "").rstrip().endswith("."):
            yield _at("U-T1", "fail", index, slide, "title", "the title ends with a period",
                      "Drop the period at the end of the title.")


@rule("U-T2", "fail", "title", ALL_MODES)
def title_fits(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A content or backup title takes at most 2 lines at 25 pt bold in 12.11 in, with no one-word last line,
    measured on the text drawn with its tokens rendered."""
    for index, slide in _titled(spec):
        problem = _fit_problem(paragraph_text(_shown(slide.get("title", ""), spec)))
        if problem:
            yield _at("U-T2", "fail", index, slide, "title", "the title " + problem,
                      "Cut or reword the title so it takes at most two lines and its last line holds two words or "
                      "more.")


@rule("U-T3", "fail", "title", STORY_MODES)
def exec_summary_title_fits(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """In every mode but quick storyline.answer is set, and "Executive summary: " + answer passes the U-T2 test, because
    the executive summary slide is generated with exactly that title. It is measured as the one run the slide draws."""
    answer = (spec.deck.get("storyline") or {}).get("answer", "")
    if not answer.strip():
        yield Finding(rule="U-T3", level="fail", slide=None, pointer="/storyline/answer",
                      message="storyline.answer is not set; it is the title of the executive summary",
                      fix="Write the deck's answer as one sentence in storyline.answer.")
        return
    problem = _fit_problem(run_text(EXEC_TITLE_PREFIX + _shown(answer, spec)))
    if problem:
        yield Finding(rule="U-T3", level="fail", slide=None, pointer="/storyline/answer",
                      message="the executive summary title %r %s" % (EXEC_TITLE_PREFIX + answer, problem),
                      fix="Shorten storyline.answer so the executive summary title fits.")


@rule("U-P1", "fail", "text", ALL_MODES)
def no_long_dashes(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """No string of the spec, object keys included, holds an en dash or an em dash. A key is reported at the object
    that holds it."""
    for slide_id, pointer, _, text in _document_leaves(spec):
        found = [name for dash, name in DASH_NAMES if dash in text]
        if found:
            yield Finding(rule="U-P1", level="fail", slide=slide_id, pointer=pointer,
                          message="the text holds %s" % " and ".join(found),
                          fix="Replace each dash with a comma, a colon, a semicolon or parentheses; in an excerpt, "
                              "with a plain hyphen, which still matches the dash in the source.")
    for slide_id, base, node in _document_parts(spec):
        for pointer, key in _keys(node, base):
            found = [name for dash, name in DASH_NAMES if dash in key]
            if found:
                yield Finding(rule="U-P1", level="fail", slide=slide_id, pointer=pointer,
                              message="a key of this object holds %s" % " and ".join(found),
                              fix="Rename the key with a plain hyphen in place of each dash.")


@rule("U-P2", "fail", "text", ALL_MODES)
def no_placeholders_when_filled(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """On a filled deck, no string of the spec holds [Insert."""
    if not filled_deck(spec):
        return
    for slide_id, pointer, _, text in _document_leaves(spec):
        if PLACEHOLDER in text:
            yield Finding(rule="U-P2", level="fail", slide=slide_id, pointer=pointer,
                          message="the filled deck still holds the placeholder %r" % text,
                          fix="Replace the [Insert ...] text with the real content.")


@rule("U-P3", "fail", "text", ALL_MODES)
def content_slides_have_a_source(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """Every content slide has a source line."""
    for index, slide in enumerate(spec.slides):
        if slide.get("role") == "content" and not slide.get("source", "").strip():
            yield _at("U-P3", "fail", index, slide, "source", "the content slide has no source line",
                      "Add a source line, such as Source: followed by the case name.")
