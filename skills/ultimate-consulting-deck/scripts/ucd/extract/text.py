"""The text extracted from each input, indexed by input id, so an excerpt can be re-found in it (rule U-N2).
Stdlib only."""
import re
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from types import MappingProxyType
from typing import Mapping

from ucd.spec.load import Spec
from ucd.spec.numbers import join_grouped, normalise

# an excerpt that begins or ends with a digit, or with a point or comma beside a digit, may begin or end inside a
# number of the text; a point or comma with no digit beside it in the excerpt ends a sentence or a clause
STARTS_A_NUMBER = re.compile(r"[.,]?[0-9]")  # matched at the start of the excerpt
ENDS_A_NUMBER = re.compile(r"[0-9][.,]?\Z")  # searched for at the end of the excerpt
# a comma continues a number only before a group of exactly three digits (18,900), so the cells of a csv input,
# as in 2024,48.5,44.1, are numbers of their own
STARTS_A_GROUP = re.compile(r"[0-9]{3}(?![0-9])")  # matched at the start of the excerpt
NOT_AFTER_NUMBER = r"(?<![0-9])(?<![0-9][.])"  # not after a digit, nor after a digit and a point
NOT_AFTER_GROUP_COMMA = r"(?<![0-9],)"  # for an excerpt that starts with a group of three digits
NOT_BEFORE_NUMBER = r"(?![0-9])(?![.][0-9])(?!,[0-9]{3}(?![0-9]))"  # nor before a point and a digit, or a group
# in normalised text, where a line end is a space: a hyphen between two letters, and the line end after it, since the
# page may break year-on-year and substantial alike there; and the line end after any other hyphen inside a word, as in
# 10-year, whose hyphen is always its own
JOINED = re.compile(r"(?<=[^\W\d_])- ?(?=[^\W\d_])")
BROKEN = re.compile(r"(?<=\w)- (?=\w)")


def _plain(text: str) -> str:
    """join_grouped() then normalise(), the same for the text and the excerpt, so a figure grouped with no-break spaces
    in one and written plainly in the other is the same number."""
    return normalise(join_grouped(text))


def _unbroken(text: str) -> str:
    """_plain(), then no hyphen between two letters and no space after a hyphen inside a word, the same for the text and
    the excerpt, so a word the page breaks at the end of a line is the same word."""
    return BROKEN.sub("-", JOINED.sub("", _plain(text)))


FORMS = (_plain, _unbroken)  # the plain form keeps the hyphen an excerpt begins or ends with, as in BBB-


def _occurs(needle: str, text: str) -> bool:
    """Whether needle occurs in text and neither begins nor ends inside a number of it."""
    head = ""
    if STARTS_A_NUMBER.match(needle):
        head = NOT_AFTER_NUMBER + (NOT_AFTER_GROUP_COMMA if STARTS_A_GROUP.match(needle) else "")
    tail = NOT_BEFORE_NUMBER if ENDS_A_NUMBER.search(needle) else ""
    return bool(needle) and re.search(head + re.escape(needle) + tail, text) is not None


def _read_utf8(path: Path) -> str | None:
    """The file's text, or None when it is missing, unreadable, not UTF-8 or no regular file (a pipe would never end),
    or when its path cannot be opened at all (a NUL raises ValueError, a lone surrogate UnicodeEncodeError, which is a
    ValueError too)."""
    try:
        return path.read_text(encoding="utf-8") if path.is_file() else None
    except (OSError, ValueError):
        return None


def _stays_inside(text_path: str) -> bool:
    """Whether a text_path, read from the spec folder, names a place in it. The text alone decides, by the rules of
    Windows, which cover every system's: only looking at a path such as //server/share would already open it."""
    path = PureWindowsPath(text_path)
    return not path.anchor and ".." not in path.parts


@dataclass(frozen=True)
class ExtractIndex:
    """texts maps an input id to the text extracted from that input, as extracted."""
    texts: Mapping[str, str]
    _folded: Mapping[str, tuple[str, ...]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        folded = MappingProxyType({input_id: tuple(form(text) for form in FORMS)
                                   for input_id, text in self.texts.items()})
        object.__setattr__(self, "_folded", folded)

    @classmethod
    def from_texts(cls, texts: Mapping[str, str]) -> "ExtractIndex":
        """An index over a read-only copy of texts."""
        return cls(texts=MappingProxyType(dict(texts)))

    @classmethod
    def for_spec(cls, spec: Spec) -> "ExtractIndex | None":
        """An index over the text of each input that names a text_path, read relative to the spec root, or None when
        no input names one. A text_path that cannot be opened or read as UTF-8, or that leaves the spec folder, is left
        out of the index, so rule U-N2 warns that its input has no extracted text and says to run extract.py on it."""
        inputs = spec.deck.get("inputs")
        named = [entry for entry in (inputs if isinstance(inputs, (list, tuple)) else ())
                 if isinstance(entry, Mapping) and isinstance(entry.get("id"), str)
                 and isinstance(entry.get("text_path"), str) and entry["text_path"]]
        if not named:
            return None
        read = {entry["id"]: _read_utf8(spec.root / entry["text_path"]) for entry in named
                if _stays_inside(entry["text_path"])}
        return cls.from_texts({input_id: text for input_id, text in read.items() if text is not None})

    def contains(self, input_id: str, excerpt: str) -> bool:
        """Whether the excerpt occurs in the text of input_id once one of FORMS has folded both, so soft hyphens, line
        breaks, no-break spaces, dashes, ligatures, the grouping spaces of a figure and a word broken at a line end do
        not hide it. An excerpt that begins or ends with a digit, or with a point or comma beside a digit, must not
        begin or end inside a number of the text, so "2.0 million" is not found in "$12.0 million" and "grew to 15." is
        not found in "grew to 15.3 ships". A comma joins digits into one number only before a group of exactly three,
        so "rode 18" is not found in "rode 18,900" while "48.5" is found in the csv row "2024,48.5,44.1". An edge that
        is a letter may touch digits, and so may a point or comma with no digit beside it in the excerpt, so "of $48.5
        million." is found in "of $48.5 million.4", where an endnote digit follows the full stop. False for an input
        with no text and for a blank excerpt."""
        return any(_occurs(form(excerpt), text) for form, text in zip(FORMS, self._folded.get(input_id, ())))
