"""Number tokens: value formatting, token rendering, numerals in text and figures in PDF excerpts."""
import time

import pytest

FORMAT_TABLE = (
    ((58, "%", None), "58%"),
    ((3.2, "pp", 1), "3.2 pp"),
    ((2.4, "x", 1), "2.4x"),
    ((18.9, "$M", 1), "$18.9M"),
    ((1.25, "$B", 2.0), "$1.25B"),
    ((18900, "$", 0), "$18,900"),
    ((4.2, "years", 1), "4.2 years"),
    ((-4.2, "%", 1), "-4.2%"),
    ((0, "%", None), "0%"),
    ((1234567, "", 0), "1,234,567"),
    ((0.5, "years", 1), "0.5 years"),
    ((12, "€M", 0), "€12M"),
)
# Thousands separators follow the absolute value (at least 10000), not the rounded figure
THOUSANDS_EDGES = (
    ((9999.96, "%", 1), "10000.0%"),
    ((9999.5, "", 0), "10000"),
    ((-9999.5, "$", 0), "-$10000"),
    ((10000, "", 0), "10,000"),
    ((-10000, "%", None), "-10,000%"),
)
# The Rules paragraph beyond the table: ties round half away from zero on the value's shortest decimal form, as a
# spreadsheet cell shows them; 1 decimal by default for a value that is not whole; the other currency prefixes and
# suffixes; a bare M glued to the number; a negative that rounds to zero; more digits than decimal's default precision
FORMAT_EDGES = (
    ((2.5, "%", 0), "3%"),
    ((18.95, "$M", 1), "$19.0M"),
    ((-2.5, "", 0), "-3"),
    ((18.94, "$M", None), "$18.9M"),
    ((12, chr(0xA3) + "M", 0), chr(0xA3) + "12M"),
    ((3.5, chr(0xA5) + "B", 1), chr(0xA5) + "3.5B"),
    ((450, "$K", 0), "$450K"),
    ((3.2, "M", 1), "3.2M"),
    ((-0.04, "%", 1), "0.0%"),
    ((1e30, "", 0), "1" + ",000" * 10),
    ((0.285 * 100, "%", 0), "29%"),  # 28.499999999999996 in floats, which a spreadsheet cell shows as 28.5
    ((28.000000000000004, "years", None), "28 years"),
    ((1234567890123456789, "", 0), "1,234,567,890,123,456,789"),  # a whole number keeps every digit
)
# How a numeral reads beside punctuation: a hyphen after a finished value, one in parentheses too, or in +/-, is a range
# and not a minus; any other hyphen before a number is a minus, also after a word in parentheses. Letters before a
# currency sign name the currency and are not read. A dot after a letter, a value or a closing parenthesis ends a
# sentence or an abbreviation; any other dot before a digit starts a fraction; and a second dot, as in 1.2.3, starts no
# numeral.
PUNCTUATED = (
    ("15%-35%", (("15%", 15.0), ("35%", 35.0))), ("(15%)-35%", (("15%", 15.0), ("35%", 35.0))),
    ("(net)-$8.8M", (("-$8.8M", -8.8),)), ("($3.2M)-$12.0M", (("$3.2M", 3.2), ("$12.0M", 12.0))),
    ("(2.4x)-3.5x (8)-9", (("2.4x", 2.4), ("3.5x", 3.5), ("8", 8.0), ("9", 9.0))),
    ("15%" + chr(0x2011) + "35%", (("15%", 15.0), ("35%", 35.0))), ("+/-15%", (("15%", 15.0),)),
    ("15%/-4.2%", (("15%", 15.0), ("-4.2%", -4.2))), ("15%--4.2%", (("15%", 15.0), ("-4.2%", -4.2))),
    ("15% -4.2% (-3)", (("15%", 15.0), ("-4.2%", -4.2), ("-3", -3.0))),
    (chr(0x5E02) + "-4.2%", (("-4.2%", -4.2),)),
    ("$3.2M-$12.0M", (("$3.2M", 3.2), ("$12.0M", 12.0))), ("-$4", (("-$4", -4.0),)),
    ("US$3.2M a year", (("$3.2M", 3.2),)), ("A$2030", (("$2030", 2030.0),)),
    (".5 points", ((".5", 0.5),)), ("-.5 to $.75M", (("-.5", -0.5), ("$.75M", 0.75))), ("(.75%)", ((".75%", 0.75),)),
    ("approx.40% and No.7", (("40%", 40.0), ("7", 7.0))), ("caf\u00e9.40%...50%", (("40%", 40.0), ("50%", 50.0))),
    ("15%.35% (3).4", (("15%", 15.0), ("35%", 35.0), ("3", 3.0), ("4", 4.0))),
    ("1.2.3, 12.05.2026", (("1.2", 1.2), ("12.05", 12.05))), ("v1.2.3", (("v1.2", None),)),
)
# Linear time: a long run of letters, and many numerals in one text, each take well under this many seconds
LINEAR_SECONDS = 1.0
POINTS = {"pb_b": {"id": "pb_b", "label": "Payback of option B", "value": 4.2, "unit": "years", "decimals": 1}}


def _numbers():
    from ucd.spec import numbers
    return numbers


@pytest.mark.parametrize("args, expected", FORMAT_TABLE, ids=[row[1] for row in FORMAT_TABLE])
def test_format_value_table(args, expected):
    format_value = _numbers().format_value
    assert format_value(*args) == expected
    assert [format_value(*edge) for edge, _ in THOUSANDS_EDGES] == [shown for _, shown in THOUSANDS_EDGES]
    assert [format_value(*edge) for edge, _ in FORMAT_EDGES] == [shown for _, shown in FORMAT_EDGES]


def test_render_text_replaces_tokens_next_to_punctuation():
    numbers = _numbers()
    assert numbers.render_text("pays back in {pb_b}.", POINTS) == "pays back in 4.2 years."
    assert numbers.render_text("({pb_b}), then {pb_b}!", POINTS) == "(4.2 years), then 4.2 years!"
    assert numbers.render_text("no tokens {Here} or {}", POINTS) == "no tokens {Here} or {}"
    body = {"title": "{pb_b} beats {capex_b}", "rows": [{"data_ref": "rev_25"}, ["{pb_b}", {"data_ref": "capex_b"}]],
            "notes": ("{opex} and {Here}",), "data_ref": None}
    assert numbers.refs_in(body) == ("pb_b", "capex_b", "rev_25", "opex")
    assert numbers.refs_in("pays back in {pb_b}.") == ("pb_b",)


def test_unknown_token_raises():
    numbers = _numbers()
    with pytest.raises(numbers.UnknownToken) as raised:
        numbers.render_text("pays back in {pb_b} after {capex_b}", POINTS)
    assert raised.value.name == "capex_b"
    assert "capex_b" in str(raised.value)


def test_numerals_classifies_years_quarters_and_numbers():
    numbers = _numbers()
    found = numbers.numerals("Q3 2026 saves $18.9M")
    assert [n.kind for n in found] == ["quarter", "year", "number"]
    assert [n.text for n in found] == ["Q3", "2026", "$18.9M"]
    assert found[1].value == 2026
    assert found[2].value == 18.9
    mixed = numbers.numerals("FY26 cut cost by -4.2% to 1,234,567 on route A7, a 2.4x gain")
    assert [n.kind for n in mixed] == ["label", "number", "number", "label", "number"]
    assert [n.value for n in mixed if n.kind == "number"] == [-4.2, 1234567.0, 2.4]
    full_width, arabic_indic = chr(0xFF14) + chr(0xFF12), chr(0x0664) + chr(0x0662)
    for digits in (full_width, arabic_indic):
        assert numbers.numerals(digits + " crew") == (numbers.Numeral("42", 42.0, "number"),)
    assert numbers.label_literals("Phase " + chr(0xFF12)) == ("2",)
    assert [(n.text, n.kind) for n in numbers.numerals("by 2100")] == [("2100", "year")]
    assert [(n.text, n.kind) for n in numbers.numerals("by 2101")] == [("2101", "number")]
    assert [(n.kind, n.value) for n in numbers.numerals("2022-2026")] == [("year", 2022.0), ("year", 2026.0)]
    for sign in map(chr, (0x20B9, 0x20A9, 0x20BD, 0x20BA, 0x20AA, 0x20AB, 0x20A6, 0x20B1, 0x0E3F)):
        assert [(n.text, n.kind) for n in numbers.numerals(sign + "2000")] == [(sign + "2000", "number")]
        assert numbers.label_literals(sign + "2000") == ()
    assert [n.value for n in numbers.numerals("a 5x10 grid")] == [5.0, 10.0]
    for text, read in PUNCTUATED:
        assert tuple((n.text, n.value) for n in numbers.numerals(text)) == read, text
    assert numbers.label_literals("+/-Q3, .5, Phase .5, No.2030") == ("Q3", "2030")
    assert numbers.label_literals("9" * 5000) == ()
    # the currency sign and the scale letter of a unit, which two numbers must share to stand side by side
    for unit, scale in (("$M", ("$", "M")), ("M", ("", "M")), (chr(0x20A9) + "B", (chr(0x20A9), "B")), ("$", ("$", "")),
                        ("%", ("", "")), ("months", ("", "")), ("", ("", ""))):
        assert numbers.unit_scale(unit) == scale, unit
    for text in ("aOption 2", "02030", "Step 12,000 passengers", "Phase 1,500 crew"):
        assert numbers.label_literals(text) == ()
    started = time.perf_counter()
    assert numbers.numerals("a" * 15000) == ()
    assert len(numbers.label_literals(" ".join(["Step 7"] * 10000))) == 10000
    assert time.perf_counter() - started < LINEAR_SECONDS


def test_normalise_folds_pdf_quirks():
    normalise = _numbers().normalise
    assert normalise("short\nroutes") == "short routes"
    assert normalise("\u22123% to \u20135% or \u20147%") == "-3% to -5% or -7%"
    assert normalise("\ufb01xed \ufb02eet") == "fixed fleet"
    assert normalise("elec\u00ad\n  tric ferries") == "electric ferries"
    assert normalise("  $18.9\u00a0million\u202fa\tyear \r\n") == "$18.9 million a year"
    assert normalise(chr(0xFF14) + chr(0xFF12)) == "42"
    assert normalise(chr(0x0664) + chr(0x0662)) == "42"
    assert normalise("m" + chr(0xB2)) == "m" + chr(0xB2)
    assert normalise("sta%s e%scient o%sine" % (chr(0xFB00), chr(0xFB03), chr(0xFB04))) == "staff efficient offline"
    assert normalise("2019%s2021 non%sstop 1%s2" % (chr(0x2010), chr(0x2011), chr(0x2012))) == "2019-2021 non-stop 1-2"
    quoted = "the company%ss %splan%s and %sfleet%s" % (chr(0x2019), chr(0x201C), chr(0x201D), chr(0x2018), chr(0x2019))
    assert normalise(quoted) == "the company's \"plan\" and 'fleet'"


def test_excerpt_numbers_handles_pdf_quirks():
    numbers = _numbers()
    assert numbers.excerpt_numbers("cost (4.2) million") == ((-4.2, -4200000.0),)
    assert numbers.excerpt_numbers("$18.9 million") == ((18.9, 18900000.0),)
    assert numbers.excerpt_numbers("$18.9M") == ((18.9, 18900000.0),)
    assert numbers.excerpt_numbers("18,900") == ((18900.0, 18900.0),)
    assert numbers.excerpt_numbers("\u22123%") == ((-3.0, -3.0),)
    loss = "a loss of \u2212$4.2\u00a0million in 2025"
    assert numbers.excerpt_numbers(loss) == ((-4.2, -4200000.0), (2025.0, 2025.0))
    assert numbers.value_in_excerpt(-4.2, "$M", "cost (4.2) million") is True
    assert numbers.value_in_excerpt(18900, "$", "18,900") is True
    assert numbers.value_in_excerpt(19.9, "$M", "$18.9M") is False
    assert numbers.excerpt_numbers("$18.9 Million") == ((18.9, 18900000.0),)
    assert numbers.excerpt_numbers("$18.9 MILLION") == ((18.9, 18900000.0),)
    assert numbers.excerpt_numbers("$1.3 Billion") == ((1.3, 1300000000.0),)
    grouped = chr(0x202F).join(("48", "500", "000"))
    assert numbers.excerpt_numbers(grouped) == ((48500000.0, 48500000.0),)
    assert numbers.value_in_excerpt(48500000, "$", grouped) is True
    for space in (chr(0xA0), chr(0x2009)):
        assert numbers.excerpt_numbers(space.join(("1", "234", "567"))) == ((1234567.0, 1234567.0),)
        assert numbers.excerpt_numbers(space.join(("2019", "2021"))) == ((2019.0, 2019.0), (2021.0, 2021.0))
        assert numbers.excerpt_numbers(space.join(("7", "2025"))) == ((7.0, 7.0), (2025.0, 2025.0))
    assert numbers.excerpt_numbers("48 500 000") == ((48.0, 48.0), (500.0, 500.0), (0.0, 0.0))
    sailed, riders = "In 2019" + chr(0xA0) + "450 vessels sailed", "$18.9" + chr(0xA0) + "500 riders"
    assert numbers.excerpt_numbers(sailed) == ((2019.0, 2019.0), (450.0, 450.0))
    assert numbers.excerpt_numbers(riders) == ((18.9, 18.9), (500.0, 500.0))
    assert numbers.excerpt_numbers("18,900" + chr(0xA0) + "450 riders") == ((18900.0, 18900.0), (450.0, 450.0))
    assert numbers.value_in_excerpt(450, "", sailed) is True
    nbsp = chr(0xA0)
    assert numbers.excerpt_numbers("In Q3" + nbsp + "450 vessels sailed") == ((450.0, 450.0),)
    assert numbers.excerpt_numbers("CO2" + nbsp + "500 tonnes") == ((500.0, 500.0),)
    assert numbers.value_in_excerpt(450, "", "In 2019, Q3" + nbsp + "450 vessels sailed") is True
    assert numbers.excerpt_numbers(nbsp.join(("2019", "450", "600"))) == ((2019.0, 2019.0), (450.0, 450.0),
                                                                        (600.0, 600.0))
    for dash in ("-", chr(0x2010), chr(0x2011), chr(0x2012), chr(0x2013)):
        assert numbers.excerpt_numbers("2019" + dash + "20" + nbsp + "450 vessels") == ((2019.0, 2019.0), (20.0, 20.0),
                                                                                       (450.0, 450.0))
    assert numbers.excerpt_numbers("at 10:30" + nbsp + "450 riders") == ((10.0, 10.0), (30.0, 30.0), (450.0, 450.0))
    assert numbers.excerpt_numbers("-1" + nbsp + "500") == ((-1500.0, -1500.0),)
    # join_grouped is the join itself, which extract.py and ExtractIndex apply before normalise
    assert numbers.join_grouped("fleet cost 48" + nbsp + "500" + chr(0x202F) + "000 in 2019" + nbsp + "450") == (
        "fleet cost 48500000 in 2019" + nbsp + "450")
    boats = "there were" + chr(0xA0) + "500 boats"
    assert numbers.excerpt_numbers(boats) == ((500.0, 500.0),)
    assert numbers.value_in_excerpt(500, "", boats) is True
    assert numbers.excerpt_numbers("12 months") == ((12.0, 12.0),)
    assert numbers.excerpt_numbers("5 boats") == ((5.0, 5.0),)
    assert numbers.excerpt_numbers("route A7 and CO2") == ()
    assert numbers.value_in_excerpt(5000, "$M", "5 boats") is False
    for text in ("$1.2 billion", "$1.2bn"):
        assert numbers.excerpt_numbers(text) == ((1.2, 1200000000.0),)
    for text in ("450 thousand", "450k"):
        assert numbers.excerpt_numbers(text) == ((450.0, 450000.0),)
    for value, unit, text in ((18.9, "$M", "$18,900,000"), (1200, "$M", "$1.2 billion"), (1200, "$M", "$1.2bn"),
                              (0.45, "$M", "450 thousand"), (0.45, "$M", "450k"), (1.2, "$M", "$1.23 million"),
                              (40, "%", "40.4%"), (0, "", "there were no accidents")):
        assert numbers.value_in_excerpt(value, unit, text) is True
    assert numbers.value_in_excerpt(1.2, "$M", "$1.26 million") is False
    assert numbers.value_in_excerpt(2, "x", "revenue doubled") is None
    # a figure with a scale word holds a value only in that scale, unless the script does not know the unit's own
    for unit in ("$B", "$K", "$", "K", "B", "%", "x", ""):
        assert numbers.value_in_excerpt(3.2, unit, "for $3.2 million per year") is False, unit
    for value, unit, text in ((3.2, "$M", "for $3.2 million"), (26.7, "million units", "26.7 million units"),
                              (48, "$M", "Revenue ($M) 48"), (35, "%", "by 35 percent"), (1.2, "$T", "$1.2 trillion"),
                              (12, "million yen", "12 million yen"), (12, "K", "12 of them, in thousands"),
                              (3.2, "$M", "a $3.2-million lease"), (3200000, "$", "a $3.2-million lease"),
                              (3.2, "$M", "$3.2 mln"), (25, "$", "sells a $25 T-shirt"), (25, "$", "a $25 B2B fee"),
                              (40, "", "sells 40 T-shirts a day"), (9, "$", "a fee of $9 K-12 pupils pay"),
                              (5, "", "a 5-mm gap")):
        assert numbers.value_in_excerpt(value, unit, text) is True, (value, unit, text)
    # a hyphen may stand before a scale word, and a letter is a scale where nothing is written on to it
    for value, unit, text in ((3.2, "$B", "a $3.2-million lease"), (3.2, "$", "a $3.2-million lease"),
                              (3.2, "$M", "$3.2 bln"), (3.2, "$B", "$3.2M-a-year"), (18.9, "$B", "$18.9 M in 2025"),
                              (18.9, "$B", "(up to $18.9 M)"), (12, "$B", "a cost of $12 M-15 M"),
                              (12, "$M", "a cost of $12 B-15 B"), (3.2, "$M", "$3.2B-a-year"),
                              (48.5, "$B", "revenue of $48.5 M-a record"), (3.2, "$B", "$3.2 M1 in 2025")):
        assert numbers.value_in_excerpt(value, unit, text) is False, (value, unit, text)
    # what the script doubts in a figure it found: a percentage for a value that is none, and a negative
    for value, unit, text, doubt in ((48.5, "$M", "rose 48.5%", "percent"), (12, "years", "12 per cent", "percent"),
                                     (12, "years", "12% over 12 years", None), (35, "%", "by 35 percent", None),
                                     (3, "pp", "up 3%", None), (3, "percentage points", "up 3%", None),
                                     (4.2, "$M", "net income (4.2)", "negative"), (-4.2, "$M", "(4.2)", None),
                                     (4.2, "$M", "from (4.2) to 4.2", None), (4.2, "$M", "nothing", None),
                                     (4.2, "$M", "net income ($4.2) million", "negative"),
                                     (4.2, "$M", "a loss of -$4.2 million", "negative"),
                                     (4.2, "$M", "net income ($4.2M)", None), (15, "%", "10%-15% a year", None),
                                     (12, "%", "moves +/-12% a year", None),
                                     *((3, unit, "up 3 percentage points", None)
                                       for unit in ("pts", "ppts", "p.p.", "pp a year", "pct")),
                                     (3, "parts", "up 3 percent", "percent")):
        assert numbers.excerpt_doubt(value, unit, text) == doubt, (value, unit, text)
    # the currency and scale of a unit stand at its start, as a letter or a word, whatever it counts them by
    for unit, parts in (("$M", ("$", "M")), ("$M a year", ("$", "M")), ("$ per passenger", ("$", "")),
                        ("$/passenger", ("$", "")), ("$ million", ("$", "M")), ("million", ("", "M")),
                        ("Billion yen", ("", "B")), ("k", ("", "K")), ("%", ("", "")), ("$ millions", ("$", "M")),
                        ("$bn", ("$", "B")), ("thousands", ("", "K")), ("mn a year", ("", "M")), ("Boats", ("", "")),
                        ("miles", ("", "")), ("B2B clients", ("", "")), ("", ("", ""))):
        assert numbers.unit_scale(unit) == parts, unit
    # two units are one when only the wording differs
    for one, other, same in (("branch", "branches", True), ("bus", "buses", True), ("movie", "movies", True),
                             ("ferry", "ferries", True), ("class", "classes", True), ("child", "children", True),
                             ("person", "people", True), ("percent", "%", True), ("$ million", "$M", True),
                             ("Per cent of sales", "% of sales", True), ("tons", "tonnes", False),
                             ("ships", "sites", False), ("$M a year", "$M", False), ("pp", "%", False),
                             ("s", "", False), ("t CO2", "t CO2e", False), ("man-hour", "man-hours", True),
                             ("million", "millions", True)):
        assert (numbers.unit_words(one) == numbers.unit_words(other)) is same, (one, other)
    # a name in sentence case shows which of its numbers are counts; with capitals throughout, nothing tells them apart
    for name, found in (("Win 3 of 4 bids", ("3", "4")), ("Terminal 5 Expansion", ()), ("Phase 2 slips", ())):
        assert numbers.quantities(name, counts=True) == found and numbers.quantities(name) == (), name
