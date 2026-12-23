# Derived from hire-your-mck, (c) 2026 Brian Lee, MIT licence (see LICENSE).
"""Text measurement from the bundled Liberation Sans files (Arial metrics), stdlib only.

Reads head, hhea, hmtx and cmap (formats 4 and 12) with struct. No kerning, no Pillow,
and the system fonts are never searched.
"""
import re
import struct
import unicodedata
from functools import lru_cache
from pathlib import Path

LINE = 1.17
FONT_DIR = Path(__file__).resolve().parents[3] / "assets" / "fonts"
STYLE_FILES = {
    (False, False): "LiberationSans-Regular.ttf",
    (True, False): "LiberationSans-Bold.ttf",
    (False, True): "LiberationSans-Italic.ttf",
    (True, True): "LiberationSans-BoldItalic.ttf",
}
TOLERANCE_PT = 0.01
_BREAKS = str.maketrans({"\r": "\n", "\v": "\n", "\f": "\n", "\t": " "})
_PARAGRAPH_BREAKS = str.maketrans({"\r": "\n", "\v": "\n", "\f": "\n"})
# a line can end after a space, and after a hyphen inside a word, as in Go-live, 24-hour or 2026-27, where the renderer
# breaks too. It does not break after a hyphen that starts a word or stands between a letter and a digit, as in Stage-2
_LINE_BREAK = re.compile(r"(?<= )|(?<=\w-)(?=[^\W\d_])|(?<=\d-)(?=\d)")
# inside one run a break becomes a space; other control characters would show as escape codes, and U+FFFE, U+FFFF and a
# lone surrogate, half of a cut emoji, have no place in an XML file, so they are dropped
_RUN_CLEAN = str.maketrans({**{c: " " for c in "\n\v\f"},
                            **{chr(i): None for i in (*range(0, 9), *range(14, 32), 127, *range(0xD800, 0xE000),
                                                      0xFFFE, 0xFFFF)}})


def _ignorable(char: str) -> bool:
    """Format characters and variation selectors, which draw nothing."""
    code = ord(char)
    return unicodedata.category(char) == "Cf" or 0xFE00 <= code <= 0xFE0F or 0xE0100 <= code <= 0xE01EF


def _tables(data: bytes) -> dict:
    count = struct.unpack_from(">H", data, 4)[0]
    found = {}
    for k in range(count):
        tag, _sum, offset, length = struct.unpack_from(">4sIII", data, 12 + 16 * k)
        found[tag.decode("latin-1")] = (offset, length)
    return found


def _parse_cmap(data: bytes, base: int) -> dict:
    count = struct.unpack_from(">H", data, base + 2)[0]
    chosen = None
    for k in range(count):
        platform, encoding, offset = struct.unpack_from(">HHI", data, base + 4 + 8 * k)
        fmt = struct.unpack_from(">H", data, base + offset)[0]
        rank = {(3, 10, 12): 3, (0, 4, 12): 3, (3, 1, 4): 2, (0, 3, 4): 2}.get((platform, encoding, fmt), 0)
        if rank and (chosen is None or rank > chosen[0]):
            chosen = (rank, base + offset, fmt)
    if chosen is None:
        return {}
    _, start, fmt = chosen
    return _cmap12(data, start) if fmt == 12 else _cmap4(data, start)


def _cmap12(data: bytes, start: int) -> dict:
    groups = struct.unpack_from(">I", data, start + 12)[0]
    mapping = {}
    for k in range(groups):
        first, last, glyph = struct.unpack_from(">III", data, start + 16 + 12 * k)
        for code in range(first, last + 1):
            mapping[code] = glyph + code - first
    return mapping


def _cmap4(data: bytes, start: int) -> dict:
    seg2 = struct.unpack_from(">H", data, start + 6)[0]
    segs = seg2 // 2
    ends = struct.unpack_from(f">{segs}H", data, start + 14)
    starts = struct.unpack_from(f">{segs}H", data, start + 16 + seg2)
    deltas = struct.unpack_from(f">{segs}h", data, start + 16 + 2 * seg2)
    range_pos = start + 16 + 3 * seg2
    offsets = struct.unpack_from(f">{segs}H", data, range_pos)
    mapping = {}
    for k in range(segs):
        for code in range(starts[k], ends[k] + 1):
            if code == 0xFFFF:
                continue
            if offsets[k] == 0:
                glyph = (code + deltas[k]) & 0xFFFF
            else:
                addr = range_pos + 2 * k + offsets[k] + 2 * (code - starts[k])
                glyph = struct.unpack_from(">H", data, addr)[0]
                if glyph:
                    glyph = (glyph + deltas[k]) & 0xFFFF
            if glyph:
                mapping[code] = glyph
    return mapping


class _Font:
    """Advance widths of one TrueType file, in font units scaled by unitsPerEm."""

    def __init__(self, path):
        data = Path(path).read_bytes()
        tables = _tables(data)
        self.units = struct.unpack_from(">H", data, tables["head"][0] + 18)[0]
        n_metrics = struct.unpack_from(">H", data, tables["hhea"][0] + 34)[0]
        hmtx = tables["hmtx"][0]
        self._advances = struct.unpack_from(">" + "Hh" * n_metrics, data, hmtx)[0::2]
        self._cmap = _parse_cmap(data, tables["cmap"][0])
        self._zero = self._advance(self._cmap.get(ord("0"), 0))

    def _advance(self, glyph: int) -> int:
        return self._advances[min(glyph, len(self._advances) - 1)]

    def has(self, char: str) -> bool:
        return ord(char) in self._cmap

    def width_pt(self, text: str, size_pt: float) -> float:
        total = 0
        for char in text:
            if _ignorable(char):
                continue
            glyph = self._cmap.get(ord(char))
            total += self._advance(glyph) if glyph else self._zero
        return total * size_pt / self.units


@lru_cache(maxsize=None)
def _font(bold: bool, italic: bool) -> _Font:
    return _Font(FONT_DIR / STYLE_FILES[(bool(bold), bool(italic))])


def width_pt(text: str, size_pt: float, bold: bool = False, italic: bool = False) -> float:
    """Width of a single run in points; a missing glyph is measured as the digit 0, an invisible one as nothing."""
    return _font(bold, italic).width_pt(text, size_pt)


def missing_glyphs(text: str) -> frozenset[str]:
    """The visible characters of text that the bundled fonts cannot draw."""
    font = _font(False, False)
    return frozenset(c for c in text if not c.isspace() and not _ignorable(c) and not font.has(c))


def run_text(text: str) -> str:
    """The text one run shows when drawn: CR, CRLF, LF, vertical tab and form feed become a space, and the other
    control characters but the tab, U+FFFE, U+FFFF and lone surrogates are dropped."""
    return text.replace("\r\n", "\n").replace("\r", "\n").translate(_RUN_CLEAN)


def paragraph_text(text: str) -> str:
    """The text a string shows when drawn as paragraphs: CR, CRLF, LF, vertical tab and form feed start a new
    paragraph, each paragraph is cleaned as a run, and the paragraphs are joined with LF."""
    return "\n".join(run_text(p) for p in text.replace("\r\n", "\n").translate(_PARAGRAPH_BREAKS).split("\n"))


def _paragraphs(text: str) -> list[list[str]]:
    """Paragraphs as the pieces a line can break between, each with the space after it: CR, CRLF, vertical tab and
    form feed break a paragraph, a tab is a space, and extra spaces are dropped."""
    lines = text.replace("\r\n", "\n").translate(_BREAKS).split("\n")
    return [_LINE_BREAK.split(" ".join(word for word in line.split(" ") if word)) for line in lines]


def words(text: str) -> list[str]:
    """The words wrap_lines places, in order. A word that can break after its hyphens counts as the pieces between
    them: Go- and live."""
    return [piece.rstrip(" ") for paragraph in _paragraphs(text) for piece in paragraph if piece]


def _fitting_prefix(word: str, limit: float, size_pt: float, bold: bool) -> int:
    """Length of the longest start of word that fits in limit points; at least one character."""
    total = 0.0
    for n, char in enumerate(word, 1):
        total += width_pt(char, size_pt, bold)
        if total > limit + TOLERANCE_PT:
            return max(1, n - 1)
    return len(word)


def wrap_lines(text: str, width_in: float, size_pt: float, bold: bool = False) -> list[str]:
    """Greedy word wrap into lines no wider than width_in, breaking at spaces and after the hyphens inside words; a
    piece longer than a line breaks where the line is full."""
    limit = width_in * 72.0
    lines = []
    for paragraph in _paragraphs(text):
        current, current_w = "", 0.0
        for piece in paragraph:
            w = width_pt(piece.rstrip(" "), size_pt, bold)
            if current and current_w + w > limit + TOLERANCE_PT:
                lines.append(current.rstrip(" "))
                current, current_w = "", 0.0
            while not current and w > limit + TOLERANCE_PT and len(piece.rstrip(" ")) > 1:
                cut = _fitting_prefix(piece, limit, size_pt, bold)
                lines.append(piece[:cut])
                piece = piece[cut:]
                w = width_pt(piece.rstrip(" "), size_pt, bold)
            current += piece
            current_w += width_pt(piece, size_pt, bold)
        lines.append(current.rstrip(" "))
    return lines


def line_count(text: str, width_in: float, size_pt: float, bold: bool = False) -> int:
    return len(wrap_lines(text, width_in, size_pt, bold))


def height_in(text: str, width_in: float, size_pt: float, bold: bool = False, spacing: float = 1.0) -> float:
    """Height in inches of the wrapped text at the engine's line factor."""
    return line_count(text, width_in, size_pt, bold) * size_pt * LINE * spacing / 72.0
