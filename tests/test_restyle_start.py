"""new_spec.py --mode restyle: the folder a restyle starts from, made from an old deck."""
import json
import signal
import subprocess
import sys
import time

import pytest

from test_helpers import SCRIPTS, _refused, _run
from test_restyle import _deck

LAST = {"old_slides": 7, "old_numbers": 7, "pictures": 1, "warnings": 3, "sections": 1, "slides": 5}


def _old(folder):
    """A plain deck: a cover, a text slide, a chart, a table, a picture, a slide with nothing on it, and a goodbye."""
    from PIL import Image
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches
    picture = folder / "map.png"
    Image.new("RGB", (320, 200), "navy").save(picture)

    def fill(deck):
        def slide(layout, *texts):
            made = deck.slides.add_slide(deck.slide_layouts[layout])
            for holder, text in zip(made.placeholders, texts):
                holder.text = text
            return made
        slide(0, "Harbour Line and Pier 9", "Board meeting, March 2026")  # a number in a name
        slide(1, "Leasing is cheaper " + chr(0x2014) + " by far",
              "The lease costs $3.25 million a year\nA refit costs $12.0 million, 58% more than before")
        data = CategoryChartData()
        data.categories = ["2024", "2025"]
        data.add_series("Revenue", (44.1, 48.5))
        slide(5, "Revenue grows").shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, 0, Inches(2), Inches(4), Inches(3),
                                                   data)
        table = slide(5, "Ferries").shapes.add_table(2, 2, 0, Inches(2), Inches(4), Inches(1)).table
        for (row, column), text in {(0, 0): "Ferry", (0, 1): "Age", (1, 0): "Oldest", (1, 1): "28"}.items():
            table.cell(row, column).text = text
        slide(5, "Routes").shapes.add_picture(str(picture), 0, Inches(2))
        slide(6)
        slide(0, "Thank you", "Questions?")
    return _deck(folder, fill)


def _last(run):
    return json.loads(run.stdout.splitlines()[-1])


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_a_restyle_starts_from_the_old_deck(tmp_path):
    old = _old(tmp_path)
    run = _run("new_spec.py", "--mode", "restyle", "--slug", "harbour", "--from", old, "--dir", tmp_path)
    assert run.returncode == 0, run.stderr
    root = tmp_path / "harbour"
    assert _last(run) == {"ok": True, "spec": str(root), **LAST}
    assert "slide 5 holds" in run.stderr and "saved in media/ (in-1-s05-1.png)" in run.stderr
    assert "slide 1 (Harbour Line and Pier 9) leads to no new slide" in run.stderr
    assert "slide 7 (Thank you) leads to no new slide" in run.stderr
    deck, listed = _json(root / "deck.json"), _json(root / "old-deck.json")["slides"]
    assert deck["meta"]["mode"] == "restyle"
    assert deck["inputs"] == [{"id": "in-1", "file": old.name, "kind": "pptx", "text_path": "inputs/in-1.txt"}]
    assert (deck["restyle"]["input_id"], deck["restyle"]["old_slides"]) == ("in-1", 7)
    assert [(entry["from"], entry["to"], "why" in entry) for entry in deck["restyle"]["slides"]] == [
        (1, [], True), *[(n, ["old-0%d" % n], False) for n in (2, 3, 4, 5, 6)], (7, [], True)]
    assert [_json(path)["id"] for path in sorted((root / "slides").iterdir())] == ["old-0%d" % n for n in (2, 3, 4, 5, 6)]
    assert [slide["title"] for slide in listed][:2] == ["Harbour Line and Pier 9", "Leasing is cheaper - by far"]
    assert [slide["pictures"] for slide in listed] == [[], [], [], [], ["media/in-1-s05-1.png"], [], []]
    assert (root / "media" / "in-1-s05-1.png").is_file()
    first = listed[1]["numbers"][0]
    assert first == {"id": "s02_1", "label": "", "value": 3.25, "unit": "$M", "decimals": 2, "source_id": "src-old",
                     "excerpt": "The lease costs $3.25 million a year", "locator": first["locator"]}
    assert first["locator"].startswith("slide 2, ")


def test_the_new_folder_passes_the_checks_and_builds(tmp_path):
    _run("new_spec.py", "--mode", "restyle", "--slug", "harbour", "--from", _old(tmp_path), "--dir", tmp_path)
    check = _run("check.py", tmp_path / "harbour")
    assert check.returncode == 0, check.stderr
    build = _run("build.py", tmp_path / "harbour", "--out", tmp_path / "ghost" / "harbour.pptx")
    assert (build.returncode, _last(build)["ok"], len(_last(build)["ghosts"])) == (0, True, 5), build.stderr
    # each number is a data point once it has a label, and a slide filled without it is found out
    root = tmp_path / "harbour"
    numbers = [dict(number, label="A figure") for slide in _json(root / "old-deck.json")["slides"]
               for number in slide["numbers"]]
    data = _json(root / "data.json")
    (root / "data.json").write_text(json.dumps({**data, "data_points": numbers}), encoding="utf-8")
    check = _run("check.py", root)
    assert (check.returncode, check.stderr) == (0, "")  # no warning either: each quote is found again in the old deck
    ghost = _json(root / "slides" / "03.json")  # old slide 4, a table with one figure
    filled = {**ghost, "status": "filled", "title": "The oldest ferry is far past the age at which it should be replaced",
              "highlight": "oldest", "source": "Source: Original deck",
              "body": {"kind": "icon_rows", "items": [
                  {"icon": "clock", "label": "The oldest ferry", "text": "It is due"}, {"icon": "gavel", "label": "Rules",
                                                                                        "text": "They tighten"}]}}
    (root / "slides" / "03.json").write_text(json.dumps(filled), encoding="utf-8")
    found = _run("check.py", root)
    assert found.returncode == 1 and "U-S4" in found.stderr and "old slide 4 shows 28" in found.stderr, found.stderr


def test_a_deck_of_pictures_alone_still_starts(tmp_path):
    from PIL import Image
    picture = tmp_path / "page.png"
    Image.new("RGB", (640, 360), "teal").save(picture)

    def fill(deck):
        for _ in range(2):
            deck.slides.add_slide(deck.slide_layouts[6]).shapes.add_picture(str(picture), 0, 0)
    run = _run("new_spec.py", "--mode", "restyle", "--slug", "pages", "--from", _deck(tmp_path, fill), "--dir", tmp_path)
    assert run.returncode == 0, run.stderr
    assert {key: _last(run)[key] for key in ("old_slides", "old_numbers", "pictures", "slides")} == {
        "old_slides": 2, "old_numbers": 0, "pictures": 2, "slides": 2}
    assert "text_path" not in _json(tmp_path / "pages" / "deck.json")["inputs"][0]
    assert _run("check.py", tmp_path / "pages").returncode == 0


def test_a_deck_of_one_short_slide_keeps_it(tmp_path):
    def fill(deck):
        deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text = "Close the port"
    run = _run("new_spec.py", "--mode", "restyle", "--slug", "one", "--from", _deck(tmp_path, fill), "--dir", tmp_path)
    assert (run.returncode, _last(run)["slides"]) == (0, 1), run.stderr
    assert _run("check.py", tmp_path / "one").returncode == 0


def test_a_first_slide_with_a_figure_is_no_cover():
    from ucd.extract.old_deck import old_slides
    from ucd.spec.from_old_deck import _left_out
    text = "[s1/Title]\nFares fell %s\n[s2/Title]\nThe lease costs $3.2 million\n[s3/Title]\nThank you"
    assert list(_left_out(old_slides(text % "by 12%", 3))) == [3]
    assert list(_left_out(old_slides(text % "to 11,400", 3))) == [3]
    assert list(_left_out(old_slides(text % "to 3.5", 3))) == [3]
    assert list(_left_out(old_slides(text % "at Pier 9", 3))) == [1, 3]  # a number in a name, perhaps


@pytest.mark.parametrize("last, goes", [
    ("Thank you", True), ("Thanks!", True), ("Questions?", True), ("Q&A", True), ("Contact us", True),
    ("Vielen Dank", True), ("Leasing is cheaper", False), ("Decision needed\nClose the ports by May", False),
    ("Closing: we recommend the lease", False), ("The end of the lease", False),
    ("Thank you\n[s2/Table]\nRoute | Riders\nNorth | 12", False)])
def test_only_a_goodbye_is_left_out_at_the_end(last, goes):
    from ucd.extract.old_deck import old_slides
    from ucd.spec.from_old_deck import _left_out
    slides = old_slides("[s1/Title]\nFares fell by 12%\n[s2/Title]\n" + last, 2)
    assert list(_left_out(slides)) == [2] * goes


def test_a_first_slide_with_a_chart_is_no_cover():
    from ucd.extract.old_deck import old_slides
    from ucd.spec.from_old_deck import _left_out
    text = "[s1/Title]\nWhy we must sell the pier\n[s1/Chart]\nRiders: 2024 = 44; 2025 = 41\n[s2/Title]\nFares"
    assert _left_out(old_slides(text, 2)) == {}


def test_a_restyle_takes_a_time_limit(tmp_path):
    old = _old(tmp_path)
    given = ("new_spec.py", "--mode", "restyle", "--slug", "harbour", "--from", old, "--dir", tmp_path)
    for value in ("0", "nan", "86401"):
        _refused(_run(*given, "--timeout", value), "--timeout")
    _refused(_run(*given, "--timeout", "0.001"), "longer than 0.001 s")
    assert not (tmp_path / "harbour").exists()
    assert _run(*given, "--timeout", "300").returncode == 0
    _refused(_run("new_spec.py", "--mode", "quick", "--slug", "q", "--timeout", "9", "--dir", tmp_path), "--timeout")


STUCK = """import runpy, sys, time
from pathlib import Path
script, marker = sys.argv[1], Path(sys.argv[2])
sys.argv = sys.argv[1:2] + sys.argv[3:]
sys.path.insert(0, str(Path(script).parent))
from ucd.extract import run
def stuck(files, work, seconds):
    marker.write_text("started")
    time.sleep(60)
run.run_all = stuck
runpy.run_path(script, run_name="__main__")
"""


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a process without a signal")
def test_a_stopped_start_leaves_no_folder(tmp_path):
    marker, script = tmp_path / "started", SCRIPTS / "new_spec.py"
    run = subprocess.Popen([sys.executable, "-I", "-B", "-c", STUCK, str(script), str(marker), "--mode", "restyle",
                            "--slug", "harbour", "--from", str(_old(tmp_path)), "--dir", str(tmp_path)],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    until = time.monotonic() + 30
    while time.monotonic() < until and not marker.exists():
        time.sleep(0.01)
    run.send_signal(signal.SIGTERM)
    told = run.communicate(timeout=60)[0]
    assert run.returncode == 128 + signal.SIGTERM
    assert json.loads(told)["error"] == "new_spec.py was stopped before it finished"
    assert not (tmp_path / "harbour").exists()


def test_two_files_beside_the_old_deck_keep_its_place(tmp_path):
    old, sheet, work = _old(tmp_path), tmp_path / "figures.csv", tmp_path / "work"
    sheet.write_text("Year,Riders\n2025,48\n", encoding="utf-8")
    assert _run("extract.py", old, sheet, "--work", work).returncode == 0
    (work / "media" / "in-1-s09-1.jpg").write_bytes(b"left by an earlier run")
    (work / "media" / "in-1-notes.pdf").write_bytes(b"not ours")
    assert _run("extract.py", old, sheet, "--work", work).returncode == 0
    assert "[s1/" in (work / "inputs" / "in-1.txt").read_text(encoding="utf-8")
    assert sorted(path.name for path in (work / "media").iterdir()) == ["in-1-notes.pdf", "in-1-s05-1.png"]


def test_forty_slides_get_seven_sections_at_most():
    from ucd.spec.from_old_deck import _sections
    assert [_sections(count) for count in (1, 4, 6, 9, 40)] == [[1], [4], [3, 3], [5, 4], [6, 6, 6, 6, 6, 5, 5]]


@pytest.mark.parametrize("name, said", [("old.ppt", ".pptx"), ("missing.pptx", "no such file"),
                                        ("damaged.pptx", "cannot start from"), (None, "needs --from")])
def test_an_old_deck_that_cannot_be_read_leaves_nothing(tmp_path, name, said):
    (tmp_path / "old.ppt").write_bytes(b"old")
    (tmp_path / "damaged.pptx").write_bytes(b"not a deck")
    before = sorted(path.name for path in tmp_path.iterdir())
    given = () if name is None else ("--from", tmp_path / name)
    _refused(_run("new_spec.py", "--mode", "restyle", "--slug", "harbour", *given, "--dir", tmp_path), said)
    assert sorted(path.name for path in tmp_path.iterdir()) == before


def test_from_belongs_to_restyle_alone(tmp_path):
    _refused(_run("new_spec.py", "--mode", "quick", "--slug", "harbour", "--from", _old(tmp_path), "--dir", tmp_path),
             "--from is an option of --mode restyle")
