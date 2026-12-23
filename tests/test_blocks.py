"""Content blocks: geometry parity with the original engine, rating words, fit warnings and rating fills."""
import json
import tempfile
from pathlib import Path

import pytest
from pptx.enum.dml import MSO_FILL
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches

GEOMETRY = Path(__file__).resolve().parent / "parity" / "original_geometry.json"
TOLERANCE = 0.01
BLOCK_SCENES = ("options_matrix", "table_scorecard", "risk_shift", "four_columns", "stat_rows", "plan_grid",
                "chevrons_stack", "venn", "icon_rows")
VOCABULARY = {
    "Low": "wash_good", "Good": "wash_good", "Strong": "wash_good", "Yes": "wash_good",
    "Medium": "wash_caution", "Fair": "wash_caution", "Mixed": "wash_caution", "Partly": "wash_caution",
    "Partly holds": "wash_caution",
    "Medium-High": "wash_bad", "Weak": "wash_bad", "Poor": "wash_bad", "No": "wash_bad", "Reversed": "wash_bad",
    "High": "wash_worst",
    "Expired": "panel", "Neutral": "panel",
}
LONG_CELL = " ".join(["Shore charging removes berth idling on every short ferry crossing"] * 4)  # 40 words


@pytest.fixture
def make_deck(tmp_path):
    def make():
        from ucd.draw.deck import Deck
        from ucd.draw.report import Report
        from ucd.draw.theme import load_theme
        return Deck(load_theme("jc"), "Harbour Line", tmp_path / "cache", Report())
    return make


def _scene_args(scene, func):
    from parity import scenes
    return next(c for c in scenes.SCENES[scene] if c[0] == func)[1:]


def _texts(slide):
    return [s.text_frame.text for s in slide.shapes if s.has_text_frame and s.text_frame.text]


def _deck_in(cache):
    from ucd.draw.deck import Deck
    from ucd.draw.report import Report
    from ucd.draw.theme import load_theme
    return Deck(load_theme("jc"), "Harbour Line", Path(cache), Report())


def test_blocks_geometry_matches_original():
    import parity_snapshot
    from parity import adapter_ucd, scenes
    from ucd.draw import blocks, icons
    expected = json.loads(GEOMETRY.read_text(encoding="utf-8"))
    palette = adapter_ucd.palette()
    ratings = {txt: rating for row in _scene_args("options_matrix", "options_matrix")[0][3] for rating, txt in row}
    prefixed = 0
    built = {}
    assert len(BLOCK_SCENES) == 9
    for name in BLOCK_SCENES:
        want_slides = expected[name]
        built[name] = adapter_ucd.build(scenes.SCENES[name])
        got_slides = parity_snapshot.shape_rows(built[name], palette)
        assert len(got_slides) == len(want_slides) == 1, name
        assert len(got_slides[0]) == len(want_slides[0]) > 3, name
        for want, got in zip(want_slides[0], got_slides[0]):
            assert len(want) == len(got) == 8, (name, want, got)
            if name == "options_matrix" and want[5] in ratings:
                # the one intended difference: the rating word leads the cell's text
                assert got[5] == "%s: %s" % (ratings[want[5]], want[5]), (name, want, got)
                prefixed += 1
                want = want[:5] + [got[5]] + want[6:]
            assert (got[0], got[5], got[6], got[7]) == (want[0], want[5], want[6], want[7]), (name, want, got)
            for a, b in zip(want[1:5], got[1:5]):
                assert abs(a - b) <= TOLERANCE + 1e-9, (name, want, got)
    assert prefixed == len(ratings) == 9
    with tempfile.TemporaryDirectory() as cache:
        deck = _deck_in(cache)
        # a picture row holds geometry only, so check that each picture is its own key's icon, tinted for the
        # structure-filled circle it sits on, in drawing order
        role = deck.theme.text_on("structure")
        for name, keys in (("icon_rows", [row[0] for row in _scene_args("icon_rows", "icon_rows")[0][4]]),
                           ("four_columns", _scene_args("four_columns", "four_columns")[0][2])):
            blobs = [p.image.blob for p in built[name].slides[0].shapes if p.shape_type == MSO_SHAPE_TYPE.PICTURE]
            assert len(set(keys)) == len(keys) == 3, name
            assert blobs == [icons.tinted(deck, key, role).read_bytes() for key in keys], name
        # chevrons and stack_items return what the engine returns; the literals are the engine's return values
        # for these scene calls
        args, kwargs = _scene_args("chevrons_stack", "chevrons")
        xs, cw = blocks.chevrons(deck, deck.new_slide(), *args[1:], **kwargs)
        assert [round(x, 6) for x in xs] == [0.61, 4.686667, 8.763333] and round(cw, 6) == 3.956667
        args, kwargs = _scene_args("chevrons_stack", "stack_items")
        assert round(blocks.stack_items(deck, deck.new_slide(), *args[1:], **kwargs), 6) == 4.552975


def test_options_matrix_prints_rating_word_in_every_cell(make_deck):
    from ucd.draw import blocks
    deck = make_deck()
    slide = deck.new_slide()
    args = _scene_args("options_matrix", "options_matrix")[0]
    # 4.92 is the engine's return value for this scene: the matrix's bottom edge
    assert round(blocks.options_matrix(deck, slide, *args[1:]), 6) == 4.92
    cells = args[3]
    texts = _texts(slide)
    for row in cells:
        for rating, txt in row:
            assert "%s: %s" % (rating, txt) in texts, (rating, txt)
    # the word is a bold lead-in run, and each cell is filled by the role its rating maps to
    by_text = {s.text_frame.text: s for s in slide.shapes if s.has_text_frame}
    for row in cells:
        for rating, txt in row:
            shape = by_text["%s: %s" % (rating, txt)]
            runs = shape.text_frame.paragraphs[0].runs
            assert runs[0].text.startswith(rating) and runs[0].font.bold
            assert shape.fill.fore_color.rgb == deck.theme.rgb(blocks.RATINGS[rating])
    # unfilled shapes outlined in the caution role: at least the winner's frame and the legend key
    outlines = [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and s.fill.type == MSO_FILL.BACKGROUND
                and s.line.fill.type is not None and s.line.color.rgb == deck.theme.rgb("caution")]
    assert len(outlines) >= 2  # the winner's frame and the legend key
    # with option B as the winner, the frame, the highlighted chip and the Overall verdict all move to column 1
    slide = deck.new_slide()
    assert round(blocks.options_matrix(deck, slide, args[1], args[2], cells, args[4], 1), 6) == 4.92
    by_text = {s.text_frame.text: s for s in slide.shapes if s.has_text_frame}
    col1 = by_text["%s: %s" % cells[0][1]]
    outlines = [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and s.fill.type == MSO_FILL.BACKGROUND
                and s.line.fill.type is not None and s.line.color.rgb == deck.theme.rgb("caution")]
    frame = max(outlines, key=lambda s: s.width)
    assert abs(frame.left - (col1.left - Inches(0.05))) <= 2, (frame.left, col1.left)
    chips = {s.text_frame.text: s for s in slide.shapes
             if s.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and s.auto_shape_type == MSO_SHAPE.OVAL}
    assert set(chips) == {"A", "B", "C"}
    assert sorted(k for k, c in chips.items() if c.fill.fore_color.rgb == deck.theme.rgb("highlight")) == ["B"]
    verdicts = [by_text[v].text_frame.paragraphs[0].runs[0].font.color.rgb for v in args[4]]
    assert [rgb == deck.theme.rgb("highlight") for rgb in verdicts] == [False, True, False]
    # the winner's header name and the rule under it are in the text role, the other options' in muted
    names = [by_text[name].text_frame.paragraphs[0].runs[0].font.color.rgb for _, name in args[1]]
    rules = sorted((s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.LINE), key=lambda s: (s.top, s.left))
    head_rules = [r.line.color.rgb for r in rules[:len(args[1])]]
    shades = [deck.theme.rgb(role) for role in ("muted", "text", "muted")]
    assert names == head_rules == shades
    with pytest.raises(ValueError):
        blocks.options_matrix(deck, deck.new_slide(), [("A", "One")], ["Crit"], [[("Superb", "x")]], ["Best"], 0)


def test_options_matrix_overflow_reports_fit_warning(make_deck):
    from ucd.draw import blocks
    deck = make_deck()
    slide = deck.new_slide()
    opts = [(chr(65 + i), "Option %d" % (i + 1)) for i in range(5)]
    crits = ["Criterion %d" % (i + 1) for i in range(6)]
    assert len(LONG_CELL.split()) == 40
    cells = [[("Good", LONG_CELL) for _ in opts] for _ in crits]
    blocks.options_matrix(deck, slide, opts, crits, cells, ["Overall"] * 5, 0)
    fits = [w for w in deck.report.warnings if w.kind == "fit"]
    assert fits
    assert all(w.slide_no == 1 for w in fits)
    assert all(w.cut_pct is not None and w.cut_pct > 0 for w in fits)
    # stacked items that run below the limit are reported as a fit warning too, with a cut estimate
    before = len(deck.report.warnings)
    items = [("Item %d" % i, " ".join(["Charge at every berth and log the fuel saved."] * 6)) for i in range(5)]
    end = blocks.stack_items(deck, deck.new_slide(), 0.61, 1.6, 5.8, items)
    stacked = [w for w in deck.report.warnings[before:] if w.kind == "fit" and w.label == "stack_items:"]
    assert end > 6.6 and len(stacked) == 1
    assert stacked[0].slide_no == 2 and stacked[0].cut_pct > 0


def test_rating_fills_follow_vocabulary(make_deck):
    from ucd.draw import blocks
    assert dict(blocks.RATINGS) == VOCABULARY
    with pytest.raises(TypeError):
        blocks.RATINGS["Low"] = "panel"  # the vocabulary is read-only
    deck = make_deck()
    slide = deck.new_slide()
    words = list(VOCABULARY)
    rows = [[("pill", w)] for w in words]
    blocks.table(deck, slide, [("Rating", 4.0)], rows, rhh=0.3, hh=0.3)
    pills = {s.text_frame.text: s for s in slide.shapes
             if s.has_text_frame and s.shape_type is not None and s.auto_shape_type == MSO_SHAPE.ROUNDED_RECTANGLE}
    assert set(pills) == set(words)
    for word, role in VOCABULARY.items():
        assert pills[word].fill.fore_color.rgb == deck.theme.rgb(role), word
    # a risk-shift band takes the same vocabulary, and a level outside it falls back to the panel role
    deck = make_deck()
    slide = deck.new_slide()
    blocks.risk_shift(deck, slide, [("Pier works", "Low", "Odd")], levels=("Low", "Odd"))
    bands = [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and s.fill.type is not None
             and abs(s.width - 1.72 * 914400 + 0.06 * 914400) < 5000]
    assert [b.fill.fore_color.rgb for b in bands] == [deck.theme.rgb("wash_good"), deck.theme.rgb("panel")]


def test_table_header_no_has_no_special_case(make_deck):
    from ucd.draw import blocks
    deck = make_deck()
    slide = deck.new_slide()
    end = blocks.table(deck, slide, [("No", 1.0), ("Route", 3.0)], [[("txt", "1"), ("txt", "Island run")]])
    assert round(end, 6) == 3.1  # the engine's return value for this table: the y of its bottom edge
    headers = {s.text_frame.text: s for s in slide.shapes if s.has_text_frame and s.text_frame.text in ("No", "Route")}
    assert set(headers) == {"No", "Route"}
    assert headers["No"].text_frame.paragraphs[0].alignment == PP_ALIGN.LEFT
    assert headers["Route"].text_frame.paragraphs[0].alignment == PP_ALIGN.LEFT
    # an explicit alignment still applies to a column named "No"
    slide = deck.new_slide()
    blocks.table(deck, slide, [("No", 1.0), ("Route", 3.0)], [[("txt", "1"), ("txt", "Island run")]],
                 aligns=["c", "l"])
    centred = next(s for s in slide.shapes if s.has_text_frame and s.text_frame.text == "No")
    assert centred.text_frame.paragraphs[0].alignment == PP_ALIGN.CENTER
