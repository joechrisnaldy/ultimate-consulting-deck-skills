"""Text measurement: bundled Liberation Sans metrics agree with Arial and wrap like the engine."""
import subprocess
import sys
from pathlib import Path

import pytest

SYSTEM_FONTS = Path("/System/Library/Fonts/Supplemental")
SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "ultimate-consulting-deck" / "scripts"
BUNDLED = SCRIPTS.parent / "assets" / "fonts"
STYLES = ("Regular", "Bold", "Italic", "BoldItalic")
SAMPLES = (
    "Revenue grew faster than costs",
    "Switch the shortest routes first",
    "Harbour Line ferry electrification plan 2026",
    "Capex $18.9M payback in 6.4 years (4.2)",
    "WAVY quick jumpy fox AVATAR Tomato",
)
TWENTY_WORDS = (
    "Short ferry routes should switch first since quick shore charge keeps older boats "
    "moving while crews board every summer night"
)
FONTS_READ = """
import sys
sys.path.insert(0, sys.argv[1])
opened = []
sys.addaudithook(lambda event, args: opened.append(str(args[0])) if event == "open" else None)
from ucd.draw import measure
for bold in (False, True):
    for italic in (False, True):
        measure.width_pt("Ag", 12, bold, italic)
print("PIL" in sys.modules)
for path in sorted({p for p in opened if p.lower().endswith((".ttf", ".otf", ".ttc"))}):
    print(path)
"""


@pytest.fixture
def measure():
    def load():
        from ucd.draw import measure as module
        return module
    return load


def test_matches_system_arial_within_half_percent(measure):
    # measure reads only the four bundled files, never the system fonts, and never imports Pillow
    run = subprocess.run([sys.executable, "-I", "-c", FONTS_READ, str(SCRIPTS)],
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    pil_loaded, *fonts = run.stdout.split("\n")[:-1]
    assert pil_loaded == "False"
    assert {Path(p).resolve() for p in fonts} == {(BUNDLED / f"LiberationSans-{s}.ttf").resolve() for s in STYLES}
    regular = SYSTEM_FONTS / "Arial.ttf"
    bold = SYSTEM_FONTS / "Arial Bold.ttf"
    if not (regular.is_file() and bold.is_file()):
        pytest.skip("system Arial is not installed")
    module = measure()
    arial_regular = module._Font(regular)
    arial_bold = module._Font(bold)
    for text in SAMPLES:
        for size, is_bold, reference in ((12, False, arial_regular), (25, True, arial_bold)):
            ours = module.width_pt(text, size, bold=is_bold)
            theirs = reference.width_pt(text, size)
            assert theirs > 0
            assert abs(ours - theirs) / theirs < 0.005, (text, size, ours, theirs)


def test_twenty_word_title_wraps_to_two_lines_at_25pt_bold_on_12_11in(measure):
    module = measure()
    assert len(TWENTY_WORDS.split()) == 20
    assert module.line_count(TWENTY_WORDS, 12.11, 25, bold=True) == 2
    assert module.wrap_lines(TWENTY_WORDS, 12.11, 25, bold=True) == [
        "Short ferry routes should switch first since quick shore charge keeps",
        "older boats moving while crews board every summer night"]
    # bold is measured: at 10 in this wraps to 2 lines in Regular and 3 in Bold
    assert (module.line_count(TWENTY_WORDS, 10.0, 25), module.line_count(TWENTY_WORDS, 10.0, 25, bold=True)) == (2, 3)
    # spaces at the ends or doubled never make a line of their own, as in the engine's est_lines
    for text in ("Crews board every summer night", "Short ferry routes switch first"):
        exact = module.width_pt(text, 12) / 72.0
        for variant in (text + " ", " " + text, text.replace(" ", "  "), text + "   "):
            assert module.wrap_lines(variant, exact, 12) == [text], variant
        assert len(module.wrap_lines(text, exact - 0.1 / 72.0, 12)) == 2  # a tenth of a point over wraps
    # hard breaks: LF, CRLF, CR, vertical tab and form feed start a paragraph; a tab is a space
    assert module.wrap_lines("Line one\nLine two", 6.0, 12) == ["Line one", "Line two"]
    assert module.wrap_lines("One\r\nTwo\rThree\vFour\fFive", 6.0, 12) == ["One", "Two", "Three", "Four", "Five"]
    assert module.wrap_lines("Bullet one\n\nBullet two", 6.0, 12) == ["Bullet one", "", "Bullet two"]
    assert module.wrap_lines("Capex\t$18.9M\tPayback", 6.0, 12) == ["Capex $18.9M Payback"]
    assert module.words(" Capex\t$18.9M\r\nHarbour\u00a0Line  ") == ["Capex", "$18.9M", "Harbour\u00a0Line"]
    # the text a drawing shows: inside one run a break is a space and other control characters are dropped
    assert module.run_text("One\nTwo\r\nThree\rFour\vFive\fSix") == "One Two Three Four Five Six"
    assert module.run_text("Fleet" + "".join(map(chr, (0, 2, 8, 14, 27, 31, 127))) + "\tplan") == "Fleet\tplan"
    # no XML file can hold U+FFFE, U+FFFF or half of a surrogate pair, so they are dropped too; a whole emoji
    # and the characters next to theirs stay
    for code in (0xD800, 0xDBFF, 0xDC00, 0xDFFF, 0xFFFE, 0xFFFF):
        assert module.run_text("Fleet" + chr(code) + " plan") == "Fleet plan", hex(code)
        assert module.paragraph_text("Fleet" + chr(code) + "\nplan") == "Fleet\nplan", hex(code)
    kept = "Fleet \U0001F6A2" + "".join(map(chr, (0xD7FF, 0xE000, 0xFFFD, 0x10000)))
    assert module.run_text(kept) == kept
    # a string is drawn as paragraphs: CR, CRLF, vertical tab and form feed start one, and each is a clean run
    assert module.paragraph_text("One\r\nTwo\rThree\vFour\fFive\nSix" + chr(7)) == "One\nTwo\nThree\nFour\nFive\nSix"
    assert module.paragraph_text("Lease" + chr(2) * 3 + " now\n\nthen" + chr(127) + " decide") == \
        "Lease now\n\nthen decide"
    # a word wider than the box breaks into pieces that each fill the box as far as they can
    long_word = "W" * 10 + "i" * 20
    pieces = module.wrap_lines(long_word, 1.0, 12)
    assert "".join(pieces) == long_word and len(pieces) >= 2
    assert all(module.width_pt(p, 12) <= 72.0 + 0.01 for p in pieces), pieces
    for piece, rest in zip(pieces, pieces[1:]):
        assert module.width_pt(piece + rest[0], 12) > 72.0 + 0.01, pieces
    assert module.wrap_lines("Harbour " + "W" * 9, 1.0, 12) == ["Harbour", "W" * 6, "W" * 3]


def test_height_grows_with_lines(measure):
    module = measure()
    assert module.LINE == 1.17
    one = module.height_in("Short line", 12.11, 12)
    two = module.height_in(TWENTY_WORDS, 6.0, 12)
    assert module.line_count(TWENTY_WORDS, 6.0, 12) >= 2
    assert two > one
    assert one == pytest.approx(12 * 1.17 / 72.0)
    assert module.height_in("Short line", 12.11, 12, spacing=1.5) == pytest.approx(12 * 1.17 * 1.5 / 72.0)
    assert module.height_in("Line one\nLine two", 6.0, 12) == pytest.approx(2 * 12 * 1.17 / 72.0)
    assert module.height_in(TWENTY_WORDS, 10.0, 25, bold=True) == pytest.approx(3 * 25 * 1.17 / 72.0)
    crews = "Crews board every summer night"
    assert module.height_in(crews + " ", module.width_pt(crews, 12) / 72.0, 12) == pytest.approx(one)


def test_cjk_text_measures_without_error(measure):
    module = measure()
    zero = module.width_pt("0", 12)
    assert zero == pytest.approx(1139 / 2048 * 12)  # the hmtx advance of "0" in Liberation Sans, unitsPerEm 2048
    assert module.width_pt("市場 2026", 12) > 0
    assert module.width_pt("市", 12) == zero  # a missing glyph is measured as the digit 0
    assert module.missing_glyphs("市場") == {"市", "場"}
    assert type(module.missing_glyphs("市場")) is frozenset
    assert module.missing_glyphs("ab市c場 d") == {"市", "場"}
    assert module.width_pt("Zoë €12 \U0001F6A2", 12) > 0
    assert module.missing_glyphs("Zoë €12") == frozenset()
    assert module.missing_glyphs("a\tb\r\nc\u00a0d\u2003e") == frozenset()  # white space is never reported
    # invisible format characters and variation selectors take no width and are never reported
    assert module.width_pt("a\ufe0f\u2060\ufeff\U000E0100", 12) == module.width_pt("a", 12)
    assert module.width_pt("shore\u00adcharging", 12) == module.width_pt("shorecharging", 12)  # mapped, still Cf
    assert module.missing_glyphs("\u2714\ufe0f done\u2060") == {"\u2714"}
