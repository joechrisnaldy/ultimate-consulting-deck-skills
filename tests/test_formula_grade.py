"""Formula and grade, ported from hire-your-mck: a calc becomes a live Excel formula, and each number gets a grade."""
import json
from pathlib import Path

import pytest

CELLS = {"pl1": "C4", "us1": "C5"}
SOURCES = [
    {"id": "src-case", "kind": "case", "name": "Made-up ferry case", "input_id": "in-1"},
    {"id": "src-calc", "kind": "derived", "name": "Team calculation"},
]
WEB_SOURCES = (
    {"id": "src-t1", "kind": "web", "name": "Made-up port authority report", "tier": "T1"},
    {"id": "src-t2", "kind": "web", "name": "Made-up ferry survey", "tier": "T2"},
    {"id": "src-t3", "kind": "web", "name": "Made-up travel blog", "tier": "T3"},
    {"id": "src-web", "kind": "web", "name": "Made-up forum post"},
    {"id": "src-saved", "kind": "web", "name": "Made-up port notice, saved as text", "tier": "T1", "input_id": "in-2"},
    {"id": "src-user", "kind": "user_provided", "name": "Made-up team notes", "input_id": "in-1"},
)
VALUES = {"pl1": 2.0, "us1": 3.5}


def _formula():
    from ucd.spec import formula
    return formula


def _grade():
    from ucd.spec import grade
    return grade.grade


def _point(point_id: str, source_id: str, **extra) -> dict:
    return dict({"id": point_id, "label": point_id, "value": 4.5, "unit": "$M", "source_id": source_id}, **extra)


def _spec(tmp_path: Path, points: list, extra_sources: tuple = ()):
    """A one-file spec holding these data points, SOURCES and extra_sources, loaded the way the skill loads it."""
    from ucd.spec.load import load_spec
    folder = tmp_path / "deck"
    folder.mkdir()
    document = {"spec_version": "1.0", "meta": {"mode": "case"}, "slides": [], "data_points": points,
                "sources": SOURCES + list(extra_sources)}
    (folder / "deck.json").write_text(json.dumps(document), encoding="utf-8")
    return load_spec(folder / "deck.json")


def test_formula_rejects_typed_cell_reference():
    formula = _formula()
    with pytest.raises(ValueError, match="not a data point id"):
        formula.excel_formula("C5-pl1", CELLS)
    with pytest.raises(ValueError, match="cannot use"):
        formula.excel_formula("C6 * 1", CELLS)
    with pytest.raises(ValueError):
        formula.calc_value("C5-pl1", {"pl1": 2.0, "us1": 3.5})
    for calc in ("pl1 ** 2", "pl1 // 2", "100 (us1 - pl1)", "+pl1", "(pl1)(us1)", "us1-pl1"):
        with pytest.raises(ValueError, match="cannot use"):
            formula.excel_formula(calc, CELLS)
        with pytest.raises(ValueError, match="cannot use"):
            formula.calc_value(calc, VALUES)
    nested = "(" * 201 + "pl1" + ")" * 201
    with pytest.raises(ValueError, match="not a formula"):
        formula.calc_value(nested, VALUES)
    assert formula.calc_value("pl1" + " " * 497, VALUES) == 2.0
    for calc in ("pl1" + " " * 498, "-" * 6000 + "pl1"):
        with pytest.raises(ValueError, match="at most 500 characters"):
            formula.excel_formula(calc, CELLS)
        with pytest.raises(ValueError, match="at most 500 characters"):
            formula.calc_value(calc, VALUES)


def test_formula_builds_excel_formula_from_ids():
    formula = _formula()
    assert formula.excel_formula("(us1 - pl1) * 100", CELLS) == "=(C5-C4)*100"
    assert formula.excel_formula("us1 \u00d7 2 \u2212 pl1", CELLS) == "=C5*2-C4"
    assert formula.excel_formula("pl10 - pl1", {"pl1": "C4", "pl10": "C9"}) == "=C9-C4"
    assert formula.ids_in("(us1 - pl1) / us1", ["pl1", "us1"]) == ["us1", "pl1"]


def test_calc_value_recomputes():
    formula = _formula()
    assert formula.calc_value("(us1 - pl1) * 100", {"pl1": 2.0, "us1": 3.5}) == pytest.approx(150.0)
    assert formula.calc_value("rev / pax", {"rev": 18.9, "pax": 4.5}) == pytest.approx(4.2)
    assert formula.calc_value("-pl1 * 2", VALUES) == -4.0
    assert formula.excel_formula("-pl1 * 2", CELLS) == "=-C4*2"
    divided = "us1 " + chr(0xF7) + " pl1"
    assert formula.excel_formula(divided, CELLS) == "=C5/C4"
    assert formula.calc_value(divided, VALUES) == pytest.approx(1.75)
    assert formula.excel_formula("1e3 * pl1", CELLS) == "=1e3*C4"
    assert formula.calc_value("1e3 * pl1", VALUES) == pytest.approx(2000.0)
    assert formula.excel_formula("1e-3 * pl1", CELLS) == "=1e-3*C4"
    assert formula.calc_value("1e-3 * pl1", VALUES) == pytest.approx(0.002)
    # a point is worked out from the computed values of the points its calc names, whatever their order, never from the
    # rounded values they are stored with. A calc that leads back to its own point, or gives no number, leaves the
    # point the value it is stored with
    points = {dp_id: dict({"value": value}, **({"calc": calc} if calc else {})) for dp_id, value, calc in (
        ("share3", 80.1, "share * 3"), ("share", 26.7, "lease / refit * 100"), ("lease", 3.2, ""),
        ("refit", 12.0, " "), ("up", 7, "down + 1"), ("down", 6, "up - 1"), ("own", 5, "own"), ("on_up", 14, "up * 2"),
        ("nought", 9, "lease / (refit - refit)"), ("huge", 8, "1e308 * 10"), ("typo", 4, "leese * 2"))}
    values = formula.computed_values(points)
    assert values == dict({dp_id: point["value"] for dp_id, point in points.items()},
                          share=pytest.approx(3.2 / 12 * 100), share3=pytest.approx(80.0))
    assert formula.calc_loops(points) == {"up": ("up", "down"), "down": ("down", "up"), "own": ("own",)}
    # the way back that takes the fewest points is the loop
    assert formula.calc_loops({"a": {"value": 1, "calc": "b + c"}, "b": {"value": 1, "calc": "c"},
                               "c": {"value": 1, "calc": "a"}})["a"] == ("a", "c")


def test_grade_takes_weakest_input(tmp_path):
    spec = _spec(tmp_path, [
        _point("rev", "src-case", excerpt="revenue of $48.5 million"),
        _point("cost", "src-case", excerpt="cost was $44.1 million"),
        _point("fuel", "src-case", estimate=True, assumptions=["Made-up fuel price"]),
        _point("margin", "src-calc", calc="rev - cost", derived_from=["rev", "cost"]),
        _point("saving", "src-calc", calc="margin * fuel", derived_from=["margin", "fuel"]),
        _point("loop", "src-calc", calc="loop + rev", derived_from=["loop", "rev"]),
        _point("port", "src-t1", excerpt="4.5 million riders"),
        _point("survey", "src-t2", excerpt="4.5 million riders"),
        _point("blog", "src-t3", excerpt="4.5 million riders"),
        _point("forum", "src-web", excerpt="4.5 million riders"),
        _point("notes", "src-user", excerpt="4.5 million riders"),
        _point("saved", "src-saved", excerpt="4.5 million riders"),
    ], WEB_SOURCES)
    grade = _grade()
    assert grade(spec, "margin") == ("B", "derived; weakest input: case")
    assert grade(spec, "margin", frozenset({"cost"})) == (
        "C", "derived; weakest input: excerpt not re-found in the file it quotes")
    assert grade(spec, "saving") == ("E", "built on an estimate")
    assert grade(spec, "loop") == ("B", "derived; weakest input: case")
    assert grade(spec, "cost", frozenset({"cost"})) == ("C", "excerpt not re-found in the file it quotes")
    # a web quote with no saved file is never looked up, and the reason says so; one with a file is, as the case is
    assert grade(spec, "port") == grade(spec, "survey") == ("B", "web excerpt, not looked up by script")
    assert grade(spec, "saved") == ("B", "web, quoted from a saved file")
    assert grade(spec, "saved", frozenset({"saved"})) == ("C", "excerpt not re-found in the file it quotes")
    assert grade(spec, "blog") == ("C", "T3 source")
    assert grade(spec, "forum") == ("C", "untiered source")
    assert grade(spec, "notes") == ("B", "user data")
    from ucd.spec.grade import GRADES
    assert "not re-found in the file it quotes" in GRADES["C"]  # the case or the user's own file alike
    assert "the case" in GRADES["B"] and "web quote with no saved file was not looked up" in GRADES["B"]
    assert "nor was a number read from an image" in GRADES["B"]


def test_grade_image_excerpt_keeps_b(tmp_path):
    spec = _spec(tmp_path, [
        _point("riders", "src-case", excerpt="3.2 million riders", excerpt_from="image"),
        _point("fares", "src-case", excerpt="fares of $12 million", excerpt_from="text"),
    ])
    grade = _grade()
    missed = frozenset({"riders", "fares"})
    assert grade(spec, "riders", missed) == ("B", "case")
    assert grade(spec, "riders") == ("B", "case")
    assert grade(spec, "fares", missed) == ("C", "excerpt not re-found in the file it quotes")
