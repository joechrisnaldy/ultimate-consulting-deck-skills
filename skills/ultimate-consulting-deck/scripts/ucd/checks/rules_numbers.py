# Derived from hire-your-mck, (c) 2026 Brian Lee, MIT licence (see LICENSE).
"""Number rules. Stdlib only.

V-01, V-02, B-08 and D5 are ported from hire-your-mck's check.py, with this spec's field names. V-01 and V-02 skip
estimates and points with a derived source, whose values come from calc (B-08). D5 owns typed numerals: every
numeral typed in prose, once its {tokens} are removed, is a label literal, sits inside an occurrence of a whole
register or section name, or of a name in meta.names, that holds a numeral, or sits inside a literal its slide declares.
U-N1 to U-N4 are this skill's own rules.

U-N2 re-finds each excerpt in the text extracted from its source's own input, the case, the user's own text or a web
page saved as a file, after normalise() on both sides; an excerpt that begins or ends inside a number of that text is
not found.
Each input is judged on its own text. A point grades down (not_refound) only when its input has text that is not
blank and the excerpt is not in it. An input a source names that has no such text (no text_path, not in the index,
or only whitespace) gets one warning to run extract.py, and its points keep their grade. When no input has text at
all, one warning at /inputs replaces these and nothing grades down. With no index (extracted is None) that single
warning comes only when no input names a text_path; otherwise the rule says nothing. A source with no input_id, such
as figures the user gave in chat or a web page nobody saved, has no text to re-find in, and an excerpt read off an
image is exempt. A case source with no input_id gets one warning when the case was extracted, because the field was
most likely forgotten.
"""
import math
import re
from collections import Counter
from typing import Any, Iterator, Mapping

from ucd.checks.core import CheckContext, Finding, rule
from ucd.checks.rules_storyline import ALL_MODES, CODE_KEYS
from ucd.extract.text import ExtractIndex
from ucd.spec.formula import added_ids, calc_loops, calc_value, computed_values, ids_in, typed_numbers
from ucd.spec.load import Spec
from ucd.spec.numbers import NAMED_REGISTERS, NUMERAL_CURRENCIES, SCALED, TOKEN_RE, Numeral, excerpt_doubt, \
    format_value, is_name, label_literals, listed_names, name_literals, normalise, numerals, quantities, \
    rounding_error, shown_places, unit_scale, value_in_excerpt
from ucd.spec.registers import REGISTER_LISTS

# V-02 (check.py 797-808, 840-848): the signs, codes and words that name each currency in an excerpt
CURRENCY_NAMES = {
    "$": re.compile(r"\$|\bUSD\b|\bdollars?\b"),
    "€": re.compile(r"€|\bEUR\b|\beuros?\b"),
    "£": re.compile(r"£|\bGBP\b|\bpounds?\b"),
    "¥": re.compile(r"¥|\bJPY\b|\byen\b|\bCNY\b|\bRMB\b|\byuan\b"),
    "₩": re.compile(r"₩|\bKRW\b|\bwon\b"),
    "INR": re.compile("\u20b9" r"|\bINR\b|\bRs\b|\brupees?\b"),
    "IDR": re.compile(r"\bIDR\b|\bRp\b|\brupiahs?\b"),
    "THB": re.compile("\u0e3f" r"|\bTHB\b|\bbaht\b"),
    "CHF": re.compile(r"\bCHF\b|\bfrancs?\b"),
    **{code: re.compile(r"\b%s\b" % code) for code in ("SGD", "HKD", "AUD", "CAD")},
}
# V-01: the fix for a point with no excerpt, quoted from case or user text or from the web; the last part only when its
# source may hold pictures, as a web page or an input may
COPY_EXCERPT = "Copy the sentence the value comes from into excerpt."
COPY_WEB_EXCERPT = "Copy the sentence or table cell the value comes from into excerpt."
READ_OFF_IMAGE = " For a number read from a picture, set excerpt_from to image and name the exhibit in locator."
# V-01: a label that names a profit and no loss or fall, so a figure written as a negative may be the wrong sign. A cost
# or a tax is no profit, and statements print one in brackets, but what is left before or after tax is
PROFIT_LABEL = re.compile(
    r"(?i)(?!.*\b(?:loss|losses|fall|drop|decline|decrease|reduction|cut|shortfall|deficit|outflow|negative|lower)\b)"
    r"(?!(?:costs?|tax(?:es)?)\b)(?!(?:(?!\b(?:before|after)\b).)*\bincome tax(?:es)?\b)"
    r".*\b(?:income|profits?|earnings|margin|ebitd?a?|cash flow|growth|change(?! management)|return)\b")
YEAR_IN_TEXT = re.compile(r"(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])")
YEAR_RANGE = re.compile(r"(?<![0-9])((?:19|20)[0-9]{2}) ?- ?((?:19|20)[0-9]{2})(?![0-9])")  # normalised text
MAX_RANGE_YEARS = 30

# B-08 (check.py 537-551): how far a calc may land from the value. For a small value it is half a unit of the last
# decimal the slide shows, and never more than CALC_TOLERANCE
CALC_TOLERANCE = 0.011
CALC_RELATIVE = 0.01
# a unit of money or of a scale; where unit_scale splits none, as in US$ million, the script does not know the unit
SCALED_SOMEHOW = re.compile("[" + NUMERAL_CURRENCIES + "]|(?i:thousand|million|billion)")
CONVERTS = re.compile("[*/×÷]")  # a calc that multiplies or divides may turn one unit into another
CALC_DIGITS = "%.12g"  # a result is compared in these digits, so 3.8499999999999996 prints as 3.85 does
ESTIMATE_FIELDS = {
    "calc": "Write calc from the ids of the data points the estimate is built from, so the workbook shows a live "
            "formula.",
    "assumptions": "List the assumptions the estimate rests on.",
    "basis": "Write the basis the slide shows with the estimate: how it was built and from what.",
}

# D5: the prose outside the slides, and in each slide outside its body; * stands for every item of a list
DECK_PROSE = (
    "meta/title", "meta/kicker", "meta/footer",
    "storyline/answer", "storyline/governing_thought", "storyline/questions/*/text", "storyline/exec_rows/*/label",
    "storyline/exec_rows/*/text", "storyline/next_steps/*",
    "sections/*/title",
    "registers/options/*/name", "registers/risks/*/name", "registers/risks/*/evidence", "registers/risks/*/note",
    "registers/risks/*/further_actions/*", "registers/levers/*/name", "registers/levers/*/items/*/name",
    "registers/levers/*/items/*/desc", "registers/branches/*/claim", "registers/branches/*/cut",
    "registers/branches/*/leaves/*/claim", "registers/branches/*/leaves/*/test",
    "registers/branches/*/leaves/*/finding",
)
SLIDE_PROSE = ("title", "source", "footnotes/*", "notes")
POINT_PROSE = ("label", "basis", "assumptions/*")  # in each data point; a slide's notes print them
NOT_BODY_PROSE = CODE_KEYS | frozenset(REGISTER_LISTS) | {"data_ref"}
# a phrase is no part of a longer number: 3M is not in "$11.3M" or "$3M", nor Switch 2 in "Switch 2.5" or "Switch 2
# million". A phrase that starts with a letter may follow a number and a comma, as PS5 does in "2024,PS5"
WHOLE_PHRASE = (r"(?<![A-Za-z0-9])(?<![0-9][.,](?=[0-9]))(?<![" + NUMERAL_CURRENCIES + r"](?=[0-9]))%s(?![A-Za-z0-9])"
                r"(?!(?<=[0-9])(?:\.[0-9]|,[0-9]{3}(?![0-9])|" + SCALED.replace("%", "%%") + "))")
# what D5 puts where it removes a token, a name or a declared literal: not a space, letter or digit, and nothing
# normalise() folds or drops, so "Phase {token} 3" never reads as the label "Phase 3"
REMOVED = " # "
# D5: a scale word or a percent straight after a {token}, and a unit that counts from a total, as in "of 48 plants"
TOKEN_SCALED = re.compile(TOKEN_RE.pattern + SCALED)
OUT_OF_UNIT = re.compile(r"(?i:out )?(?i:of) ")
LIST_NAME = "List a name that holds a number, such as Switch 2, in meta.names."
KEEP_NAMES = ('Keep names such as Switch 2 or PS5 here, with their capital letter, and write a quantity as a {token} '
              'of a data point. For a real name that reads as a quantity, such as 3M or Industry 4.0, write '
              '{"text": "3M", "why": "Company name"}.')

# U-N1
PERCENT_RANGE = (-100, 1000)
LARGE_PERCENT = "large_percent"
# V-01: the source kinds whose points need an excerpt unless a calc or derived_from gives their value
OWN_KINDS = ("case", "user_provided")
# U-N3
MAX_LITERALS = 2
QUANTITY_IN_NAME = ('Write it as a {token} of a data point, which a name may hold. If it is part of a real name, such '
                    'as Tier 1, add "Tier 1" to meta.names; for one that reads as a quantity, such as Industry 4.0, '
                    'add {"text": "Industry 4.0", "why": "Programme name"}.')


def _finding(rule_id: str, level: str, pointer: str, message: str, fix: str, slide: str | None = None) -> Finding:
    return Finding(rule=rule_id, level=level, slide=slide, pointer=pointer, message=message, fix=fix)


def _points(spec: Spec) -> Iterator[tuple[str, Mapping, Mapping]]:
    """(pointer, point, its source or {}) for every data point, in document order."""
    for k, point in enumerate(spec.points.values()):
        yield "/data_points/%d" % k, point, spec.sources.get(point["source_id"]) or {}


def _quoted(point: Mapping, source: Mapping) -> bool:
    """True for a point whose value is read from a source: not an estimate and not from a derived source."""
    return not point.get("estimate") and source.get("kind") != "derived"


def _shown(point: Mapping) -> str:
    return format_value(point["value"], point["unit"], point.get("decimals"))


def _off_image(point: Mapping) -> bool:
    """True for a point read off a picture that its locator names."""
    return point.get("excerpt_from") == "image" and bool(point.get("locator", "").strip())


def _doubts(pointer: str, point: Mapping) -> Iterator[Finding]:
    """A warning when the figure that matched the value may be another number."""
    doubt = excerpt_doubt(point["value"], point["unit"], point["excerpt"])
    if doubt == "percent":
        yield _finding("V-01", "warn", pointer + "/unit",
                       "the excerpt of %s gives its figure as a percentage, but it is in %s"
                       % (point["id"], point["unit"] or "no unit"),
                       "Check that the excerpt states this number and not a rate, and quote the passage that does.")
    elif doubt == "negative" and PROFIT_LABEL.match(point["label"]):
        yield _finding("V-01", "warn", pointer + "/value",
                       "the excerpt of %s writes its figure as a negative, but it shows %s" % (point["id"],
                                                                                              _shown(point)),
                       "Store a loss or a fall as a negative value, or name it as one in the label.")


def _rounded_by_default(pointer: str, point: Mapping, source: Mapping) -> Iterator[Finding]:
    """A warning when no decimals are set and the one the slide shows by default loses a digit the source prints, or
    more than 1% of a number that was worked out."""
    lost = rounding_error(point["value"], point.get("decimals"))
    allowed = 0 if _quoted(point, source) else abs(point["value"]) * CALC_RELATIVE
    if point.get("decimals") is None and lost > allowed:
        yield _finding("V-01", "warn", pointer + "/decimals",
                       "%s is %.12g, but with no decimals the slide shows %s" % (point["id"], point["value"],
                                                                                _shown(point)),
                       "Set decimals, 0 to 3, to the number of digits the slide should show after the point.")


def _needs_excerpt(point: Mapping, source: Mapping) -> bool:
    """True for a point quoted from case or user text whose value no calc or derived_from gives."""
    return source.get("kind") in OWN_KINDS and not _filled(point.get("calc")) and not point.get("derived_from")


@rule("V-01", "fail", "numbers", ALL_MODES)
def value_in_its_excerpt(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """The value of a point read from a source is in its excerpt. A web point has an excerpt, and so does a point
    quoted from case or user text, unless calc or derived_from gives its value; a point read off a picture its locator
    names needs none. An excerpt with no figure at all gets a warning, because a case may write a number as a word
    (check.py 758-796, 819-839), and so does a figure that may be another number, and a value the slide would round
    only because no decimals are set."""
    for pointer, point, source in _points(spec):
        yield from _rounded_by_default(pointer, point, source)
        if not _quoted(point, source):
            continue
        excerpt = point.get("excerpt", "")
        if not excerpt.strip():
            if _off_image(point):
                continue
            if source.get("kind") == "web":
                yield _finding("V-01", "fail", pointer + "/excerpt",
                               "%s is from the web but has no excerpt" % point["id"], COPY_WEB_EXCERPT + READ_OFF_IMAGE)
            elif _needs_excerpt(point, source):
                yield _finding("V-01", "fail", pointer + "/excerpt",
                               "%s has no excerpt, so its value cannot be checked against the passage it comes from"
                               % point["id"],
                               COPY_EXCERPT + (READ_OFF_IMAGE if source.get("input_id") else ""))
            continue
        found = value_in_excerpt(point["value"], point["unit"], excerpt)
        if found is False:
            yield _finding("V-01", "fail", pointer + "/value",
                           "%s = %s is not in its excerpt %r" % (point["id"], _shown(point), excerpt[:70]),
                           "Fix the value, quote the passage that holds it, or make it a derived number with calc.")
        elif found is None:
            yield _finding("V-01", "warn", pointer + "/excerpt",
                           "the excerpt of %s holds no figure to check %s against" % (point["id"], _shown(point)),
                           "Quote the passage that writes the number in digits, or check the value by hand.")
        else:
            yield from _doubts(pointer, point)


def _foreign_currency(unit: str, excerpt: str) -> str | None:
    """The sign of another currency the excerpt states money in, when the unit's own currency is not named."""
    own = CURRENCY_NAMES.get(unit[:1])
    if own is None or own.search(excerpt):
        return None
    return next((sign for sign, pattern in CURRENCY_NAMES.items() if pattern.search(excerpt)), None)


def _named_years(text: str) -> set[str]:
    """The years a text names; a range such as 2022-2026 names every year in it."""
    folded = normalise(text)
    named = set(YEAR_IN_TEXT.findall(folded))
    for first, last in YEAR_RANGE.findall(folded):
        if int(first) < int(last) <= int(first) + MAX_RANGE_YEARS:
            named |= {str(year) for year in range(int(first), int(last) + 1)}
    return named


@rule("V-02", "warn", "numbers", ALL_MODES)
def excerpt_matches_currency_and_period(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """The excerpt states money in the unit's currency, and when the excerpt or locator names years, the period's
    year is among them (check.py 797-808, 840-848)."""
    for pointer, point, source in _points(spec):
        excerpt = point.get("excerpt", "")
        if not _quoted(point, source) or not excerpt.strip():
            continue
        other = _foreign_currency(point["unit"], excerpt)
        if other:
            yield _finding("V-02", "warn", pointer + "/unit",
                           "%s is in %s but its excerpt states money in %s" % (point["id"], point["unit"], other),
                           "Convert it as a derived number: calc, with the rate and its date in assumptions.")
        years = set(YEAR_IN_TEXT.findall(point.get("period", "")))
        named = _named_years(excerpt + " " + point.get("locator", ""))
        if years and named and not years & named:
            yield _finding("V-02", "warn", pointer + "/period",
                           "the period %r of %s is in neither its excerpt nor its locator, which name %s"
                           % (point["period"], point["id"], ", ".join(sorted(named))),
                           "Check the value is for that period, and quote the passage that gives it.")


def _filled(value: Any) -> bool:
    """True for a string that is not blank, or a list holding one."""
    if isinstance(value, str):
        return bool(value.strip())
    return isinstance(value, (list, tuple)) and any(isinstance(item, str) and item.strip() for item in value)


def _unlisted_inputs(pointer: str, point: Mapping, spec: Spec) -> Iterator[Finding]:
    """A finding when derived_from leaves out a data point the calc names. The grade, the notes and the labels follow
    derived_from, so they would miss that point. A calc that names its own point is a loop."""
    listed = {point["id"], *(point.get("derived_from") or ())}
    missing = [dp_id for dp_id in ids_in(point["calc"], spec.points) if dp_id not in listed]
    if missing:
        yield _finding("B-08", "fail", pointer + "/derived_from",
                       "the calc %r of %s names %s, which derived_from does not list" % (point["calc"], point["id"],
                                                                                        ", ".join(missing)),
                       "Add %s to derived_from, so the number's grade and labels follow every number it is built on."
                       % ", ".join(missing))


def _loop_problem(pointer: str, point: Mapping, loop: tuple[str, ...]) -> Finding:
    return _finding("B-08", "fail", pointer + "/calc",
                    "the calc %r of %s is built on its own result: %s" % (point["calc"], point["id"],
                                                                         " -> ".join(loop + loop[:1])),
                    "Give one of these points the value its source states, with no calc, so the workbook has a number "
                    "to start from.")


def _calc_problems(pointer: str, point: Mapping, values: Mapping[str, float]) -> Iterator[Finding]:
    try:
        got = float(calc_value(point["calc"], values))  # an integer too large for a float raises OverflowError
    except (ValueError, ArithmeticError) as exc:
        yield _finding("B-08", "fail", pointer + "/calc",
                       "the calc %r of %s cannot be evaluated: %s" % (point["calc"], point["id"], exc),
                       "Write calc with data point ids, numbers and + - * / only, with spaces around a minus.")
        return
    if not math.isfinite(got):
        yield _finding("B-08", "fail", pointer + "/calc",
                       "the calc %r of %s does not give a finite number" % (point["calc"], point["id"]),
                       "Rewrite the calc with numbers of a normal size, so the workbook's formula gives a number.")
        return
    half_unit = 0.5 * 10.0 ** -shown_places(point["value"], point.get("decimals"))
    if abs(got - point["value"]) > max(min(CALC_TOLERANCE, half_unit), abs(point["value"]) * CALC_RELATIVE):
        yield _finding("B-08", "fail", pointer + "/calc",
                       "the calc %r of %s gives %.4g, but its value is %g" % (point["calc"], point["id"], got,
                                                                             point["value"]),
                       "Correct the calc or the value, so the workbook's formula gives the number the slide shows. "
                       "The workbook builds a calc on the unrounded results of the calcs it names, so store such a "
                       "value unrounded and let decimals round it on the slide.")
        return
    # the workbook's cell takes its decimals from the stored value, as the slide does
    in_workbook = format_value(float(CALC_DIGITS % got), point["unit"],
                               shown_places(point["value"], point.get("decimals")))
    if in_workbook != _shown(point):
        yield _finding("B-08", "warn", pointer + "/calc",
                       "the slide shows %s for %s, but the workbook's formula %r shows %s"
                       % (_shown(point), point["id"], point["calc"], in_workbook),
                       "Store the result of the calc unrounded in value, and let decimals round it on the slide.")


def _worked_out_problems(pointer: str, point: Mapping, source: Mapping) -> Iterator[Finding]:
    """A finding for a number that is worked out, and no estimate, when its source is not derived, so its slide would
    show no Team calculation note and the workbook would grade it as quoted; and when it has inputs but no calc."""
    has_calc = _filled(point.get("calc"))
    if point.get("estimate") or not (has_calc or point.get("derived_from")):
        return
    if source and source.get("kind") != "derived":
        yield _finding("B-08", "fail", pointer + "/source_id",
                       "%s is worked out from other points, but its source %s is of kind %s"
                       % (point["id"], point["source_id"], source.get("kind")),
                       "Name a source of kind derived. If the source prints this number itself, quote it in excerpt "
                       "and take out calc and derived_from.")
    elif source and not has_calc:
        yield _finding("B-08", "warn", pointer + "/calc",
                       "%s has no calc, so nothing checks its value %s" % (point["id"], _shown(point)),
                       "Write a calc. It has no powers, so work out a yearly growth rate by hand, check it, and tell "
                       "the user that no script did.")


def _calc_terms(pointer: str, point: Mapping, spec: Spec) -> Iterator[Finding]:
    """A warning when a calc that is no estimate types a number that is not whole, such as a rate, and when a calc
    adds or subtracts points whose units differ in currency or in scale, or gives a plain sum of them another unit. A
    result whose unit names neither, such as x, tells the script nothing, nor does a unit it cannot split."""
    calc = point["calc"]
    typed = [number for number in typed_numbers(calc, spec.points) if not float(number).is_integer()]
    if typed and not point.get("estimate"):
        yield _finding("B-08", "warn", pointer + "/calc",
                       "the calc %r of %s types %s, which has no source" % (calc, point["id"], ", ".join(typed)),
                       "Make it a data point and name that in the calc: quote a rate the source states, and mark one "
                       "you assume as an estimate with its assumptions. Write a unit conversion as a division, such as "
                       "/ 100.")
    result = unit_scale(point["unit"])
    plain = any(result) and not CONVERTS.search(calc)
    for ids in added_ids(calc, spec.points):
        units = [spec.points[dp_id]["unit"] for dp_id in ids]
        scales = {unit_scale(unit) for unit in units}
        known = all(any(unit_scale(unit)) or not SCALED_SOMEHOW.search(unit) for unit in units)
        if plain and known and len(scales) == 1 and result not in scales:
            yield _finding("B-08", "warn", pointer + "/unit",
                           "the calc %r of %s adds or subtracts numbers in %s, but its result is in %s"
                           % (calc, point["id"], units[0] or "no unit", point["unit"]),
                           "Give the result the unit of the numbers it adds, or change the scale in the calc, as in "
                           "(a - b) / 1000.")
        if len(scales) > 1:
            yield _finding("B-08", "warn", pointer + "/calc",
                           "the calc %r of %s adds or subtracts numbers in %s" % (calc, point["id"], " and ".join(
                               "%s (%s)" % (spec.points[dp_id]["unit"] or "no unit", dp_id) for dp_id in ids)),
                           "Turn each into the same currency and scale first, as a data point of its own.")


@rule("B-08", "fail", "numbers", ALL_MODES)
def calcs_recompute(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A calc recomputes its point's value within 1%, or within half a unit of the last decimal shown (at most 0.011),
    worked out as the workbook does, on the computed values of the points it names; it names no point derived_from
    leaves out and is never built on its own result, which each loop of calcs is reported for once; and an estimate
    carries calc, assumptions and a basis (check.py 537-551). A number worked out from others names a derived source.
    It warns when the slide and the workbook would print different numbers, when nothing checks a worked-out number,
    and on a calc that types a rate or adds two units."""
    values, loops = computed_values(spec.points), calc_loops(spec.points)
    reported: set[frozenset[str]] = set()
    for pointer, point, source in _points(spec):
        yield from _worked_out_problems(pointer, point, source)
        if _filled(point.get("calc")):
            yield from _unlisted_inputs(pointer, point, spec)
            yield from _calc_terms(pointer, point, spec)
            loop = loops.get(point["id"])
            if loop is None:
                yield from _calc_problems(pointer, point, values)
            elif frozenset(loop) not in reported:
                reported.add(frozenset(loop))
                yield _loop_problem(pointer, point, loop)
        if point.get("estimate"):
            for name, fix in ESTIMATE_FIELDS.items():
                if not _filled(point.get(name)):
                    yield _finding("B-08", "fail", "%s/%s" % (pointer, name),
                                   "%s is an estimate with no %s" % (point["id"], name), fix)


def _prose_at(node: Any, parts: list, pointer: str) -> Iterator[tuple[str, str]]:
    """(pointer, text) for every string at the path parts below node; * stands for every item of a list."""
    if not parts:
        if isinstance(node, str):
            yield pointer, node
        return
    head, rest = parts[0], parts[1:]
    if head == "*":
        if isinstance(node, (list, tuple)):
            for index, item in enumerate(node):
                yield from _prose_at(item, rest, "%s/%d" % (pointer, index))
    elif isinstance(node, Mapping) and head in node:
        yield from _prose_at(node[head], rest, "%s/%s" % (pointer, head))


def _body_prose(node: Any, pointer: str) -> Iterator[tuple[str, str]]:
    """(pointer, text) for every string of a body, leaving out codes, register ids and data_ref values."""
    if isinstance(node, str):
        yield pointer, node
    elif isinstance(node, Mapping):
        for key, value in node.items():
            if key not in NOT_BODY_PROSE:
                yield from _body_prose(value, "%s/%s" % (pointer, key))
    elif isinstance(node, (list, tuple)):
        for index, item in enumerate(node):
            yield from _body_prose(item, "%s/%d" % (pointer, index))


def _prose(spec: Spec) -> Iterator[tuple[int | None, str, str]]:
    """(slide index or None, pointer, text) for every string of prose: the deck's, then each slide's title, source
    line, footnotes, notes and body. Ids, codes, data points, sources, qa and literals are not prose."""
    for path in DECK_PROSE:
        for pointer, text in _prose_at(spec.deck, path.split("/"), ""):
            yield None, pointer, text
    for index, slide in enumerate(spec.slides):
        base = "/slides/%d" % index
        for path in SLIDE_PROSE:
            for pointer, text in _prose_at(slide, path.split("/"), base):
                yield index, pointer, text
        for pointer, text in _body_prose(slide.get("body"), base + "/body"):
            yield index, pointer, text


def without(text: str, phrases: frozenset[str]) -> str:
    """The normalised text with its {tokens} and each occurrence of a phrase replaced by REMOVED."""
    clean = normalise(TOKEN_RE.sub(REMOVED, text))
    for phrase in sorted(sorted(phrases), key=len, reverse=True):  # one order in every run
        clean = re.sub(WHOLE_PHRASE % re.escape(phrase), REMOVED, clean)
    return clean


def _typed(text: str, phrases: frozenset[str]) -> list[str]:
    """The numerals typed in text, its {tokens} removed, that are neither label literals nor inside an occurrence
    of one of the normalised phrases. A removed token or phrase leaves REMOVED behind, so the words on either side
    of it never join into a label."""
    clean = without(text, phrases)
    labels = Counter(label_literals(clean))
    typed = []
    for numeral in numerals(clean):
        if labels[numeral.text]:
            labels[numeral.text] -= 1
        else:
            typed.append(numeral.text)
    return typed


def phrases(texts: Any) -> frozenset[str]:
    return frozenset(normalise(text) for text in texts if isinstance(text, str) and text.strip())


def _scaled_twice(spec: Spec, pointer: str, text: str, slide_id: str | None) -> Iterator[Finding]:
    """A finding for each {token} of text that a scale word or a percent follows: a fail when the token prints one
    already, as in "$3.2M million", and a warning when it prints none."""
    folded = normalise(text)
    after = {}
    for match in TOKEN_SCALED.finditer(folded):
        after.setdefault(match.group(1), []).append(match.group(0))
    for dp_id, written in after.items():
        point = spec.points.get(dp_id)
        if point is None:  # A-07 finds it
            continue
        unit = point["unit"]
        doubled = bool(unit_scale(unit)[1]) or re.match(SCALED, " " + unit) is not None
        quoted = ", ".join("'%s'" % part for part in written)
        yield _finding("D5", "fail" if doubled else "warn", pointer,
                       "the text writes %s, but the token %sprints %s" % (quoted, "already " if doubled else "",
                                                                         _shown(point)),
                       "Leave out the word after the token." if doubled else
                       "Put the scale into the data point's unit, so the slide and the workbook show the same number.",
                       slide_id)


def _units_out_of_nothing(spec: Spec) -> Iterator[Finding]:
    """A warning for a unit that counts from a total, such as "of 48 plants", when the excerpt does not hold it, or
    when no data point holds it, for a number that has no excerpt. One read off a picture has nothing to look in."""
    def plain(numeral: Numeral) -> str:
        return numeral.text.replace(",", "")  # 1,200 and 1200 are one number
    values = {point["value"] for point in spec.points.values()}
    for pointer, point, _ in _points(spec):
        if not OUT_OF_UNIT.match(point["unit"]) or _off_image(point):
            continue
        excerpt, typed = point.get("excerpt", ""), numerals(point["unit"])
        held = {plain(numeral) for numeral in numerals(excerpt)}
        missing = [n.text for n in typed if (plain(n) not in held if excerpt.strip() else n.value not in values)]
        if missing:
            yield _finding("D5", "warn", pointer + "/unit",
                           "the unit %r of %s types %s, which %s"
                           % (point["unit"], point["id"], ", ".join(missing),
                              "its excerpt does not hold" if excerpt.strip() else "no data point holds"),
                           "Quote a passage that gives this number too, or make it a data point of its own.")


@rule("D5", "fail", "numbers", ALL_MODES)
def prose_numbers_are_tokens(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """Every numeral typed in prose, titles included, once its {tokens} are removed, is a label literal, sits inside
    an occurrence of a whole name from name_literals, or sits inside a literal its slide declares (check.py
    497-536). A quantity is never a label literal, and a question's text is prose, not a name. No scale word follows a
    {token}, whose unit prints the scale, in a data point's label, basis or assumptions either, and a unit such as "of
    48 plants" holds only a number its excerpt holds."""
    names = phrases(name_literals(spec))
    declared = [phrases(literal.get("text") for literal in slide.get("literals", ())) for slide in spec.slides]
    yield from _units_out_of_nothing(spec)
    for base, point, _ in _points(spec):
        for path in POINT_PROSE:
            for pointer, text in _prose_at(point, path.split("/"), base):
                yield from _scaled_twice(spec, pointer, text, None)
    for index, pointer, text in _prose(spec):
        yield from _scaled_twice(spec, pointer, text, spec.slides[index].get("id") if index is not None else None)
        typed = _typed(text, names | (declared[index] if index is not None else frozenset()))
        if not typed:
            continue
        message = ("the text types %s, which is neither a {token} nor a label literal such as 2030 or Q3, part of a "
                   "name or a declared literal" % ", ".join("'%s'" % numeral for numeral in typed))
        if index is None:
            fix = ("Write each number as a {token} of a data point in data.json, or reword the text without it. " +
                   LIST_NAME)
            slide_id = None
        else:
            fix = ("Write each number as a {token} of a data point in data.json. A count or label that is not data "
                   "can be declared in the slide's literals with a why, at most %d per slide. " % MAX_LITERALS +
                   LIST_NAME)
            slide_id = spec.slides[index].get("id")
        yield _finding("D5", "fail", pointer, message, fix, slide_id)


@rule("U-N1", "fail", "numbers", ALL_MODES)
def large_percent_is_flagged(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A percent value below -100 or above 1000 carries flag large_percent."""
    low, high = PERCENT_RANGE
    for pointer, point, _ in _points(spec):
        if point["unit"] == "%" and not low <= point["value"] <= high and point.get("flag") != LARGE_PERCENT:
            yield _finding("U-N1", "fail", pointer + "/value",
                           "%s is %s, outside %d%% to %d%%, and is not flagged" % (point["id"], _shown(point), low,
                                                                                  high),
                           "Check the value is a percent as shown (35 for 35%%). If it is right, set flag to %s."
                           % LARGE_PERCENT)


def _refindable(spec: Spec) -> Iterator[tuple[str, str, str, str]]:
    """(pointer, id, excerpt, input id) for every point whose excerpt was not read off an image and whose source names
    the input it was quoted from: the case, the user's text or a web page saved as a file. A source with no input_id,
    such as figures the user gave in chat or a web page nobody saved, has no text to re-find in."""
    for pointer, point, source in _points(spec):
        excerpt = point.get("excerpt", "")
        if _quoted(point, source) and source.get("input_id") and excerpt.strip() \
                and point.get("excerpt_from") != "image":
            yield pointer, point["id"], excerpt, source["input_id"]


def _has_text(extracted: ExtractIndex | None, input_id: str) -> bool:
    """Whether the index holds text for the input that is not blank."""
    return extracted is not None and bool(extracted.texts.get(input_id, "").strip())


def _no_text(spec: Spec, extracted: ExtractIndex | None) -> bool:
    """Whether no input has extracted text: the index holds none that is not blank, or there is no index and no
    input names a text_path, which is when ExtractIndex.for_spec gives None."""
    if extracted is None:
        return not any(i.get("text_path") for i in spec.deck.get("inputs", ()))
    return not any(text.strip() for text in extracted.texts.values())


def not_refound(spec: Spec, extracted: ExtractIndex | None) -> frozenset[str]:
    """The ids of the points whose excerpt is not in the text of their own source's input, after normalise() on both
    sides. A point whose input has no text that is not blank is left out, so with no extracted text nothing grades
    down. build.py passes it to the compiler and the workbook, which grade these points C and say why."""
    return frozenset(dp_id for _, dp_id, excerpt, input_id in _refindable(spec)
                     if _has_text(extracted, input_id) and not extracted.contains(input_id, excerpt))


def _unlinked(spec: Spec) -> Iterator[Finding]:
    """A warning for each source of the user's own material with no input_id whose points quote it, when an input has
    extracted text. In case mode that is a source of kind case alone."""
    if not any(entry.get("text_path") for entry in spec.deck.get("inputs", ())):
        return
    kinds = ("case",) if spec.deck["meta"]["mode"] == "case" else OWN_KINDS
    quotes = Counter(point["source_id"] for _, point, source in _points(spec)
                     if source.get("kind") in kinds and not source.get("input_id") and _quoted(point, source)
                     and point.get("excerpt", "").strip() and point.get("excerpt_from") != "image")
    for k, (source_id, source) in enumerate(spec.sources.items()):
        if quotes[source_id]:
            said = "" if source["kind"] == "case" else " If the user only said it in the chat, leave it and say so."
            yield _finding("U-N2", "warn", "/sources/%d/input_id" % k,
                           "source %s names no input, so none of its %d quotes was looked up" % (source_id,
                                                                                                quotes[source_id]),
                           "Add input_id with the id of the entry of inputs it is, so each quote is looked up in the "
                           "extracted text." + said)


@rule("U-N2", "warn", "numbers", ALL_MODES)
def excerpts_are_refound(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """An excerpt whose source names an input is re-found in the text extracted from that input; excerpt_from image is
    exempt. An input a source names that has no text gets one warning, and its points keep their grade.
    With no extracted text at all, one warning and nothing graded down. Inputs that name their text_path were
    extracted, so with no index to look in the rule says nothing. A source of the user's own material that names no
    input, though an input was extracted, gets one warning."""
    yield from _unlinked(spec)
    candidates = list(_refindable(spec))
    if not candidates:
        return
    if _no_text(spec, ctx.extracted):
        yield _finding("U-N2", "warn", "/inputs",
                       "no input has extracted text; run extract.py so excerpts can be re-found",
                       "Run extract.py on the inputs, then check again.")
        return
    if ctx.extracted is None:
        return
    where = {entry.get("id"): "/inputs/%d" % k for k, entry in enumerate(spec.deck.get("inputs", ()))}
    unread = dict.fromkeys(input_id for _, _, _, input_id in candidates if not _has_text(ctx.extracted, input_id))
    for input_id in unread:
        yield _finding("U-N2", "warn", where.get(input_id, "/inputs"),
                       "input %s has no extracted text; run extract.py on it so the excerpts quoted from it can be "
                       "re-found" % input_id,
                       "Run extract.py on the input, then check again. If extract.py cannot read the file, export it "
                       "as PDF, TXT or CSV first.")
    missing = not_refound(spec, ctx.extracted)
    for pointer, dp_id, _, input_id in candidates:
        if dp_id in missing:
            yield _finding("U-N2", "warn", pointer + "/excerpt",
                           "the excerpt of %s is not in the text extracted from input %s, so the point grades C and "
                           "its slide gets the lower-confidence footnote" % (dp_id, input_id),
                           "Copy the excerpt again, word for word, from the input's text; if it was read off a "
                           "picture, set excerpt_from to image.")


def _named_quantities(spec: Spec) -> Iterator[Finding]:
    """A finding for each section title and each option, risk or lever name that types a quantity: the whole deck may
    repeat the name, so nothing else would trace the number. A name listed in meta.names is no quantity."""
    listed = phrases(name for name, _ in listed_names(spec))
    for path in ["registers/%s/*/name" % key for key in NAMED_REGISTERS] + ["sections/*/title"]:
        for pointer, name in _prose_at(spec.deck, path.split("/"), ""):
            typed = quantities(without(name, listed), counts=True)
            if typed:
                yield _finding("U-N3", "fail", pointer, "the name types %s, which reads as a quantity" % ", ".join(
                    "'%s'" % numeral for numeral in typed), QUANTITY_IN_NAME)


@rule("U-N3", "fail", "numbers", ALL_MODES)
def literals_are_few_and_explained(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A slide declares at most 2 literals, each with a why that is not blank. Each of meta.names is a name and not a
    quantity (is_name), because the whole deck may type the number in it, or says why it is a name all the same. No
    section title and no option, risk or lever name types a quantity."""
    yield from _named_quantities(spec)
    for k, name in enumerate((spec.deck.get("meta") or {}).get("names", ())):
        if isinstance(name, Mapping):
            if not name.get("why", "").strip():
                yield _finding("U-N3", "fail", "/meta/names/%d/why" % k,
                               "the name %r has no why" % name.get("text", ""),
                               "Say what the name is, such as a company or a programme.")
        elif not is_name(name):
            yield _finding("U-N3", "fail", "/meta/names/%d" % k, "%r reads as a quantity, not as a name" % name,
                           KEEP_NAMES)
    for index, slide in enumerate(spec.slides):
        literals = slide.get("literals", ())
        base = "/slides/%d/literals" % index
        if len(literals) > MAX_LITERALS:
            yield _finding("U-N3", "fail", base,
                           "the slide declares %d literals; the most is %d" % (len(literals), MAX_LITERALS),
                           "Turn the extra numbers into data points and write them as {tokens}.", slide.get("id"))
        for k, literal in enumerate(literals):
            if not literal.get("why", "").strip():
                yield _finding("U-N3", "fail", "%s/%d/why" % (base, k),
                               "the literal %r has no why" % literal.get("text", ""),
                               "Say why this number is not data, such as a count the case writes in words.",
                               slide.get("id"))


def _placeholders(node: Any, pointer: str) -> Iterator[tuple[str, str]]:
    """(pointer, label) for every placeholder point below node."""
    if isinstance(node, Mapping):
        if node.get("placeholder") is True:
            yield pointer, node.get("label", "")
            return
        for key, value in node.items():
            yield from _placeholders(value, "%s/%s" % (pointer, key))
    elif isinstance(node, (list, tuple)):
        for index, item in enumerate(node):
            yield from _placeholders(item, "%s/%d" % (pointer, index))


@rule("U-N4", "warn", "numbers", ALL_MODES)
def filled_slides_hold_no_placeholder(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A filled slide's body holds no placeholder point; the build stamps any slide whose body holds one."""
    for index, slide in enumerate(spec.slides):
        if slide.get("status") != "filled":
            continue
        for pointer, label in _placeholders(slide.get("body"), "/slides/%d/body" % index):
            yield _finding("U-N4", "warn", pointer, "the filled slide holds the placeholder point %r" % label,
                           "Replace it with a data_ref to a sourced data point; until then the build stamps the "
                           "slide ILLUSTRATIVE: DATA NEEDED.", slide.get("id"))
