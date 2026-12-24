"""Restyle mode: an old deck read back as slides and numbers, the spec new_spec.py starts from it, and the two rules
that hold the new deck to the old one."""
import io

import pytest

from ucd.extract.old_deck import old_numbers, old_slides

DIAGRAM = "http://schemas.openxmlformats.org/drawingml/2006/diagram"
MAIN = "http://schemas.openxmlformats.org/drawingml/2006/main"


def _figures(slide) -> list:
    return [(number.text, number.value, number.unit) for number in old_numbers(slide)]


def _one(*lines: str, name: str = "Body", number: int = 1):
    """The one slide of a deck whose shape holds the lines."""
    return old_slides("\n".join(["[s%d/%s]" % (number, name), *lines]), number)[-1]


def test_slides_come_back_in_order_with_empty_ones():
    text = "[s1/Title]\nFares rise\n[s3/Left [a]]\nOne\n\nTwo\n[s3/notes]\nSay this"
    slides = old_slides(text, 4)
    assert [slide.number for slide in slides] == [1, 2, 3, 4]
    assert slides[0].blocks == (("Title", ("Fares rise",)),)
    assert slides[1].blocks == () and slides[3].blocks == ()
    assert slides[2].blocks == (("Left [a]", ("One", "Two")), ("notes", ("Say this",)))
    assert old_slides("", 2)[1].blocks == ()


@pytest.mark.parametrize("line, expected", [
    ("Cost is $3.2 million, or 58% of sales", [("$3.2 million", 3.2, "$M"), ("58%", 58, "%")]),
    ("Up 4.5 percent to 1,234 riders", [("4.5 percent", 4.5, "%"), ("1,234", 1234, "")]),
    ("$1.2bn, 40k seats, 2.4x and -7%", [("$1.2bn", 1.2, "$B"), ("40k", 40, "K"), ("2.4x", 2.4, "x"), ("-7%", -7, "%")]),
    ("Revenue: 2024 = 44.1; 2025 = 48.5", [("44.1", 44.1, ""), ("48.5", 48.5, "")]),
    ("A market of $2 trillion", [("$2 trillion", 2, "$ trillion")]),
    ("Half is .5 of it", [(".5", .5, "")]),
    ("Q3 2026, FY26, H1, Phase 2 and the PS5", []),
    ("2. Close 3 ports", [("3", 3, "")]),
    ("12) Act now", []),
    ("58% then 58% again", [("58%", 58, "%")]),
    # units and scales however they are glued or spelt
    ("$1.2Bn, $2.5T, $2.5tn, $3.2MM and 2.5mln", [("$1.2Bn", 1.2, "$B"), ("$2.5T", 2.5, "$ trillion"), ("$3.2MM", 3.2, "$M"),
                                                 ("2.5mln", 2.5, "M")]),
    ("\u20ac5Mio, 3 Mrd and $4.1 bn", [("\u20ac5Mio", 5, "\u20acM"), ("3 Mrd", 3, "B"), ("$4.1 bn", 4.1, "$B")]),
    ("50bps, 35pp, 200MW, 15GB, 45min and 10yrs", [("50bps", 50, "bps"), ("35pp", 35, "pp"), ("200MW", 200, "MW"),
                                                  ("15GB", 15, "GB"), ("45min", 45, "min"), ("10yrs", 10, "yrs")]),
    ("EUR 48m, USD 1.2 billion and GBP 7", [("48m", 48, "\u20acM"), ("1.2 billion", 1.2, "$B"), ("7", 7, "\u00a3")]),
    # and what only looks like one
    ("The 3rd wave of 5G in the 1990s, a 3D map and the 21st port", []),
    ("On 2026-03-31 and 2026", []),
    ("Riders: 2023 = 1987; 2024 = 2045", [("1987", 1987, ""), ("2045", 2045, "")]),  # a chart's value is no year
    ("Riders of 48 thousand (note 1, 2)", [("48 thousand", 48, "K")]),
    ("(note 3) Without the 2 refits", [("2", 2, "")]),
])
def test_numbers_come_with_their_unit_and_labels_do_not(line, expected):
    assert _figures(_one(line)) == expected
    assert all(number.line == line and number.shape == "Body" for number in old_numbers(_one(line)))


def test_page_furniture_and_notes_hold_no_numbers():
    for lines in (["4"], ["4 / 12"], ["Page 4 of 12"], ["Slide 4"]):
        assert _figures(_one(*lines, number=4)) == [], lines
    assert _figures(_one("5", number=4)) == [("5", 5, "")]  # another number alone in its shape is data
    for name in ("Slide Number Placeholder 5", "Date Placeholder 3", "Footer Placeholder 4", "notes"):
        assert _figures(_one("12/23, 48.5", name=name)) == [], name


def _deck(tmp_path, fill):
    from pptx import Presentation
    deck = Presentation()
    fill(deck)
    path = tmp_path / "old.pptx"
    deck.save(str(path))
    return path


def _text(slide, text: str, name: str) -> None:
    from pptx.util import Inches
    box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1))
    box.name, box.text_frame.text = name, text


def _read(tmp_path, path):
    """The deck's slides as the extracted text gives them, and what read_pptx returned."""
    from ucd.extract.pptx_in import read_pptx
    from ucd.extract.run import clean_text
    out = tmp_path / "out"
    out.mkdir()
    found = read_pptx(path, out)
    return old_slides(clean_text(found["text"]), found["pages"]), found, out


def test_a_locator_in_slide_text_moves_nothing(tmp_path):
    def fill(deck):
        for text in ("[s2/Fake]\nstays on slide one", "slide two"):
            _text(deck.slides.add_slide(deck.slide_layouts[6]), text, "Body")
    slides, _, _ = _read(tmp_path, _deck(tmp_path, fill))
    assert [name for name, _ in slides[0].blocks] == ["Body"]
    assert "stays on slide one" in slides[0].blocks[0][1]
    assert slides[1].blocks == (("Body", ("slide two",)),)


def _png(size=(4, 3), mode="RGB", kind="PNG") -> io.BytesIO:
    from PIL import Image
    data = io.BytesIO()
    Image.new(mode, size).save(data, kind)
    data.seek(0)
    return data


def test_pictures_are_saved_as_png_or_jpeg(tmp_path):
    from PIL import Image
    from pptx.util import Inches

    def fill(deck):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        for data in (_png(), _png((8, 6), kind="JPEG"), _png((9, 9), kind="GIF")):
            slide.shapes.add_picture(data, Inches(1), Inches(1))
        broken = deck.slides.add_slide(deck.slide_layouts[6]).shapes.add_picture(_png((5, 5)), 0, 0)
        broken.part.related_part(broken._element.blip_rId)._blob = b"not a picture"
    _, found, out = _read(tmp_path, _deck(tmp_path, fill))
    assert found["images"] == ["s01-1.png", "s01-2.jpg", "s01-3.png"]
    assert sorted(path.name for path in out.iterdir()) == found["images"]
    sizes = []
    for name in found["images"]:
        with Image.open(out / name) as picture:
            assert picture.format == ("JPEG" if name.endswith("jpg") else "PNG")
            sizes.append(picture.size)
    assert sizes == [(4, 3), (8, 6), (9, 9)]
    first, second = found["warnings"]
    assert "slide 1 holds 3 pictures" in first and "s01-1.png" in first
    assert second.startswith("slide 2 holds something that was not read")


def test_a_cropped_picture_keeps_its_crop(tmp_path):
    from PIL import Image

    def fill(deck):
        picture = deck.slides.add_slide(deck.slide_layouts[6]).shapes.add_picture(_png((100, 50)), 0, 0)
        picture.crop_left, picture.crop_right, picture.crop_top, picture.crop_bottom = 0.25, 0.25, 0.1, -0.2
        gone = deck.slides.add_slide(deck.slide_layouts[6]).shapes.add_picture(_png((10, 10)), 0, 0)
        gone.crop_left, gone.crop_right = 0.6, 0.6
    _, found, out = _read(tmp_path, _deck(tmp_path, fill))
    assert found["images"] == ["s01-1.png"] and found["warnings"][1].startswith("slide 2 holds something")
    with Image.open(out / "s01-1.png") as picture:
        assert picture.size == (50, 45)  # what the old slide hid stays hidden


def test_a_hidden_slide_is_named(tmp_path):
    def fill(deck):
        for shown in (None, "0", "1"):
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            _text(slide, "Fares", "Body")
            if shown is not None:
                slide._element.set("show", shown)
    _, found, _ = _read(tmp_path, _deck(tmp_path, fill))
    [warning] = found["warnings"]
    assert warning.startswith("slide 2 is hidden")


def test_smartart_text_is_read(tmp_path):
    from pptx.opc.package import Part
    from pptx.opc.packuri import PackURI
    from pptx.oxml import parse_xml

    def fill(deck):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        points = "".join("<dgm:pt><dgm:t><a:p><a:r><a:t>%s</a:t></a:r></a:p></dgm:t></dgm:pt>" % text
                         for text in ("Plan", "Save $4 million"))
        data = '<dgm:dataModel xmlns:dgm="%s" xmlns:a="%s"><dgm:ptLst>%s<dgm:pt/></dgm:ptLst></dgm:dataModel>' % (
            DIAGRAM, MAIN, points)
        part = Part(PackURI("/ppt/diagrams/data1.xml"),
                    "application/vnd.openxmlformats-officedocument.drawingml.diagramData+xml", deck.part.package,
                    data.encode())
        rel = slide.part.relate_to(part, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/diagramData")
        slide.shapes._spTree.append(parse_xml(
            '<p:graphicFrame xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="%s" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><p:nvGraphicFramePr>'
            '<p:cNvPr id="9" name="Steps"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="0" '
            'y="0"/><a:ext cx="9" cy="9"/></p:xfrm><a:graphic><a:graphicData uri="%s"><dgm:relIds xmlns:dgm="%s" '
            'r:dm="%s"/></a:graphicData></a:graphic></p:graphicFrame>' % (MAIN, DIAGRAM, DIAGRAM, rel)))
    slides, found, _ = _read(tmp_path, _deck(tmp_path, fill))
    assert slides[0].blocks == (("Steps", ("Plan", "Save $4 million")),)
    assert _figures(slides[0]) == [("$4 million", 4, "$M")]
    assert found["warnings"] == ["slide 1 holds a SmartArt drawing; its text was read, its layout was not"]


def test_a_chart_shown_in_percent_reads_in_percent(tmp_path):
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches

    def fill(deck):
        for own, labels in (("0%", None), ("General", "0.0%"), ("General", None)):
            data = CategoryChartData(number_format=own)
            data.categories = ["2024", "2025"]
            data.add_series("Share", (0.07, 0.585))
            chart = deck.slides.add_slide(deck.slide_layouts[6]).shapes.add_chart(
                XL_CHART_TYPE.COLUMN_CLUSTERED, 0, 0, Inches(4), Inches(3), data).chart
            if labels:
                chart.plots[0].has_data_labels = True
                chart.plots[0].data_labels.number_format = labels
                chart.plots[0].data_labels.number_format_is_linked = False
    slides, _, _ = _read(tmp_path, _deck(tmp_path, fill))
    assert [slide.blocks[0][1] for slide in slides] == [
        ("Share: 2024 = 7%; 2025 = 58.5%",), ("Share: 2024 = 7%; 2025 = 58.5%",), ("Share: 2024 = 0.07; 2025 = 0.585",)]


def test_a_count_of_the_rows_is_no_number():
    def slide(*blocks, number=1):
        text = "\n".join("[s%d/%s]\n%s" % (number, name, "\n".join(lines)) for name, lines in blocks)
        return old_slides(text, number)[-1]
    # the slide's own number, here 1, and the chips share a figure
    chips = slide(("Page", ["1"]), ("Chip", ["1"]), ("A", ["Close ports"]), ("Chip", ["02"]), ("B", ["Cut 40 posts"]), ("Chip", ["3"]))
    assert _figures(chips) == [("40", 40, "")]
    table = slide(("Table", ["# Step Cost", "1 Close ports 3.2", "2 Cut posts 4.1", "3 Sell ships 1"]))
    assert _figures(table) == [("3.2", 3.2, ""), ("4.1", 4.1, ""), ("1", 1, "")]
    assert _figures(slide(("A", ["3"]), ("B", ["7"]))) == [("3", 3, ""), ("7", 7, "")]  # no count from 1
    assert _figures(slide(("A", ["1"]), number=2)) == [("1", 1, "")]
    # a list that starts with small letters counts things, and is no count of its rows
    assert [value for _, value, _ in _figures(slide(("A", ["1 new terminal", "2 new ferries", "3 new crews"])))] == [1, 2, 3]
    assert _figures(slide(("A", ["1 New terminal", "2 New ferries"]))) == []
    # in a table the first cell counts the rows, whatever follows it, and only a cell under a header holds a year as data
    table = slide(("Table", ["# | Step | Riders", "1 | new terminal | 2000", "2 | new crews | 1950"]))
    assert [value for _, value, _ in _figures(table)] == [2000, 1950]
    assert _figures(slide(("A", ["Board | March 2026"]))) == []


# the two rules: the fixtures of U-S3 and U-S4 prove each case raises its rule; here, what they say and what they miss

OLD_TEXT = """[s1/Title]
Harbour Line review
[s2/Title]
Leasing is cheaper
[s2/Body]
The lease costs $3.2 million a year
A refit costs $12.0 million, 58% more than in 2020
Route plan for Pier 9
[s3/Chart]
Revenue: 2024 = 71.123; 2025 = 66.5"""


def _restyled(folder, changes=(), text=OLD_TEXT, slides=None, count=3):
    """base-case as a restyled deck of an old deck of three slides, and its findings by (rule, message)."""
    from test_modes import _document
    from test_rule_fixtures import _check, as_mode
    import jsonpatch
    document = as_mode(_document(), "restyle")
    first, second = (slide["id"] for slide in document["slides"][:2])
    document["restyle"] = {"input_id": "in-2", "old_slides": count, "slides": slides if slides is not None else [
        {"from": 1, "to": [], "why": "the old cover"},
        {"from": 2, "to": [first, second], "dropped": [{"text": "58%", "why": "the refit cost shows it"}]},
        {"from": 3, "to": [second], "dropped": [{"text": "71.123", "why": "older year"}, {"text": "66.5", "why": "x"}]}]}
    document = jsonpatch.apply_patch(document, list(changes))
    source = folder / "in-2.txt"
    folder.mkdir()
    source.write_text(text, encoding="utf-8")
    result = _check(folder / "spec", document, [source])
    assert result.crashed == (), result.findings
    return [(f.rule, f.pointer, f.message) for f in result.findings if f.rule in ("U-S3", "U-S4", "SCHEMA")]


def _set(pointer, value, op="replace"):
    return {"op": op, "path": pointer, "value": value}


def test_every_old_number_is_shown_or_named_as_left_out(tmp_path):
    names = _set("/meta/names", ["Pier 9"], "add")
    assert _restyled(tmp_path / "a", [names]) == []
    # without the name, Pier 9 holds a number; a number whose entry is gone is asked for, once, with its line
    [(rule, pointer, message)] = _restyled(tmp_path / "b", [_set("/restyle/slides/1/dropped", [])])
    assert (rule, pointer) == ("U-S4", "/restyle/slides/1")
    assert "old slide 2 shows" in message and "58% " in message and "9 " in message and "$3.2" not in message
    assert "A refit costs $12.0 million, 58% more than in 2020" in message
    # a slide it maps to that is still a ghost is not compared yet
    assert _restyled(tmp_path / "c", [names, _set("/restyle/slides/1/dropped", []),
                                      _set("/slides/1/status", "ghost")]) == []
    # an old slide that leads nowhere has given its reason already
    assert _restyled(tmp_path / "d", [names, _set("/restyle/slides/2", {"from": 3, "to": [], "why": "cut"})]) == []


def test_an_old_number_counts_as_shown_in_each_form(tmp_path):
    names, bare = _set("/meta/names", ["Pier 9"], "add"), _set("/restyle/slides/2/dropped", [])

    def shown(name, text, value, unit, decimals=None, more=()):
        point = {"id": "seen", "label": "Seen", "value": value, "unit": unit, "period": "2025", "source_id": "src-case",
                 "excerpt": text, **({} if decimals is None else {"decimals": decimals})}
        found = _restyled(tmp_path / name, [names, bare, _set("/data_points/-", point, "add"),
                                            _set("/slides/1/source", "Source: old deck, {seen}"), *more],
                          "[s3/Chart]\n" + text)
        return not any(rule == "U-S4" for rule, _, _ in found)
    assert shown("same", "Cost $7.5 million", 7.5, "$M")
    assert shown("rounded", "Revenue: 2024 = 44.123456", 44.1, "$M")  # a chart holds more decimals than its label
    assert not shown("too-rounded", "Growth 1.4", 1, "")
    assert not shown("other", "Cost $7.5 million", 7.6, "$M")
    assert not shown("no-share", "Share 58%", 58, "ferries")
    assert not shown("scale", "Cost $7.5 billion", 7.5, "$M")
    assert shown("word", "Close 3 ports", 9, "", more=[_set("/slides/1/footnotes", ["Three ports close"], "add")])
    assert shown("literal", "Wave 2 of 7", 9, "", more=[
        _set("/slides/1/footnotes", ["Wave 2 of 7"], "add"),
        _set("/slides/1/literals", [{"text": "2 of 7", "why": "a step of the plan"}], "add")])


def test_the_map_is_whole_and_names_what_is_there(tmp_path):
    names = _set("/meta/names", ["Pier 9"], "add")

    def said(name, *changes, **kw):
        found = _restyled(tmp_path / name, [names, *changes], **kw)
        assert {rule for rule, _, _ in found} <= {"U-S3"}, found
        return " | ".join(message for _, _, message in found)
    assert "no restyle block" in said("none", {"op": "remove", "path": "/restyle"})
    assert "old slide 1 is not in the map" in said("short", {"op": "remove", "path": "/restyle/slides/0"})
    assert "old slide 1 is in the map twice" in said("twice", _set("/restyle/slides/-", {"from": 1, "to": [], "why": "x"}, "add"))
    assert "there is no old slide 4" in said("far", _set("/restyle/slides/-", {"from": 4, "to": [], "why": "x"}, "add"))
    assert "gone" in said("gone", _set("/restyle/slides/1/to/0", "gone"))
    assert "no why" in said("why", _set("/restyle/slides/0", {"from": 1, "to": []}))
    assert "70%" in said("stray", _set("/restyle/slides/1/dropped/-", {"text": "70%", "why": "x"}, "add"))
    assert "in-9" in said("input", _set("/restyle/input_id", "in-9"))
    assert "in-1" in said("kind", _set("/restyle/input_id", "in-1"))
    assert "holds slide 3" in said("count", _set("/restyle/old_slides", 2), {"op": "remove", "path": "/restyle/slides/2"})
    assert "cannot be read" in said("text", _set("/inputs/1/text_path", "inputs/none.txt"))


def test_the_summary_names_each_number_left_out(tmp_path):
    from ucd.emit.summary import _dropped
    from ucd.spec.load import load_spec
    names = _set("/meta/names", ["Pier 9"], "add")
    changes = [names, _set("/restyle/slides/2", {"from": 3, "to": [], "why": "cut " + chr(0x2014) + " old"}),
               _set("/restyle/slides/1/dropped/-", {"text": "$3.2 million", "why": "but it is shown"}, "add")]
    _restyled(tmp_path / "a", changes)
    assert _dropped(load_spec(tmp_path / "a" / "spec")) == [
        {"old_slide": 2, "text": "58%", "why": "the refit cost shows it"},
        {"old_slide": 3, "text": "71.123", "why": "cut - old"}, {"old_slide": 3, "text": "66.5", "why": "cut - old"}]
