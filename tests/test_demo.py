"""The demo deck, Harbour Line: its spec builds a final file with nothing left open, the deck in the repo is the one the
spec builds, its length suits a case with three questions, and the workbook marks each number read off the picture of
Exhibit 3 and no other number.

The deck is built once for all the tests, from a copy of the spec, so nothing is written in the repo."""
import shutil
from pathlib import Path

import pytest

from build_helpers import REPO, _build, _slide_texts, _summary
from test_workbook import IMAGE_NOTE, _book, _by_label, _page, _records, _value

DEMO = REPO / "examples" / "demo-harbour-line"
SHIPPED = DEMO / "out" / "harbour-line.pptx"
EXHIBIT_3 = {"Fuel cost of the Island route": 4.3, "Fuel cost of the Airport route": 2.6,
             "Fuel cost of the North Shore route": 1.5, "Fuel cost of the Old Town route": 1.2}  # $M, as drawn


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """build.py's summary of the demo; its pptx and xlsx are paths into a temporary folder."""
    folder = tmp_path_factory.mktemp("demo")
    shutil.copytree(DEMO / "spec", folder / "spec", ignore=shutil.ignore_patterns(".ucd-cache"))
    run = _build(folder / "spec", "--out", folder / "out" / SHIPPED.name)
    assert run.returncode == 0, run.stdout + run.stderr
    return _summary(run)


def test_demo_builds_clean(demo):
    assert demo["ok"] is True and demo["draft"] is False and demo["error"] is None
    assert [demo[key] for key in ("fails", "warns", "fit_blocking", "fit_warnings", "ink_failures", "audit_fails")] == [
        0] * 6
    assert demo["allowed_fits"] == demo["placeholders"] == [] and demo["literals"] == 0
    built = _slide_texts(Path(demo["pptx"]))
    assert any("Harbour Line" in text for text in built)
    assert _slide_texts(SHIPPED) == built, "the spec has changed: build the demo again into examples/"


def test_demo_slide_count_between_17_and_22(demo):
    assert demo["slides"] == len(_slide_texts(Path(demo["pptx"])))
    assert 17 <= demo["slides"] <= 22


def test_demo_image_numbers_marked_in_workbook(demo):
    assert demo["image_numbers"] == len(EXHIBIT_3)
    for path in (Path(demo["xlsx"]), SHIPPED.with_name("harbour-line-sources.xlsx")):
        book = _book(path)
        rows = _by_label(_page(book, "s1-implications"))
        assert {label: rows[label]["Value"] for label in EXHIBIT_3} == EXHIBIT_3
        marked = set()
        for sheet in book.values():
            if any(_value(sheet, row, 0) == "Data point" for row, _ in sheet["cells"]):
                marked |= {record["Data point"] for record in _records(sheet, "Data point")
                           if IMAGE_NOTE in (record.get("Checks") or "").split("\n")}
        assert marked == set(EXHIBIT_3)


@pytest.mark.parametrize("name", ["nintendo-switch", "nintendo-strategy", "nintendo-deep"])
def test_a_shipped_example_is_what_its_spec_builds(tmp_path, name):
    example = REPO / "examples" / name
    shutil.copytree(example / "spec", tmp_path / "spec", ignore=shutil.ignore_patterns(".ucd-cache"))
    run = _build(tmp_path / "spec", "--out", tmp_path / "out" / (name + ".pptx"))
    assert run.returncode == 0, run.stdout + run.stderr
    told = _summary(run)
    assert told["draft"] is False and told["fails"] == told["audit_fails"] == 0 and told["placeholders"] == []
    assert _slide_texts(example / "out" / (name + ".pptx")) == _slide_texts(Path(told["pptx"]))
    storyline = (example / "out" / "storyline.md").read_text(encoding="utf-8")
    assert storyline == Path(told["storyline"]).read_text(encoding="utf-8")
    assert "%d numbers were read from pictures" % told["image_numbers"] in (example / "README.md").read_text(
        encoding="utf-8")
