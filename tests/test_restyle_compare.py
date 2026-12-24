"""How restyle mode compares an old deck with the new one: what it reads as a number in tables, charts and ranges, when
a new slide counts as showing it, and which way its sign goes."""
import json

import pytest

from test_restyle import OLD_TEXT, _figures, _one, _restyled, _set

NAMES = _set("/meta/names", ["Pier 9"], "add")


@pytest.mark.parametrize("line, expected", [
    ("Margin of 5-10% and capex of $10-15 million", [(5, "%"), (10, "%"), (10, "$M"), (15, "$M")]),
    ("From $4 to $6 million", [(4, "$M"), (6, "$M")]), ("$900K-1.2M", [(900, "$K"), (1.2, "$M")]),
    ("Revenue fell 40% to $3.2 million", [(40, "%"), (3.2, "$M")]),  # no range: a share and a sum of money
    ("From 200MW to $3 million, then $5 to 10%", [(200, "MW"), (3, "$M"), (5, "$"), (10, "%")]),
    ("Games of the 3DS on 5G", []),
    ("100 billion yen", [(100, "\u00a5B")]),
    ("(3.4%)", [(-3.4, "%")]), ("($4.2m)", [(-4.2, "$M")]), ("(1,234)", [(-1234, "")]), ("(3.4)%", [(-3.4, "%")]),
    ("Riders 360 (38%)", [(360, ""), (38, "%")]),  # an aside is no loss
    ("Riders in 2024/25, 3Q24, 1H25, FY24/25 and Jan-23: 44%", [(44, "%")]),
    ("On 31 March 2026 or 31.03.2026: 7 ships", [(7, "")]),
    ("48\u00a0500\u00a0000 riders", [(48500000, "")]),
])
def test_ranges_losses_and_periods(line, expected):
    assert [(value, unit) for _, value, unit in _figures(_one(line))] == expected


@pytest.mark.parametrize("rows, expected", [
    (("Route | Riders", "North | 2000", "South | 1980"), [2000, 1980]),
    (("Terminal | Opened", "North | 2000", "South | 1980"), []),
    (("Route | 2024 | 2025", "North | 41 | 43"), [41, 43]),
    (("Built | 1998", "Riders | 1950"), [1950]),
])
def test_a_table_tells_years_from_data(rows, expected):
    assert [value for _, value, _ in _figures(_one(*rows, name="Table"))] == expected


def test_a_chart_gives_its_values_and_the_words_of_its_names():
    slide = _one("Riders up 5%: 18-24 = 1950; Jan 2025 = 40; Top 3 routes = 12", name="Chart")
    assert _figures(slide) == [("5%", 5, "%"), ("3", 3, ""), ("1950", 1950, ""), ("40", 40, ""), ("12", 12, "")]
    assert _figures(_one("Values behind the shares: Units: Handheld = 120; TV = 60", name="Chart")) == []
    assert _figures(_one("Label: up 63% on plan", name="Chart")) == [("63%", 63, "%")]


def _finds(folder, old, value, unit, decimals=None, label="Seen", more=(), **extra):
    """The messages of U-S4 when old slide 3 holds the line and the new slide shows one data point."""
    point = {"id": "seen", "label": label, "value": value, "unit": unit, "period": "2025", "source_id": "src-case",
             "excerpt": old, **({} if decimals is None else {"decimals": decimals}), **extra}
    found = _restyled(folder, [NAMES, _set("/restyle/slides/2/dropped", []), _set("/data_points/-", point, "add"),
                               _set("/slides/1/source", "Source: old deck, {seen}"), *more], "[s3/Chart]\n" + old)
    return [message for rule, _, message in found if rule == "U-S4"]


@pytest.mark.parametrize("old, value, unit, decimals, shown", [
    ("Debt $4.5 million", 4.5, "$ billion", None, False),  # a scale in words is compared too
    ("Debt $4.5 million", 4500, "$K", None, True),
    ("Debt $4.5 million", 4.5, "\u20acM", None, False),
    ("Ratio 1.4x", 1.4, "x", 0, False), ("Share 0.4%", 0.4, "%", 0, False),  # what is printed counts: 1x and 0%
    ("Share 12%", 12, "bps", None, False), ("Spread 12 bps", 12, "%", None, False),
    ("Riders: North = 1.26", 1.26, "", 1, True), ("Riders: North = 1.26", 1.3, "", None, True),
    ("Riders: North = 0.44", 0.4, "", None, True), ("Riders: North = 0.14", 0.1, "", None, False),
    ("Riders 1.26", 1.3, "", None, False),  # a typed number is shown as it stands, or within a hundredth
    ("Revenue 4,512", 4.512, "$K", None, True),  # the table's title may give the scale
])
def test_a_number_is_shown_when_the_slide_prints_it(tmp_path, old, value, unit, decimals, shown):
    missing = [message for message in _finds(tmp_path / "a", old, value, unit, decimals) if "does not" in message]
    assert missing == [] if shown else len(missing) == 1, missing


def test_a_point_moved_to_another_scale_shows_its_base(tmp_path):
    raw = _set("/data_points/-", {"id": "raw", "label": "Riders", "value": 1260, "unit": "", "period": "2025",
                                  "source_id": "src-case", "excerpt": "Riders 1,260"}, "add")
    [said] = _finds(tmp_path / "a", "Riders 1,260", 1.26, "K", 1, more=[raw])
    assert "shows 1,260" in said  # printed as 1.3K, which is 3% off
    assert _finds(tmp_path / "b", "Riders 1,260", 1.26, "K", 1, more=[raw], calc="raw / 1000") == []
    assert len(_finds(tmp_path / "c", "Riders 1,260", 0.63, "K", 1, more=[raw], calc="raw / 2000")) == 1


def test_a_number_with_the_other_sign_gets_a_warning(tmp_path):
    [said] = _finds(tmp_path / "a", "South | (512)", 512, "")
    assert "shows it with the other sign" in said and "(512)" in said
    assert _finds(tmp_path / "b", "South | (512)", -512, "") == []
    assert _finds(tmp_path / "c", "Fares fell 5%", 5, "%") == []  # the old line says which way it went
    assert _finds(tmp_path / "d", "Fares -5%", 5, "%", label="Fall in fares") == []


def test_a_dropped_number_may_be_written_as_the_old_slide_does(tmp_path):
    text = OLD_TEXT + "\nBuilt in 1950 with 18pp more\n[s3/Table]\nRoute | Riders\nNorth | 1950"
    for k, (dropped, fine) in enumerate((("1950", True), ("18pp", True), ("18 pp", True), ("19pp", False))):
        entries = [{"text": "71.123", "why": "x"}, {"text": "66.5", "why": "x"}, {"text": dropped, "why": "x"}]
        said = [message for rule, _, message in _restyled(
            tmp_path / str(k), [NAMES, _set("/restyle/slides/2/dropped", entries)], text) if rule == "U-S3"]
        assert (said == []) is fine, (dropped, said)


def test_a_number_that_is_shown_is_not_reported_as_left_out(tmp_path):
    from ucd.emit.summary import _dropped
    from ucd.spec.load import load_spec
    text = OLD_TEXT.replace("Harbour Line review", "A lease of $3.2 million or 77 ships")
    _restyled(tmp_path / "a", [NAMES], text)
    assert [entry["text"] for entry in _dropped(load_spec(tmp_path / "a" / "spec")) if entry["old_slide"] == 1] == ["77"]


def test_a_text_that_is_not_the_old_decks_is_refused(tmp_path):
    csv = "Year,Revenue\n2024,71.123\n2025,66.5"
    [said] = [message for rule, _, message in _restyled(tmp_path / "a", [NAMES], csv) if "names no slide" in message]
    assert "in-2.txt" in said
    # a spec whose input lost its text_path, while the list new_spec.py wrote names numbers
    from test_rule_fixtures import _context, _core
    from ucd.spec.load import load_spec
    _restyled(tmp_path / "b", [NAMES, {"op": "remove", "path": "/inputs/1/text_path"}])
    spec = load_spec(tmp_path / "b" / "spec")
    for slides, refused in (([{"title": "Leasing", "numbers": []}], True), ([{"title": "", "numbers": []}], False)):
        (spec.root / "old-deck.json").write_text(json.dumps({"slides": slides}), encoding="utf-8")
        found = _core().run_checks(spec, _context(spec)).findings
        assert any("has no text_path" in finding.message for finding in found) is refused, found
