"""Drawing furniture: geometry parity with the original engine, build report and role colours."""
import dataclasses
import json
import math
import zipfile
from pathlib import Path

import pytest
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.enum.shapes import MSO_SHAPE

GEOMETRY = Path(__file__).resolve().parent / "parity" / "original_geometry.json"
SKILL = Path(__file__).resolve().parents[1] / "skills" / "ultimate-consulting-deck"
TOLERANCE = 0.01
TITLE_BOX = (0.61, 0.39, 0.8)  # x, y, h of the action title box
DELTAS = {"title.w": 12.11}  # intentional differences from the original engine
LONG_TITLE = " ".join(["Switching every ferry route to shore charging will cut harbour fuel use"] * 3)
# three lines across the 12.11 in title box, two across one inch more
WIDTH_TITLE = ("Switching every ferry route to shore charging will cut harbour fuel use and keep older boats "
               "moving while crews board every summer night across")
TWO_LINE_TITLE = (
    "Short ferry routes should switch first since quick shore charge keeps older boats "
    "moving while crews board every summer night"
)
SCENE_FILLS = {"structure", "highlight", "ghost", "secondary", "wash_good", "wash_caution", "wash_worst"}
TEXT_ROLES = ("inverse", "structure", "text")
FLOOR = 4.5


@pytest.fixture
def make_deck(tmp_path):
    def make(cache=None, theme=None):
        from ucd.draw.deck import Deck
        from ucd.draw.report import Report
        from ucd.draw.theme import load_theme
        return Deck(theme or load_theme("jc"), "Harbour Line", cache or tmp_path / "cache", Report())
    return make


def _runs(slide, text):
    return [r for shp in slide.shapes if shp.has_text_frame
            for p in shp.text_frame.paragraphs for r in p.runs if r.text == text]


def _text_rgb(slide, text):
    found = _runs(slide, text)
    assert len(found) == 1, (text, len(found))
    return found[0].font.color.rgb


def _readable(theme, fill, explicit=None):
    """The role the task's rule gives for text on a fill, worked out from contrast alone."""
    from ucd.draw.theme import contrast

    def reads(role):
        return contrast(theme.hex(role), theme.hex(fill)) >= FLOOR
    if explicit is not None and reads(explicit):
        return explicit
    if reads(theme.text_on(fill)):
        return theme.text_on(fill)
    return max(TEXT_ROLES, key=lambda r: contrast(theme.hex(r), theme.hex(fill)))


def _tree(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if "__pycache__" not in p.parts)


def _new(deck, before, kind):
    return [w for w in deck.report.warnings[before:] if w.kind == kind]


def test_furniture_geometry_matches_original(tmp_path):
    import parity_snapshot
    from parity import adapter_ucd
    from ucd.draw.geometry import Box

    from parity import scenes
    from ucd.draw import furniture, primitives
    from ucd.draw.deck import Deck
    from ucd.draw.geometry import BODY
    from ucd.draw.report import Report
    from ucd.draw.theme import load_theme
    expected = json.loads(GEOMETRY.read_text(encoding="utf-8"))["furniture"]
    actual = parity_snapshot.shape_rows(adapter_ucd.build(scenes.SCENES["furniture"]), adapter_ucd.palette())
    assert len(actual) == len(expected) == 1
    assert len(actual[0]) == len(expected[0])
    # the reference records kind, autoshape type, fill and outline roles, all mapped from the engine's colours
    assert all(len(row) == 8 for row in expected[0])
    assert SCENE_FILLS <= {row[6] for row in expected[0]}
    kinds = {row[0] for row in expected[0]}
    assert {"AUTO_SHAPE:OVAL", "AUTO_SHAPE:ROUNDED_RECTANGLE", "AUTO_SHAPE:RECTANGLE"} <= kinds
    assert not any(str(v).startswith("#") for row in expected[0] for v in row[6:])
    applied = 0
    for want, got in zip(expected[0], actual[0]):
        assert (got[0], got[5], got[6], got[7]) == (want[0], want[5], want[6], want[7]), (want, got)
        is_title = (want[1], want[2], want[4]) == TITLE_BOX and want[0] == "TEXT_BOX"
        if is_title:
            assert got[3] == DELTAS["title.w"]
            applied += 1
            want = want[:3] + [got[3]] + want[4:]
        for a, b in zip(want[1:5], got[1:5]):
            assert abs(a - b) <= TOLERANCE + 1e-9, (want, got)
    assert applied == len(DELTAS) == 1  # the title row was found and its delta applied exactly once
    # the box helpers later layouts build on
    assert Box(1, 2, 10, 4).split_h([1, 3], gap=0) == (Box(1, 2, 2.5, 4), Box(3.5, 2, 7.5, 4))
    assert Box(1, 2, 10, 4).split_v([1, 1], gap=1) == (Box(1, 2, 10, 1.5), Box(1, 4.5, 10, 1.5))
    assert Box(1, 2, 10, 4).inset(0.5) == Box(1.5, 2.5, 9, 3)
    assert BODY == Box(0.61, 1.55, 12.11, 5.20)
    # an outline is recorded with its dash, its direction and its arrow head; a fill or outline that comes
    # from the shape's style, or that is not solid, is recorded as such, never as none
    deck = Deck(load_theme("jc"), "Harbour Line", tmp_path, Report())
    s = deck.new_slide()
    furniture.vdivider(deck, s, 6.66)
    primitives.arrow(deck, s, 2, 3, 5, 3)
    primitives.arrow(deck, s, 5, 3, 2, 3)
    primitives.arrow(deck, s, 2, 6, 2, 4)
    primitives.line(deck, s, 2, 3, 5, 3, w=1.0)
    s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, 914400, 914400)
    primitives.rect(deck, s, 1, 1, 1, 1, fill="structure").fill.gradient()
    primitives.rect(deck, s, 1, 1, 1, 1, fill="structure").fill.fore_color.theme_color = MSO_THEME_COLOR.ACCENT_1
    rows = parity_snapshot.shape_rows(deck.prs, adapter_ucd.palette())[0]
    assert [row[6:] for row in rows] == [
        [None, "muted/ROUND_DOT"], [None, "muted>triangle"], [None, "muted:flipH>triangle"],
        [None, "muted:flipV>triangle"], [None, "text"], ["inherit", "inherit"], ["GRADIENT", None],
        ["scheme:ACCENT_1", None]]
    for bad in ([], [-1, 2], [0, 0], [float("nan"), 1], [float("inf"), 1]):
        with pytest.raises(ValueError):
            Box(0, 0, 10, 4).split_h(bad)
    for gap in (float("nan"), float("-inf"), -11.0):
        with pytest.raises(ValueError):
            Box(0, 0, 10, 4).split_v([1, 1], gap=gap)
    with pytest.raises(ValueError):
        Box(0, 0, 1, 4).split_h([1, 1, 1], gap=0.6)
    with pytest.raises(ValueError):
        Box(0, 0, 1, 4).inset(0.6)


def test_fit_overflow_goes_to_report(make_deck):
    from ucd.draw import furniture, measure, primitives
    from ucd.draw.report import BuildWarning
    from ucd.draw.theme import Theme
    deck = make_deck()
    assert (deck.prs.slide_width, deck.prs.slide_height) == (12192000, 6858000)
    slide = deck.new_slide()
    text = " ".join(["ferry"] * 60)
    primitives.tb(deck, slide, 0.5, 0.5, 2.0, 0.3, text)
    fits = [w for w in deck.report.warnings if w.kind == "fit"]
    assert len(fits) == 1
    need = measure.height_in(text, 2.0, 12)
    assert fits[0].cut_pct == math.ceil((need - 0.3) / need * 100)
    assert (fits[0].slide_no, fits[0].label, fits[0].text) == (1, "", text[:50])
    assert isinstance(deck.report.warnings, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        fits[0].cut_pct = 1
    with pytest.raises(ValueError):
        BuildWarning("overflow", 1, "", "", None)
    # each case: (draw at height h, the height the task's rules say the text needs); a box is
    # reported exactly when that need is more than 0.06 in over the height
    ferries = " ".join(["ferry"] * 20)
    paragraphs = ["Harbour crossing", "Island run", "Night service"]
    bold_run = " ".join(["ferry"] * 9)
    item = "shore charge keeps older boats moving"
    caption = "Short ferry routes should"
    cases = {
        "spacing": (lambda h: primitives.tb(deck, slide, 0.5, 0.5, 2.0, h, ferries, spacing=1.5),
                    measure.height_in(ferries, 2.0, 12, spacing=1.5)),
        "space_after": (lambda h: primitives.tb(deck, slide, 0.5, 0.5, 2.0, h, paragraphs, space_after=12),
                        sum(measure.height_in(p, 2.0, 12) + 12 / 72 for p in paragraphs)),
        "bold run": (lambda h: primitives.tb(deck, slide, 0.5, 0.5, 2.0, h, [[(bold_run, {"bold": True})]]),
                     measure.height_in(bold_run, 2.0, 12, bold=True)),
        "40 pt run": (lambda h: primitives.tb(deck, slide, 0.5, 0.5, 3.0, h, [[("Harbour", {"size": 40})]]),
                      measure.height_in("Harbour", 3.0, 40)),
        "bullets": (lambda h: primitives.bullets(deck, slide, 0.5, 0.5, 3.0, h, [item, item]),
                    2 * (measure.height_in(item, 3.0 - 0.17, 12) + 6 / 72)),
        "label_box": (lambda h: furniture.label_box(deck, slide, 0.5, 0.5, 2.0, h + 0.08, caption),
                      measure.height_in(caption, 2.0 - 0.28, 11.5, bold=True)),
    }
    assert measure.line_count(bold_run, 2.0, 12, bold=True) > measure.line_count(bold_run, 2.0, 12)
    assert measure.line_count(item, 3.0 - 0.17, 12) > measure.line_count(item, 3.0, 12)
    assert measure.line_count(caption, 2.0 - 0.28, 11.5, True) > measure.line_count(caption, 2.0, 11.5, True)
    labels = {"bullets": "bullets:", "label_box": "shape:"}
    for name, (draw, need) in cases.items():
        before = len(deck.report.warnings)
        draw(need - 0.05)
        assert _new(deck, before, "fit") == [], name
        draw(need - 0.07)
        assert [w.label for w in _new(deck, before, "fit")] == [labels.get(name, "")], name
    # a degenerate box still gives a cut between 1 and 100
    before = len(deck.report.warnings)
    furniture.label_box(deck, slide, 0.5, 0.5, 2.0, 0.02, caption)
    cut = _new(deck, before, "fit")
    assert len(cut) == 1 and cut[0].cut_pct == 100
    # the bullet marker uses the theme's font
    georgia = make_deck(theme=Theme(name="georgia", roles=dict(deck.theme.roles), font="Georgia"))
    box = primitives.bullets(georgia, georgia.new_slide(), 0.5, 0.5, 4.0, 2.0, ["Harbour", "Island"])
    for p in box.text_frame.paragraphs:
        ppr = p._p.pPr
        assert [e.get("typeface") for e in ppr if e.tag.endswith("buFont")] == ["Georgia"]
        assert [e.get("char") for e in ppr if e.tag.endswith("buChar")] == ["•"]
        assert {r.font.name for r in p.runs} == {"Georgia"}


def test_title_over_two_lines_reported(make_deck):
    from ucd.draw import furniture, measure
    deck = make_deck()
    first = deck.new_slide()
    furniture.title(deck, first, "Short title")
    assert measure.line_count(TWO_LINE_TITLE, furniture.CW, 25, True) == 2
    assert measure.line_count(WIDTH_TITLE, 12.11, 25, True) == 3
    assert measure.line_count(WIDTH_TITLE, 13.11, 25, True) == 2
    furniture.title(deck, deck.new_slide(), TWO_LINE_TITLE)
    furniture.title(deck, deck.new_slide(), ["Harbour Line", "fleet plan"])
    assert [w for w in deck.report.warnings if w.kind == "title_lines"] == []
    furniture.title(deck, deck.new_slide(), LONG_TITLE)
    furniture.title(deck, deck.new_slide(), [[(TWO_LINE_TITLE, {})], [("A third line", {})]])
    furniture.title(deck, deck.new_slide(), WIDTH_TITLE)
    furniture.title(deck, first, WIDTH_TITLE)
    found = [w for w in deck.report.warnings if w.kind == "title_lines"]
    assert [w.slide_no for w in found] == [4, 5, 6, 1]
    # a lead-in prefix is drawn in the highlight role, the rest in the text role
    lead = deck.new_slide()
    furniture.prefix_title(deck, lead, "Phase 1:", " switch the short routes")
    assert _text_rgb(lead, "Phase 1:") == deck.theme.rgb("highlight")
    assert _text_rgb(lead, " switch the short routes") == deck.theme.rgb("text")
    # line breaks in a title string start paragraphs, as in a text box
    broken = deck.new_slide()
    furniture.title(deck, broken, "First line\rSecond line")
    assert [p.text for p in broken.shapes[0].text_frame.paragraphs] == ["First line", "Second line"]
    # a CJK title drawn on slide 1 after later slides exist is reported against slide 1
    furniture.title(deck, first, "市場 plan")
    assert [(w.slide_no, w.text) for w in deck.report.warnings if w.kind == "missing_glyph"] == [(1, "場市")]
    # the page number is the one given, else the slide's own number
    numbered = furniture.content_slide(deck, "Numbered slide", page_no=7)
    assert len(_runs(numbered, "7")) == 1 and _runs(numbered, str(deck.idx())) == []
    plain = furniture.content_slide(deck, "Plain slide")
    assert len(_runs(plain, str(deck.idx()))) == 1


def test_no_white_text_on_highlight_fill(make_deck):
    from ucd.draw import furniture, primitives
    from ucd.draw.theme import contrast
    deck = make_deck()
    theme = deck.theme
    slide = deck.new_slide()
    furniture.band(deck, slide, 5.8, 0.7, "Takeaway text", fill="highlight")
    assert _text_rgb(slide, "Takeaway text") == theme.rgb("structure")
    assert _text_rgb(slide, "Takeaway text") != theme.rgb("inverse")
    strip = furniture.band(deck, slide, 6.6, 0.5, "Default band")
    assert strip.fill.fore_color.rgb == theme.rgb("highlight")
    assert _text_rgb(slide, "Default band") == theme.rgb("structure")
    # an explicit role is kept only where it reads; jc gives each branch of the rule a case
    expected = {"highlight": "structure", "structure": "inverse", "secondary": "inverse", "accent": "text"}
    for fill, role in expected.items():
        assert _readable(theme, fill, "inverse") == role
        furniture.band(deck, slide, 5.8, 0.7, "Band on " + fill, fill=fill, color="inverse")
        assert _text_rgb(slide, "Band on " + fill) == theme.rgb(role), fill
    # the shape_text path: chips, label boxes, pills and text placed in a filled shape
    primitives.chip(deck, slide, 1.0, 2.5, "1")
    primitives.chip(deck, slide, 1.6, 2.5, "2", fill="structure")
    primitives.chip(deck, slide, 2.2, 2.5, "3", fill="structure", tcolor="highlight")
    furniture.label_box(deck, slide, 0.6, 3.8, 2.3, 0.6, "Ghost label", fill="ghost")
    furniture.pill(deck, slide, 3.0, 3.1, 1.3, 0.34, "Muted pill", "muted")
    filled = primitives.rect(deck, slide, 4.0, 4.0, 2.0, 1.0, fill="structure")
    primitives.shape_text(deck, filled, "Inferred fill")
    bare = primitives.rect(deck, slide, 7.0, 4.0, 2.0, 1.0, line="rule")
    primitives.shape_text(deck, bare, "No fill")
    primitives.tb(deck, slide, 7.0, 5.5, 2.0, 0.4, "Plain words")
    assert _text_rgb(slide, "Plain words") == theme.rgb("text")
    assert bare.line.color.rgb == theme.rgb("rule") and bare.line.width == 9525
    assert _text_rgb(slide, "1") == theme.rgb(_readable(theme, "highlight")) == theme.rgb("structure")
    assert _text_rgb(slide, "2") == theme.rgb("inverse")
    assert _text_rgb(slide, "3") == theme.rgb(_readable(theme, "structure", "highlight")) == theme.rgb("highlight")
    assert _text_rgb(slide, "Ghost label") == theme.rgb("structure")
    assert _text_rgb(slide, "Muted pill") == theme.rgb(_readable(theme, "muted")) == theme.rgb("text")
    assert _text_rgb(slide, "Inferred fill") == theme.rgb("inverse")
    assert _text_rgb(slide, "No fill") == theme.rgb("text")
    # size, weight, alignment, anchor and typeface follow the component
    for text, size, align in (("1", 13, "ctr"), ("Ghost label", 11.5, "l"), ("Muted pill", 10.5, "ctr")):
        run = _runs(slide, text)[0]
        paragraph = run._r.getparent()
        assert (run.font.size.pt, run.font.bold) == (size, True), text
        assert paragraph.find("{*}pPr").get("algn") == align, text
        assert paragraph.getparent().find("{*}bodyPr").get("anchor") == "ctr", text
        faces = [e.get("typeface") for e in run._r.find("{*}rPr") if e.tag.rsplit("}", 1)[1] in ("latin", "ea", "cs")]
        assert faces == [theme.font] * 3, text
    pill = next(s for s in slide.shapes if s.has_text_frame and s.text_frame.text == "Muted pill")
    assert pill.adjustments[0] == 0.5
    # on every fill the chosen role reads whenever one of the text roles can
    for fill in theme.roles:
        role = primitives.text_role(deck, fill)
        best = max(contrast(theme.hex(r), theme.hex(fill)) for r in TEXT_ROLES)
        assert contrast(theme.hex(role), theme.hex(fill)) >= min(FLOOR, best), fill


def test_crop_fill_writes_only_to_cache(make_deck, tmp_path):
    from PIL import Image
    from ucd.draw import primitives
    skill_before = _tree(SKILL)
    src = tmp_path / "in" / "photo.png"
    src.parent.mkdir()
    Image.new("RGB", (400, 200), (10, 20, 30)).save(src)
    cache = tmp_path / "cache"
    deck = make_deck(cache)
    before = {p for p in tmp_path.rglob("*")}
    out = Path(primitives.crop_fill(deck, src, "../escape.jpg", 1.0))
    tall = Path(primitives.crop_fill(deck, src, "tall.jpg", 0.5))
    created = {p for p in tmp_path.rglob("*")} - before
    assert out.parent.resolve() == cache.resolve() == tall.parent.resolve()
    assert out.is_file()
    assert {p for p in created if p.is_file()} == {out, tall}
    assert not (tmp_path / "escape.jpg").exists()
    with Image.open(out) as square, Image.open(tall) as narrow:
        assert (square.size, narrow.size) == ((200, 200), (100, 200))
    # a picture fits its box without distortion, centred on the point given
    slide = deck.new_slide()
    shape, w, h = primitives.fit_pic(deck, slide, src, 3.0, 2.0, 2.0, 2.0)
    assert (w, h) == (2.0, 1.0)
    assert (round(shape.left / 914400, 4), round(shape.top / 914400, 4)) == (2.0, 1.5)
    assert primitives.fit_pic(deck, slide, src, 3.0, 2.0, 4.0, 1.0)[1:] == (2.0, 1.0)
    # only the pictures of a .pptx are unpacked, and none is lost or written outside the folder
    pptx = tmp_path / "in" / "deck.pptx"
    with zipfile.ZipFile(pptx, "w") as z:
        z.writestr("ppt/media/image1.png", b"first")
        z.writestr("ppt/media/sub/image1.png", b"second")
        z.writestr("ppt/media/", b"")
        z.writestr("ppt/media/..", b"dots")
        z.writestr("ppt/media/Image2.png", b"upper")
        z.writestr("ppt/media/sub/image2.png", b"lower")
        z.writestr("ppt/slides/slide1.xml", b"<p/>")
    media = tmp_path / "media"
    written = [Path(p) for p in primitives.extract_media(pptx, media)]
    assert len(written) == len({p.name.casefold() for p in written}) == 4  # distinct on any file system
    assert all(p.parent == media for p in written)
    assert sorted(p.read_bytes() for p in written) == [b"first", b"lower", b"second", b"upper"]
    assert sorted(p.name for p in media.iterdir()) == sorted(p.name for p in written)
    assert not (tmp_path / "dots").exists()
    # nothing was written inside the skill folder
    assert _tree(SKILL) == skill_before


def test_missing_glyph_and_wide_word_reported_once(make_deck):
    from ucd.draw import furniture, measure, primitives
    deck = make_deck()
    slide = deck.new_slide()
    primitives.tb(deck, slide, 0.5, 0.5, 4.0, 0.5, "市場")
    primitives.tb(deck, slide, 0.5, 1.5, 4.0, 0.5, "市場 again")
    assert [w.kind for w in deck.report.warnings].count("missing_glyph") == 1
    second = deck.new_slide()
    primitives.tb(deck, second, 0.5, 0.5, 4.0, 0.5, "東京")
    furniture.content_slide(deck, "市場 entry plan")
    glyphs = [(w.slide_no, w.text) for w in deck.report.warnings if w.kind == "missing_glyph"]
    assert glyphs == [(1, "場市"), (2, "京東"), (3, "場市")]
    # a box drawn on slide 1 after later slides exist is reported against slide 1
    primitives.tb(deck, slide, 0.5, 3.0, 1.0, 0.5, "x" * 40)
    furniture.label_box(deck, slide, 0.5, 4.0, 1.0, 0.5, "y" * 40)
    primitives.bullets(deck, slide, 0.5, 5.0, 1.0, 0.5, ["z" * 40])
    wide = [(w.slide_no, w.text) for w in deck.report.warnings if w.kind == "word_too_wide"]
    assert wide == [(1, "x" * 40), (1, "y" * 40), (1, "z" * 40)]
    # the boundary, and a word joined by no-break spaces, which never wraps at them
    assert measure.width_pt("W" * 6, 12) < 72.0 < measure.width_pt("W" * 7, 12)
    before = len(deck.report.warnings)
    primitives.tb(deck, second, 0.5, 1.0, 1.0, 0.5, "WWWWWW and")
    assert _new(deck, before, "word_too_wide") == []
    primitives.tb(deck, second, 0.5, 2.0, 1.0, 0.5, "WWWWWWW and")
    # a word the wrap keeps whole, inside its 0.01 pt tolerance, is not too wide
    primitives.tb(deck, second, 0.5, 4.0, (measure.width_pt("W" * 6, 12) - 0.005) / 72.0, 0.5, "W" * 6)
    primitives.tb(deck, second, 0.5, 3.0, 1.0, 0.5, "Harbour\u00a0Line\u00a0ferry")
    assert [(w.slide_no, w.text) for w in _new(deck, before, "word_too_wide")] == [
        (2, "WWWWWWW"), (2, "Harbour\u00a0Line\u00a0ferry")]
    # carriage returns and other control characters never reach the slide as escaped text
    third = deck.new_slide()
    primitives.tb(deck, third, 0.5, 0.5, 4.0, 1.0, "Line one\r\nLine two\rLine three\vLine four")
    primitives.tb(deck, third, 0.5, 2.0, 4.0, 1.0, [[("Run one\r\n", {}), ("run\x07 two", {})]])
    texts = [p.text for shp in third.shapes if shp.has_text_frame for p in shp.text_frame.paragraphs]
    assert texts == ["Line one", "Line two", "Line three", "Line four", "Run one run two"]
    xml = b"".join(shp._element.xml.encode() for shp in third.shapes)
    assert b"_x00" not in xml
    # the slide furniture's text is checked for missing glyphs too
    furniture.content_slide(deck, "Fleet plan", source="Source: 港務局")
    assert [(w.slide_no, w.text) for w in deck.report.warnings if w.kind == "missing_glyph"][-1] == (5, "務局港")
