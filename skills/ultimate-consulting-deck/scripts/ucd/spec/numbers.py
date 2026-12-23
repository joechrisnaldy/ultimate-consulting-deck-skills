# Derived from hire-your-mck, (c) 2026 Brian Lee, MIT licence (see LICENSE).
"""Number tokens in spec text, value formatting, numerals in shown text and figures in case excerpts. Stdlib only.

excerpt_numbers and value_in_excerpt are ported from hire-your-mck's check.py (rule V-01). Here the text is first
folded by normalise, so PDF quirks do not hide a figure, an accounting negative such as (4.2) reads as minus, and a
figure with a scale word holds a value only in that scale.
label_literals and name_literals say which typed numerals are labels or parts of names, not quantities (rule D5).
"""
import re
import unicodedata
from dataclasses import dataclass
from decimal import MAX_PREC, ROUND_HALF_UP, Context, Decimal
from typing import Any, Mapping, NamedTuple

from ucd.spec.load import Spec

TOKEN_RE = re.compile(r"\{([a-z][a-z0-9_]*)\}")

# normalise: characters a PDF puts where plain text has a hyphen, a minus, a straight quote or plain letters
MINUS, EN_DASH, EM_DASH, SOFT_HYPHEN = chr(0x2212), chr(0x2013), chr(0x2014), chr(0xAD)
HYPHENS = (chr(0x2010), chr(0x2011), chr(0x2012))  # hyphen, non-breaking hyphen, figure dash
LIGATURES = {chr(0xFB00): "ff", chr(0xFB01): "fi", chr(0xFB02): "fl", chr(0xFB03): "ffi", chr(0xFB04): "ffl"}
QUOTES = {chr(0x2018): "'", chr(0x2019): "'", chr(0x201C): '"', chr(0x201D): '"'}
FOLDS = str.maketrans({MINUS: "-", EN_DASH: "-", EM_DASH: "-", **dict.fromkeys(HYPHENS, "-"), **LIGATURES, **QUOTES})
_OTHER_DIGIT = re.compile(r"(?![0-9])\d")  # a decimal digit of another script, such as full-width or Arabic-Indic
_SOFT_BREAK = re.compile(SOFT_HYPHEN + r"\s*")
_SPACES = re.compile(r"\s+")  # also U+00A0 and U+202F

# format_value
THOUSANDS_FROM = 10000
CURRENCY_UNIT = re.compile(r"([$€£¥])([KMB]?)")
SIGNIFICANT = "%.15g"  # the digits a spreadsheet cell keeps, so 28.499999999999996 reads as 28.5
GLUED_UNITS = frozenset({"%", "x", "K", "M", "B"})  # written straight after the number: 58%, 2.4x, 3.2M
_EXACT = Context(prec=MAX_PREC)  # rounding never runs out of digits, even for a value near the float maximum

# numerals: digits with letters glued to the left (Q3, FY26) or a suffix glued to the right (18.9M, 3rd). The
# letters on the left start where a run of letters starts, so a long word is read once, not once per letter. Letters
# before a currency sign name the currency, as in US$3.2M, and are left out, so the numeral is the value alone.
# A hyphen straight after a finished value, as in 15%-35%, or in +/- is a range and not a minus. A closing parenthesis
# finishes a value only after a digit or a unit glued to one, as in (15%)-35% or ($3.2M)-$12.0M, and not after a word,
# as in (net)-$8.8M. A dot after a letter, a value or a closing parenthesis ends a sentence or an abbreviation; any
# other dot before a digit starts a fraction, as in .5. No numeral starts after a digit and a dot: 1.2.3 reads as 1.2.
# The currency signs after $ € £ ¥: rupee, won, ruble, lira, shekel, dong, naira, peso and baht
NUMERAL_CURRENCIES = "$€£¥" + "".join(map(chr, (0x20B9, 0x20A9, 0x20BD, 0x20BA, 0x20AA, 0x20AB, 0x20A6, 0x20B1,
                                                0x0E3F)))
_NUMERAL = re.compile(
    r"(?:(?<![A-Za-z])(?P<pre>[A-Za-z]+)(?=[0-9]))?"
    r"(?P<sign>(?<![A-Za-z0-9.%])(?<![0-9%]\))(?<![0-9][xKMB]\))(?<!\+/)-)?"
    r"(?P<cur>[" + NUMERAL_CURRENCIES + r"])?"
    r"(?<![0-9])(?<![0-9]\.)(?P<whole>[0-9]{1,3}(?:,[0-9]{3})+(?![0-9])|[0-9]+|(?<![\w.%)])(?=\.[0-9]))"
    r"(?P<frac>\.[0-9]+)?"
    r"(?P<post>%|[A-Za-z]*)"
)
NUMBER_SUFFIXES = frozenset({"", "%", "x", "k", "K", "m", "M", "b", "B", "bn", "mn"})
YEAR = re.compile(r"(?:19|20)[0-9]{2}|2100")  # 1900 to 2100, as LABEL_YEARS

# label_literals: numerals that are labels by their own shape, never quantities
LABEL_YEARS = (1900, 2100)
GLUED_LABELS = {"Q": ("1", "2", "3", "4"), "H": ("1", "2")}  # Q1 to Q4, H1 and H2
FISCAL_DIGITS = (2, 4)  # FY26, FY2026
# a one or two digit number directly after one of these words, as in Phase 2 or Option 3 (normalised text)
LABEL_WORD = re.compile(r"(?<![A-Za-z])(?:Phase|Option|Wave|Step|Stage) \Z")
LABEL_REACH = 8  # characters before a numeral that LABEL_WORD reads: "Option " and the character before it
NAMED_REGISTERS = ("options", "risks", "levers")

# what makes the number before it a quantity: a percent sign or a scale word, after at most one space; a CJK scale sign
# (ten thousand, a hundred million, a trillion) straight after it; or one after a space, when it ends its word or stands
# before a counter or a currency sign, since an ordinary word may start with the same character
_CJK_SCALES = "".join(map(chr, (0x4E07, 0x842C, 0x5104, 0x4EBF, 0x5146, 0xB9CC, 0xC5B5, 0xC870)))
_CJK_COUNTERS = "".join(map(chr, (0x5186, 0x5143, 0x5713, 0x5706, 0xC6D0, 0x53F0, 0xB300, 0x4EBA, 0xBA85, 0x4E2A,
                                  0xAC1C, 0x4EF6, 0x7F8E)))
SCALED = (r"(?: ?(?:%|(?i:thousand|million|billion|trillion|per ?cent)(?![A-Za-z]))|[" + _CJK_SCALES + "]| ["
          + _CJK_SCALES + r"](?![^\W\d_" + _CJK_COUNTERS + "]))")
# is_name: a scale or unit glued to a number, as in 3M or 2.4x; a currency straight before one, as in USD 48; and a
# currency, bn, mn, tn or pp after one, as in 48 USD
_CODES = "USD|EUR|GBP|JPY|CNY|RMB|KRW|INR|IDR|CAD|AUD|SGD|HKD|CHF"
_SCALED = re.compile(SCALED)
_AFTER_QUANTITY = re.compile(r"(?i:[kmbtx]|[bmt]n|mm|pp)(?![A-Za-z0-9])| ?(?:[" + NUMERAL_CURRENCIES
                             + "]|(?:[bmt]n|pp|" + _CODES + ")(?![A-Za-z0-9]))|" + SCALED)
_CURRENCY_CODE = re.compile(r"(?<![A-Za-z])(?:(?i:" + _CODES + r")|[Rr][ps]) ?\Z")

# excerpt_numbers and value_in_excerpt (check.py 758-796)
SCALE_WORDS = {"thousand": 1e3, "k": 1e3, "million": 1e6, "mln": 1e6, "mn": 1e6, "mm": 1e6, "m": 1e6,
               "billion": 1e9, "bln": 1e9, "bn": 1e9, "b": 1e9, "trillion": 1e12, "tn": 1e12, "t": 1e12}
UNIT_SCALE = {"K": 1e3, "k": 1e3, "M": 1e6, "B": 1e9}  # the scale letter of a unit such as "$M", "€B" or "M"
PLAIN_UNITS = frozenset({"", "%", "x", "pp"})  # units with no scale of their own; of any other, the script cannot tell
# the currency and the scale at the start of a unit, before what it counts them by: $M, $ million, $M a year, $/seat
_SCALED_UNIT = re.compile("([" + NUMERAL_CURRENCIES + r"]?) ?([kKMB]|(?i:(?:thousand|million|billion)s?|[bm]n))?"
                          r"(?=[ /]|\Z)")
_SCALE_LETTER = {"t": "K", "k": "K", "m": "M", "b": "B"}  # by the first letter of the scale, small
_PERCENT_WORD = re.compile(r"\bper ?cent\b")
_PERCENT_AFTER = re.compile(r" ?(?:%|(?i:per ?cent))")
_SHARE_UNIT = re.compile(r"(?i:%|\bppt?s?\b|\bp\.p|\bpc?ts?\b|per ?cent|point)")  # also pts, ppts, p.p. and pct
# a figure of an excerpt. A hyphen after a percent or in +/- is a range and no minus, as in 10%-15%, and brackets hold
# a negative when they close straight after its digits, as in (4.2) or ($4.2) but not ($4.2M), which may be an aside.
# The scale may follow a hyphen, as in $3.2-million, but -mm is a length. A K, B or T after a space is no scale when
# something is written on to it, as in $25 T-shirt, $9 K-12 or 40 B2B clients, unless that is the end of a range
_FIGURE = re.compile(
    r"(?:(?<![\w.%])(?<!\+/)(?P<minus>-)[$€£¥]?|(?<![\w.])(?P<open>\()[$€£¥]?)?"
    r"(?<![\w.])(?P<whole>\d{1,3}(?:,\d{3})+|\d+)(?P<frac>\.\d+)?(?(open)\))"
    r"(?:(?:\s?|-(?!mm)(?=[A-Za-z]{2}))(?P<scale>(?i:thousand|million|billion|trillion|mln|bln|mn|mm|bn|tn)"
    r"|[mM]|[kKbBtT](?!(?<=\s.)(?:\w|-(?!\d[\d.,]*\s?[kKmMbB]\b)\w)))(?![A-Za-z]))?"
)
# one figure whose groups are set off by a no-break, narrow no-break or thin space, as in 48 500 000: a first group
# of 1 to 3 digits that starts the number, then groups of exactly three digits
GROUP_SPACES = "".join(map(chr, (0xA0, 0x202F, 0x2009)))
# a grouped figure's first group may not follow a letter, a digit, '.' or ',', nor a digit and then a group space,
# a hyphen (ASCII or U+2010 to U+2012), a dash, a minus, ':' or '/', so Q3 450, 2019 450 600, 2019-20 450 and
# 10:30 450 stay apart
_AFTER_DIGIT = re.escape(GROUP_SPACES + "-:/" + "".join(map(chr, (0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2212))))
_SPACED_FIGURE = re.compile(r"(?<![\w.,])(?<!\d[%s])\d{1,3}(?:[%s]\d{3})+(?!\d)" % (_AFTER_DIGIT, GROUP_SPACES))
_UNSPACE = str.maketrans("", "", GROUP_SPACES)
_NONE_WORDS = re.compile(r"\b(no|none|zero|nil|not any)\b", re.I)


class UnknownToken(Exception):
    """A {token} in spec text that names no data point."""

    def __init__(self, name: str):
        super().__init__("unknown token {%s}: no data point has this id" % name)
        self.name = name


@dataclass(frozen=True)
class Numeral:
    """A numeral in shown text. kind is number, year, quarter or label; a quarter or label has no value."""
    text: str
    value: float | None
    kind: str


class Quantity(NamedTuple):
    """A number typed in text: as written, with its sign, currency and scale, its value and the unit it is in."""
    text: str
    value: float
    unit: str


def _magnitude(value: float) -> Decimal:
    """The absolute value in the digits a spreadsheet cell keeps; a whole number typed as one keeps them all."""
    return Decimal(abs(value) if isinstance(value, int) else SIGNIFICANT % abs(value))


def shown_places(value: float, decimals: int | None) -> int:
    """The decimals a slide shows: those set, or, when none are, 0 for a whole number and 1 for any other."""
    if decimals is not None:
        return int(decimals)
    exact = _magnitude(value)
    return 0 if exact == exact.to_integral_value() else 1


def format_value(value: float, unit: str, decimals: int | None) -> str:
    """The value as a slide shows it: 58%, 3.2 pp, $18.9M, $18,900, 4.2 years, -4.2%. A tie rounds away from zero
    on the digits a spreadsheet cell keeps, as the cell shows it: 2.5 at 0 decimals is 3, 18.95 at 1 is 19.0."""
    places = shown_places(value, decimals)
    grouping = "," if abs(value) >= THOUSANDS_FROM else ""
    shown = _magnitude(value).quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP, _EXACT)
    digits = "{:{}f}".format(shown, grouping)
    sign = "-" if value < 0 and float(digits.replace(",", "")) != 0 else ""
    money = CURRENCY_UNIT.fullmatch(unit)
    if money:
        return sign + money.group(1) + digits + money.group(2)
    if unit in GLUED_UNITS:
        return sign + digits + unit
    return sign + digits + (" " + unit if unit else "")


def rounding_error(value: float, decimals: int | None) -> float:
    """How far the number a slide shows lies from the value."""
    exact = _magnitude(value)
    step = Decimal(1).scaleb(-shown_places(value, decimals))
    return float(abs(exact.quantize(step, ROUND_HALF_UP, _EXACT) - exact))


def unit_scale(unit: str) -> tuple[str, str]:
    """(currency sign, scale letter) of a unit: ("$", "M") for "$M", "$ million" or "$M a year", ("", "M") for "M" and
    ("", "") for "%" or "years". Two numbers stand side by side, or in one sum, only when both parts are the same."""
    parts = _SCALED_UNIT.match(unit)
    return (parts.group(1), _SCALE_LETTER[parts.group(2)[0].lower()] if parts.group(2) else "") if parts else ("", "")


def unit_scale_of(unit: str) -> float:
    """How many units one of this unit stands for: 1000000 for "$M", and 1 for a unit that names no scale."""
    return UNIT_SCALE.get(unit.lstrip("$€£¥"), 1)


def _stem(word: str) -> str:
    """The part of a unit's word that one and many share: year of years, bus and buses, ferry and ferries, person and
    people. It is no word to print, since movie becomes movy. A word with a digit keeps its end, as CO2e is not CO2."""
    word = {"people": "person", "children": "child"}.get(word, word)
    stem = word if any(map(str.isdigit, word)) else word.rstrip("es") or word
    return stem[:-1] + "y" if stem.endswith("i") else stem


def unit_words(unit: str) -> str:
    """What a unit counts, for comparing two units and never to print: nothing for one that unit_scale splits whole,
    such as "$M", else the stem of each word, so "year" and "years" are the same, and "%" and "percent"."""
    if _SCALED_UNIT.fullmatch(unit):
        return ""
    return " ".join(map(_stem, _PERCENT_WORD.sub("%", unit.lower()).split()))


def render_text(text: str, points: Mapping[str, Mapping]) -> str:
    """Replace each {token} with its data point's formatted value; raise UnknownToken for an unknown id."""
    def swap(match: "re.Match[str]") -> str:
        name = match.group(1)
        if name not in points:
            raise UnknownToken(name)
        point = points[name]
        return format_value(point["value"], point["unit"], point.get("decimals"))
    return TOKEN_RE.sub(swap, text)


def _numeral_kind(match: "re.Match[str]") -> str:
    pre, post, whole = match.group("pre"), match.group("post"), match.group("whole")
    plain = not (match.group("sign") or match.group("cur") or match.group("frac") or "," in whole)
    if pre == "Q" and plain and not post and whole in ("1", "2", "3", "4"):
        return "quarter"
    if pre or post not in NUMBER_SUFFIXES:
        return "label"
    if plain and not post and YEAR.fullmatch(whole):
        return "year"
    return "number"


def numerals(text: str) -> tuple[Numeral, ...]:
    """Every numeral in the text, in order, after normalise; letters count as glued only when ASCII, so a number
    written straight after CJK text still reads as a number."""
    found = []
    for match in _NUMERAL.finditer(normalise(text)):
        kind = _numeral_kind(match)
        digits = match.group("whole").replace(",", "") + (match.group("frac") or "")
        value = float((match.group("sign") or "") + digits) if kind in ("number", "year") else None
        found.append(Numeral(match.group(0), value, kind))
    return tuple(found)


def _is_label(match: "re.Match[str]", before: str) -> bool:
    """Whether a numeral match is a label literal; before is the normalised text just ahead of it (LABEL_REACH)."""
    pre, whole = match.group("pre"), match.group("whole")
    if any(match.group(part) for part in ("sign", "cur", "frac", "post")) or "," in whole:
        return False
    if pre == "FY":
        return len(whole) in FISCAL_DIGITS
    if pre:
        return whole in GLUED_LABELS.get(pre, ())
    low, high = LABEL_YEARS
    if len(whole) == 4:  # never int() a longer run: a year has 4 digits
        return low <= int(whole) <= high
    return len(whole) <= 2 and LABEL_WORD.search(before) is not None


def label_literals(text: str) -> tuple[str, ...]:
    """The numerals of text, as numerals() writes them, that are labels by their own shape: a year from 1900 to
    2100, Q1 to Q4, H1 or H2, FY with 2 or 4 digits, and a one or two digit number directly after Phase, Option,
    Wave, Step or Stage. Each is returned once per place it holds as a label, so a caller removes them from
    numerals(text) by count: in "Phase 2 needs 2 vessels" one 2 is a label and the other a quantity."""
    folded = normalise(text)
    return tuple(match.group(0) for match in _NUMERAL.finditer(folded)
                 if _is_label(match, folded[max(0, match.start() - LABEL_REACH):match.start()]))


def _is_quantity(match: "re.Match[str]", text: str) -> bool:
    """Whether a numeral match of a normalised text is written as a quantity: with a sign, a currency, a fraction or a
    comma, before a unit or a scale word, or as a bare number that starts the text, as in 2 Ports. A year may start a
    name, as in 2028 Olympics, and so may a number with letters glued before it, as in PS5 Pro."""
    if any(match.group(part) for part in ("sign", "cur", "frac")) or "," in match.group("whole"):
        return True
    unit = _SCALED if match.group("pre") else _AFTER_QUANTITY  # the last letter of X5M or MV7T is the name's own
    if unit.match(text, match.start("post")) or _CURRENCY_CODE.search(text[:match.start("whole")]):
        return True
    after = text[match.end():match.end() + 1]
    bare = not match.group("pre") and not match.group("post")
    counts = match.start() == 0 and bare and (after == " " or after.isalpha())
    return counts and not YEAR.fullmatch(match.group("whole"))


def _is_count(match: "re.Match[str]", text: str) -> bool:
    """Whether a numeral match of a normalised text is a bare number that a word in small letters follows, as in Close
    2 ports, and no label literal, as in Phase 2 slips."""
    bare = not match.group("pre") and not match.group("post")
    after = text[match.end():match.end() + 2]
    return bare and after[:1] == " " and after[1:].islower() and not _is_label(
        match, text[max(0, match.start() - LABEL_REACH):match.start()])


def quantities(text: str, counts: bool = False) -> tuple[str, ...]:
    """The numerals of text that are written as quantities, as in 2 Ports, $48M or 15 percent. With counts, also each
    bare number that a word in small letters follows, as in Close 2 ports: a name such as Tier 1 suppliers reads the
    same, so the caller first takes out the names it knows."""
    folded = normalise(text)
    return tuple(match.group(0) for match in _NUMERAL.finditer(folded)
                 if _is_quantity(match, folded) or (counts and _is_count(match, folded)))


# the unit that a scale written after a number stands for, by its first letter; any other word is kept as it is written
_TYPED_SCALE = re.compile(r" ?((?i:thousand|million|billion|trillion|per ?cent)(?![A-Za-z])|%)")


def typed_quantities(text: str) -> tuple[Quantity, ...]:
    """Every number typed in the text that is no label literal and has no other letters glued to it, in order:
    ("$3.2 million", 3.2, "$M"), ("4.5 percent", 4.5, "%"), ("40k", 40, "K"), ("1,234", 1234, "")."""
    folded, found = normalise(text), []
    for match in _NUMERAL.finditer(folded):
        if _numeral_kind(match) not in ("number", "year") or _is_label(
                match, folded[max(0, match.start() - LABEL_REACH):match.start()]):
            continue
        after = None if match.group("post") else _TYPED_SCALE.match(folded, match.end())
        scale = after.group(1) if after else match.group("post")
        if scale[:1].lower() == "p":
            scale = "%"
        elif scale.lower() == "trillion":
            scale = " trillion"
        elif scale not in ("", "%", "x"):
            scale = _SCALE_LETTER[scale[0].lower()]
        digits = match.group("whole").replace(",", "") + (match.group("frac") or "")
        unit = ((match.group("cur") or "") + scale).strip()
        found.append(Quantity(folded[match.start():after.end() if after else match.end()],
                              float((match.group("sign") or "") + digits), unit))
    return tuple(found)


def is_name(text: str) -> bool:
    """Whether text reads as a name and not as a quantity, such as Switch 2, PS5 or 3DS: it holds a capital letter, or
    a letter of a script that has none, and no number in it is written as a quantity."""
    named = any(letter.isalpha() and not letter.islower() for letter in normalise(text))
    return named and not quantities(text)


def listed_names(spec: Spec) -> tuple[tuple[str, Any], ...]:
    """(name, why) for each entry of meta.names that holds a numeral, in order. why is None for a plain string, which
    must read as a name (is_name), and the reason given with a name that reads as a quantity, such as 3M. It skips what
    is no name, so it can read a spec the schema rejected."""
    meta = spec.deck.get("meta")
    entries = meta.get("names") if isinstance(meta, Mapping) else None
    pairs = [(entry.get("text"), entry.get("why")) if isinstance(entry, Mapping) else (entry, None)
             for entry in (entries if isinstance(entries, (list, tuple)) else ())]
    return tuple((name, why) for name, why in pairs if isinstance(name, str) and numerals(name))


def name_literals(spec: Spec) -> frozenset[str]:
    """The whole names that hold a numeral among the options, risks and levers in registers, the section titles and
    meta.names, such as "100-day plan" or "Switch 2". A numeral is accepted only inside an occurrence of one of these
    whole names."""
    registers = spec.deck.get("registers") or {}
    names = [entry.get("name") for key in NAMED_REGISTERS for entry in registers.get(key, ())]
    names += [section.get("title") for section in spec.deck.get("sections", ())]
    names += [name for name, _ in listed_names(spec)]
    return frozenset(name for name in names if isinstance(name, str) and numerals(name))


def refs_in(obj: Any) -> tuple[str, ...]:
    """Every data_ref value and every {token} name anywhere in obj, once each, in the order first met."""
    found = []

    def walk(node: Any) -> None:
        if isinstance(node, str):
            found.extend(TOKEN_RE.findall(node))
        elif isinstance(node, Mapping):
            for key, value in node.items():
                if key == "data_ref" and isinstance(value, str):
                    found.append(value)
                else:
                    walk(value)
        elif isinstance(node, (list, tuple)):
            for item in node:
                walk(item)

    walk(obj)
    return tuple(dict.fromkeys(found))


def normalise(text: str) -> str:
    """Fold minus signs, dashes and hyphens to '-', curly quotes to straight ones, the ff, fi, fl, ffi and ffl
    ligatures to letters, and each decimal digit of another script (full-width, Arabic-Indic) to its ASCII digit, one
    character for one; drop a soft hyphen with the whitespace after it, then turn each run of whitespace into one space
    and strip both ends."""
    text = _SOFT_BREAK.sub("", text.translate(FOLDS))
    text = _OTHER_DIGIT.sub(lambda digit: str(unicodedata.decimal(digit.group())), text)
    return _SPACES.sub(" ", text).strip()


def join_grouped(text: str) -> str:
    """The text with the no-break, narrow no-break or thin spaces inside each grouped figure removed, so 48 500 000
    written with them becomes 48500000 before normalise() turns the spaces left into plain ones."""
    return _SPACED_FIGURE.sub(lambda figure: figure.group().translate(_UNSPACE), text)


def _figures(text: str) -> tuple[tuple[float, float, bool], ...]:
    """(raw, absolute, whether a percent sign or word follows it) for every figure in the text."""
    found = []
    folded = normalise(join_grouped(text or ""))
    for match in _FIGURE.finditer(folded):
        raw = float(match.group("whole").replace(",", "") + (match.group("frac") or ""))
        if match.group("minus") or match.group("open"):
            raw = -raw
        scale = SCALE_WORDS.get((match.group("scale") or "").lower(), 1)
        found.append((raw, raw * scale, _PERCENT_AFTER.match(folded, match.end()) is not None))
    return tuple(found)


def excerpt_numbers(text: str) -> tuple[tuple[float, float], ...]:
    """(raw, absolute) for every figure in the text; absolute applies a scale word in any case ("1.2 billion",
    "1.2 Billion"). A leading minus or an accounting negative such as (4.2) makes both negative. Groups of three digits
    set off by a no-break, narrow no-break or thin space join the figure they belong to; plain spaces never do."""
    return tuple((raw, absolute) for raw, absolute, _ in _figures(text))


def _tol(x: float) -> float:
    """Half a unit of the last shown digit of x, so 1.2 matches 1.23 and 40 matches 40.4."""
    s = f"{abs(x):.6f}".rstrip("0").rstrip(".")
    dec = len(s.split(".")[1]) if "." in s else 0
    return 0.5 * 10 ** -dec + 1e-9


def _holding(value: float, unit: str, text: str) -> list[tuple[float, float, bool]]:
    """The figures of the text that hold the value, as _figures gives them. A figure with no scale word holds it as the
    text prints it, since a table states its scale elsewhere. One with a scale word holds it only in that scale, so
    "$3.2 million" is not 3.2 $B, unless the script does not know the unit's own scale, as in "million yen"."""
    v, bare = abs(value), unit.lstrip("$€£¥")
    scale, known = UNIT_SCALE.get(bare, 1), bare in UNIT_SCALE or bare in PLAIN_UNITS
    return [(raw, absolute, percent) for raw, absolute, percent in _figures(text)
            if ((raw == absolute or not known) and abs(abs(raw) - v) <= _tol(v))
            or abs(abs(absolute) - v * scale) <= _tol(v) * scale]


def value_in_excerpt(value: float, unit: str, text: str) -> bool | None:
    """True / False, or None when the text has no figure to compare. Signs are ignored, because prose often
    writes a negative as a word ("fell 4.2%"); a percent is stored as shown, so 35 matches "35 percent"."""
    if value == 0 and _NONE_WORDS.search(text or ""):
        return True
    return bool(_holding(value, unit, text)) if _figures(text) else None


def excerpt_doubt(value: float, unit: str, text: str) -> str | None:
    """Why every figure of the text that holds the value may be another number: "percent" when each is a percentage and
    the unit is none, "negative" when each is written as a negative and the value is positive. None for no doubt."""
    held = _holding(value, unit, text)
    if held and all(percent for _, _, percent in held) and not _SHARE_UNIT.search(unit):
        return "percent"
    return "negative" if held and value > 0 and all(raw < 0 for raw, _, _ in held) else None
