"""Numbers typed in text, each with its value and the unit it is written in, as restyle mode compares two decks. Stdlib
only.

typed_quantities reads whatever a person would take as data. A scale may be glued to its number or follow it, in any of
its usual spellings: $1.2Bn, 3 Mrd, 2.5mln. Any other letters glued to a number are its unit, as in 50bps or 200MW. What
only looks like data is left out: a year, a date, a period such as 2024/25 or 3Q24, the 3rd, 5G, the 2 in Phase 2, and a
number with other letters before it, such as PS5.
"""
import re
from typing import NamedTuple

from ucd.spec.numbers import (LABEL_REACH, NUMERAL, NUMERAL_CURRENCIES, YEAR, is_label, join_grouped,
                              normalise)

TRILLION = " trillion"  # the one scale without a letter
SCALES = {**dict.fromkeys(("k", "thousand", "tsd"), "K"),
          **dict.fromkeys(("m", "mm", "mn", "mln", "mio", "million", "millions"), "M"),
          **dict.fromkeys(("b", "bn", "bln", "mrd", "mia", "billion", "billions"), "B"),
          **dict.fromkeys(("t", "tn", "trn", "trillion", "trillions"), TRILLION)}
FACTORS = {"K": 1e3, "M": 1e6, "B": 1e9, TRILLION: 1e12}
ONLY_MONEY = ("t", "mm")  # tonnes and millimetres, unless a currency stands beside the number
# the sign of a currency named by its code or in words; any other code stands for no sign
SIGNS = {"USD": "$", "DOLLAR": "$", "DOLLARS": "$", "EUR": "\u20ac", "EURO": "\u20ac", "EUROS": "\u20ac",
         "GBP": "\u00a3", "JPY": "\u00a5", "YEN": "\u00a5"}
_CODES = "USD|EUR|GBP|JPY|CNY|RMB|KRW|INR|IDR|CAD|AUD|SGD|HKD|CHF"
_CODE = re.compile(_CODES + "|R[ps]")
_BEFORE = re.compile(r"(?:(?<![A-Za-z])(" + _CODES + "|R[ps])|([" + NUMERAL_CURRENCIES + r"])) ?\Z")
_AFTER = re.compile(r" ?(?:([" + NUMERAL_CURRENCIES + "])|((?i:" + _CODES + r"|euros?|dollars?|yen))(?![A-Za-z]))")
# a scale or a share that follows its number after a space. One of a single letter is surely a scale only as a capital,
# or beside a currency: 200 m is a length
_WORD = re.compile(r" ?((?i:per ?cent|thousand|(?:m|b|tr)illions?|mn|mln|mio|bn|bln|mrd|mia|tn|trn|tsd|bps|ppt?|pts))"
                   r"\.?(?![A-Za-z0-9])| ?(%)")
_CAPITAL = re.compile(r" (K|M|MM|B)(?![\w-])")
_LETTER = re.compile(r" ((?i:k|m|mm|b|t))(?![\w-])")
_BRACKETED = re.compile(r"\(([^()]+)\)( ?%)?")  # a loss as accountants write it, alone in its cell or line
_RANGE = re.compile(r" ?- ?| to ")

_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?"
_YEAR = r"(?:19|20)[0-9]{2}"
_TH = "(?:st|nd|rd|th)?"
_NO_DATA = re.compile(r"\(note [^()]*\)|(?<![A-Za-z0-9.,])(?:" + "|".join((
    _YEAR + "-[0-9]{2}-[0-9]{2}",  # 2026-03-31, 31.03.2026 and 31/03/26
    r"[0-9]{1,2}([./])[0-9]{1,2}\1(?:19|20)?[0-9]{2}",
    "[0-9]{1,2}" + _TH + " " + _MONTH + ",? " + _YEAR,  # 31 March 2026, March 31, 2026, Jan-25 and Jan '25
    _MONTH + " [0-9]{1,2}" + _TH + ",? " + _YEAR,
    _MONTH + "(?:-| ?')[0-9]{2}",
    "(?:[FC]Y ?)?" + _YEAR + " ?[/-] ?(?:" + _YEAR + "|[0-9]{2})",  # 2024/25, FY2024-25, FY24/25 and FY 26
    "[FC]Y ?'?[0-9]{2}(?: ?[/-] ?[0-9]{2})?",
    "(?:[1-4]Q|[12]H)(?: ?'?(?:" + _YEAR + "|[0-9]{2}))?",  # 3Q24, 1H 2025, Q3'25 and Q3-25
    "(?:Q[1-4]|H[12])(?: ?'|-)[0-9]{2}")) + r")(?![0-9%A-Za-z]|[.,][0-9])")
_ORDINAL = frozenset({"st", "nd", "rd", "th"})
_AFTER_YEAR = frozenset("sEeFAPB")  # the 1990s, and an estimate, forecast, actual, plan or budget of a year: 2027E
_GENERATIONS = frozenset({"G", "D", "DS"})  # 5G, 3D and the 3DS


class Quantity(NamedTuple):
    """A number typed in text: as written, with its sign, currency and scale, its value and the unit it is in."""
    text: str
    value: float
    unit: str


class _Read(NamedTuple):
    """A number of the folded text on its way to a Quantity: its place, its value, its currency sign and the rest of its
    unit."""
    start: int
    end: int
    value: float
    sign: str
    rest: str


def factor(unit: str) -> float:
    """How many units one of this unit stands for, whichever way it names its scale: 1000000 for "$M", "$ million" and
    "million yen", and 1 for a unit that names none."""
    words = re.findall("[A-Za-z]+", unit)
    return next((FACTORS[SCALES[word.lower()]] for word in words if word.lower() in SCALES), 1)


def currency(unit: str) -> str:
    """The currency sign of a unit, given by a sign, a code or a word, or nothing."""
    found = next((letter for letter in unit if letter in NUMERAL_CURRENCIES), "")
    return found or next((SIGNS[word.upper()] for word in re.findall("[A-Za-z]+", unit) if word.upper() in SIGNS), "")


def _glued_unit(post: str, money: bool) -> str:
    """The unit that the letters glued to a number stand for."""
    if post in ("%", "x", "X"):
        return post.lower()
    known = post.lower() in SCALES and (money or post == "MM" or post.lower() not in ONLY_MONEY)
    return SCALES[post.lower()] if known else post


def _spaced_unit(folded: str, end: int, money: bool) -> tuple[str, int]:
    """The scale or share that follows a number, and where it ends."""
    found = _WORD.match(folded, end) or _CAPITAL.match(folded, end) or (money and _LETTER.match(folded, end))
    if not found:
        return "", end
    word = next(group for group in found.groups() if group).lower()
    return "%" if word[:3] in ("%", "per") else SCALES.get(word, word), found.end()


def _is_no_data(match: "re.Match[str]", folded: str) -> bool:
    """Whether the letters around a numeral make it an ordinal, a generation, an estimated year or part of a name."""
    pre, whole, post = match.group("pre"), match.group("whole"), match.group("post")
    if pre and not _CODE.fullmatch(pre):
        return True
    if post in _ORDINAL or (post in _GENERATIONS and len(whole) == 1) or folded[match.end():match.end() + 1].isdigit():
        return True
    bare = not match.group("cur") and not match.group("frac")
    return bare and post in _AFTER_YEAR and YEAR.fullmatch(whole) is not None


def _read(match: "re.Match[str]", folded: str, data: bool) -> _Read | None:
    """The number a numeral stands for, or None for a label. With data, a year is a number."""
    if _is_no_data(match, folded):
        return None
    start = match.end("pre") if match.group("pre") else match.start()
    before = _BEFORE.search(folded[:start])
    sign = match.group("cur") or (SIGNS.get(before.group(1), before.group(2) or "") if before else "")
    end, post = match.end(), match.group("post")
    money = bool(sign or before)
    rest, end = (_glued_unit(post, money), end) if post else _spaced_unit(folded, end, money)
    after = None if money else _AFTER.match(folded, end)
    if after:
        sign = after.group(1) or SIGNS.get(after.group(2).upper(), "")
    label = is_label(match, folded[max(0, match.start() - LABEL_REACH):match.start()])
    if label and not (money or rest or after or (data and YEAR.fullmatch(match.group("whole")))):
        return None
    digits = match.group("whole").replace(",", "") + (match.group("frac") or "")
    return _Read(start, end, float((match.group("sign") or "") + digits), sign, rest)


def _ranged(found: list[_Read], folded: str) -> list[_Read]:
    """The numbers, where the two ends of a range share the unit that one of them is written with: $10-15m. In "fell
    40% to $3 million" only the words look like a range, since a sum of money has no unit but its scale."""
    done = list(found)
    for k in range(len(done) - 1):
        low, high = done[k], done[k + 1]
        signs, rests = {low.sign, high.sign} - {""}, {low.rest, high.rest} - {""}
        if _RANGE.fullmatch(folded[low.end:high.start]) and (not signs or (len(signs) == 1 and rests <= set(FACTORS))):
            done[k] = low._replace(sign=low.sign or high.sign, rest=low.rest or high.rest)
            done[k + 1] = high._replace(sign=high.sign or low.sign)
    return done


def typed_quantities(text: str, data: bool = False) -> tuple[Quantity, ...]:
    """Every number typed in the text, in order: ("$3.2 million", 3.2, "$M"), ("4.5 percent", 4.5, "%"), ("40k", 40,
    "K"), ("1,234", 1234, ""). With data the text is a table's cell or a chart's value, where 1950 is no year."""
    folded = normalise(join_grouped(text))
    loss = _BRACKETED.fullmatch(folded)
    if loss:
        held = typed_quantities(loss.group(1) + (loss.group(2) or ""), data)
        if len(held) == 1 and held[0].text == loss.group(1) + (loss.group(2) or ""):
            return (Quantity(folded, -abs(held[0].value), held[0].unit),)
    masked = _NO_DATA.sub(lambda found: chr(0) * len(found.group()), folded)
    found = [read for match in NUMERAL.finditer(masked) for read in [_read(match, masked, data)] if read]
    return tuple(Quantity(folded[read.start:read.end], read.value, (read.sign + read.rest).strip())
                 for read in _ranged(found, folded))
