"""Navigation slides: geometry parity with the original engine, role colours and returned numerals."""
import json
from pathlib import Path

import pytest
from pptx.util import Emu

GEOMETRY = Path(__file__).resolve().parent / "parity" / "original_geometry.json"
TOLERANCE = 0.01
NAV_SCENES = ("cover", "exec_summary", "agenda", "divider", "end")
LEFT_BLOCK_X = (0.60, 0.61)  # (original engine, here) for the cover and end slide text blocks
TITLE_BOX = (0.61, 0.39, 0.8)  # x, y, h of the action title box
TITLE_W = (12.12, 12.11)  # (original engine, here)
BLOCK_SCENES = ("cover", "end")
ROWS = [
    ("Situation", "Harbour fuel use fell 34% since 2023."),
    ("Complication", "Island run burns most fuel at berth."),
    ("Resolution", "Shore chargers at three piers cut idling."),
    ("Bottom line", "Approve shore charging for three routes."),
]
ITEMS = ["Where the fuel goes", "What shore charging changes", "What it costs"]


@pytest.fixture
def make_deck(tmp_path):
    def make():
        from ucd.draw.deck import Deck
        from ucd.draw.report import Report
        from ucd.draw.theme import load_theme
        return Deck(load_theme("jc"), "Harbour Line", tmp_path / "cache", Report())
    return make


def _runs(slide, text):
    return [r for shp in slide.shapes if shp.has_text_frame
            for p in shp.text_frame.paragraphs for r in p.runs if r.text == text]


def _run(slide, text):
    found = _runs(slide, text)
    assert len(found) == 1, (text, len(found))
    return found[0]


def _shape(slide, text):
    found = [s for s in slide.shapes if s.has_text_frame and s.text_frame.text == text]
    assert len(found) == 1, (text, len(found))
    return found[0]


def test_nav_geometry_matches_original():
    import parity_snapshot
    from parity import adapter_ucd, scenes
    expected = json.loads(GEOMETRY.read_text(encoding="utf-8"))
    palette = adapter_ucd.palette()
    shifted = {name: 0 for name in BLOCK_SCENES}
    widened = 0
    for name in NAV_SCENES:
        want_slides = expected[name]
        got_slides = parity_snapshot.shape_rows(adapter_ucd.build(scenes.SCENES[name]), palette)
        assert len(got_slides) == len(want_slides) == 1, name
        assert len(got_slides[0]) == len(want_slides[0]) > 3, name
        for want, got in zip(want_slides[0], got_slides[0]):
            assert len(want) == len(got) == 8, (name, want, got)
            assert (got[0], got[5], got[6], got[7]) == (want[0], want[5], want[6], want[7]), (name, want, got)
            if name in BLOCK_SCENES and want[0] == "TEXT_BOX" and want[1] == LEFT_BLOCK_X[0]:
                assert got[1] == LEFT_BLOCK_X[1], (name, want, got)
                shifted[name] += 1
                want = [want[0], got[1]] + want[2:]
            if name == "exec_summary" and (want[1], want[2], want[4]) == TITLE_BOX and want[0] == "TEXT_BOX":
                assert (want[3], got[3]) == TITLE_W, (want, got)
                widened += 1
                want = want[:3] + [got[3]] + want[4:]
            for a, b in zip(want[1:5], got[1:5]):
                assert abs(a - b) <= TOLERANCE + 1e-9, (name, want, got)
    # the cover and end slide each moved their text block, and the summary title was found once
    assert all(count >= 2 for count in shifted.values()), shifted
    assert widened == 1


def test_exec_summary_bottom_row_is_highlight_with_structure_text(make_deck):
    from ucd.draw import nav
    deck = make_deck()
    theme = deck.theme
    slide = nav.exec_summary(deck, "Switch three routes first", ROWS, "Source: made up", 3)
    assert slide is deck.prs.slides[0]
    last = _shape(slide, "Bottom line")
    assert last.fill.fore_color.rgb == theme.rgb("highlight")
    assert theme.text_on("highlight") == "structure"
    assert _run(slide, "Bottom line").font.color.rgb == theme.rgb(theme.text_on("highlight"))
    assert _run(slide, "Bottom line").font.color.rgb != theme.rgb("inverse")
    for label, _ in ROWS[:-1]:
        assert _shape(slide, label).fill.fore_color.rgb == theme.rgb("structure"), label
        assert _run(slide, label).font.color.rgb == theme.rgb("inverse"), label
    # the title carries the lead-in, the tracker and page number are the ones given
    assert _run(slide, "Executive summary: ").font.color.rgb == theme.rgb("highlight")
    assert len(_runs(slide, "Executive summary")) == 1 and len(_runs(slide, "3")) == 1
    custom = nav.exec_summary(deck, "Plan", ROWS, "Source: made up", 4, tracker="Summary", prefix="In short: ")
    assert len(_runs(custom, "Summary")) == 1 and len(_runs(custom, "In short: ")) == 1
    # each label's box is 0.58 in high up to 8 rows, and lower when there are more, so that no two of them run together
    for count in (8, 10):
        rows = [("Label " + letter, "Text " + letter) for letter in "abcdefghij"[:count]]
        page = nav.exec_summary(deck, "Plan", rows, "Source: made up", 5)
        spans = [[(Emu(shape.top).inches, Emu(shape.top + shape.height).inches) for shape in (
            _shape(page, label), _shape(page, text))] for label, text in rows]
        boxes, texts = zip(*spans)
        assert all(end < top for (_, end), (top, _) in zip(boxes, boxes[1:])), (count, boxes)
        assert count > 8 or {round(end - top, 3) for top, end in boxes} == {0.58}, boxes
        assert [sum(box) for box in boxes] == pytest.approx([sum(text) for text in texts], abs=0.001)  # centred


def test_agenda_current_item_emphasised_others_muted(make_deck):
    from ucd.draw import nav
    deck = make_deck()
    theme = deck.theme
    nav.agenda(deck, ITEMS, 5, current=2)
    slide = deck.prs.slides[-1]
    on = _run(slide, ITEMS[1])
    assert (on.font.bold, on.font.color.rgb) == (True, theme.rgb("text"))
    for name in (ITEMS[0], ITEMS[2]):
        run = _run(slide, name)
        assert (run.font.bold, run.font.color.rgb) == (False, theme.rgb("muted")), name
    assert _shape(slide, "2").fill.fore_color.rgb == theme.rgb("highlight")
    assert _shape(slide, "1").fill.fore_color.rgb == theme.rgb("ghost")
    assert _shape(slide, "3").fill.fore_color.rgb == theme.rgb("ghost")
    assert len(_runs(slide, "Content")) == 2 and len(_runs(slide, "5")) == 1  # heading and tracker
    # with no current item every entry is plain and lit
    nav.agenda(deck, [(n, "Note " + n) for n in ITEMS], 6, label="Contents")
    plain = deck.prs.slides[-1]
    for name in ITEMS:
        run = _run(plain, name)
        assert (run.font.bold, run.font.color.rgb) == (False, theme.rgb("text")), name
        assert _run(plain, "Note " + name).font.color.rgb == theme.rgb("muted")
    assert [_shape(plain, str(i)).fill.fore_color.rgb for i in (1, 2, 3)] == [theme.rgb("highlight")] * 3
    assert len(_runs(plain, "Contents")) == 2
    # the rows keep their spacing while the list fits above the line where content stops, and close up when it is longer
    for count, step, note in ((6, 0.85, None), (9, None, None), (5, 0.96, "Note"), (9, None, "Note")):
        names = ["Topic %s" % "abcdefghi"[k] for k in range(count)]
        chips = nav.agenda(deck, [(name, note) if note else name for name in names], 40)
        rows = [_shape(deck.prs.slides[-1], name) for name in names]
        tops = [Emu(row.top).inches for row in rows]
        gaps = [below - above for above, below in zip(tops, tops[1:])]
        assert tops[0] == pytest.approx(1.85, abs=0.001) and max(gaps) - min(gaps) < 0.001, (count, note)
        assert step is None or gaps[0] == pytest.approx(step, abs=0.001), (count, note)
        ends = [Emu(shape.top + shape.height).inches for shape in deck.prs.slides[-1].shapes
                if shape.has_text_frame and shape.text_frame.text in (*names, *chips, note)]
        assert len(ends) == count * (3 if note else 2) and max(ends) <= 6.801, (count, note)
        assert gaps[0] >= Emu(rows[0].height).inches, (count, note)  # and no row runs into the next


def test_divider_numeral_is_registered_as_structural(make_deck):
    from ucd.draw import nav
    deck = make_deck()
    theme = deck.theme
    assert nav.divider(deck, 3, "What it costs", 4, question="What do the piers cost?") == "3"
    slide = deck.prs.slides[-1]
    numeral = _run(slide, "3")
    assert numeral.font.size.pt == 413 and numeral.font.color.rgb == theme.rgb("text")
    assert _run(slide, "What it costs").font.size.pt == 48
    assert _run(slide, "What do the piers cost?").font.color.rgb == theme.rgb("muted")
    assert len(_runs(slide, "4")) == 1 and len(_runs(slide, "Harbour Line")) == 1
    # a question longer than the usual box, in a case's own words, is drawn whole and fits: allow_fit cannot be set here
    asked = "Which of the options open to the board should it choose this year, given what the yard has told it? " * 5
    nav.divider(deck, 2, "The choice", 6, question=asked.strip())
    assert deck.report.warnings == () and Emu(_shape(deck.prs.slides[-1], asked.strip()).height).inches > 1.0
    # a numeral given as text comes back as the same text, and a divider needs no question
    assert nav.divider(deck, "07", "Next steps", 5) == "07"
    assert [r.text for r in deck.prs.slides[-1].shapes[1].text_frame.paragraphs[0].runs] == ["Next steps"]
    # the agenda hands back the numeral of each chip
    assert nav.agenda(deck, ITEMS, 6) == ["1", "2", "3"]
    assert nav.agenda(deck, [(n, "x") for n in ITEMS[:2]], 7, current=1) == ["1", "2"]
