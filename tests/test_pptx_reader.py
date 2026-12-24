"""What the PPTX reader makes of a slide that a plain copy of its text would get wrong: footnote marks, decimal commas,
tables and charts whose labels differ from their values, and pictures."""
import io

import pytest

from test_restyle import _deck, _figures, _png, _read, _text

EMU = 914400


def _runs(paragraph, *pieces) -> None:
    """Fill a paragraph with runs; a piece in a tuple is raised, as a footnote mark is."""
    for piece in pieces:
        run = paragraph.add_run()
        run.text = piece[0] if isinstance(piece, tuple) else piece
        if isinstance(piece, tuple):
            run._r.get_or_add_rPr().set("baseline", "30000")


def _box(deck, name="Body"):
    slide = deck.slides[0] if len(deck.slides) else deck.slides.add_slide(deck.slide_layouts[6])
    box = slide.shapes.add_textbox(0, 0, EMU, EMU)
    box.name = name
    return box.text_frame.paragraphs[0]


@pytest.mark.parametrize("pieces, line, figures", [
    (("Ridership of 48", ("1",), " thousand a day"), "Ridership of 48 thousand a day (note 1)", [("48 thousand", 48, "K")]),
    (("Revenue of $12.4", ("2,3",), " million"), "Revenue of $12.4 million (note 2,3)", [("$12.4 million", 12.4, "$M")]),
    (("A share of 58%", ("a",)), "A share of 58% (note a)", [("58%", 58, "%")]),
    (("$48m", ("2",), " a year"), "$48m a year (note 2)", [("$48m", 48, "$M")]),
    ((("1",), " Without the 3 refits"), "(note 1) Without the 3 refits", [("3", 3, "")]),
    (("A pier of 200 m", ("2",)), "A pier of 200 m2", [("200", 200, "")]),
    (("On the 3", ("rd",), " of May"), "On the 3rd of May", []),
])
def test_a_raised_mark_is_no_part_of_a_number(tmp_path, pieces, line, figures):
    slides, _, _ = _read(tmp_path, _deck(tmp_path, lambda deck: _runs(_box(deck), *pieces)))
    assert slides[0].blocks == (("Body", (line,)),)
    assert _figures(slides[0]) == figures


def _table(deck, *rows):
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    table = slide.shapes.add_table(len(rows), len(rows[0]), 0, 0, 4 * EMU, EMU)
    table.name = "Table"
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            table.table.cell(r, c).text = text
    return table.table


def test_a_table_keeps_its_cells_apart(tmp_path):
    def fill(deck):
        table = _table(deck, ("Route", "2024", "2025"), ("North", "2000", ""), ("South\nand east", "1950", "(3.1)"))
        paragraph = table.cell(1, 2).text_frame.paragraphs[0]
        _runs(paragraph, "7", ("1",))
    slides, _, _ = _read(tmp_path, _deck(tmp_path, fill))
    assert slides[0].blocks[0][1] == ("Route | 2024 | 2025", "North | 2000 | 7 (note 1)", "South and east | 1950 | (3.1)")
    # under a year in the header, a number that reads like a year is data
    assert [value for _, value, _ in _figures(slides[0])] == [2000, 7, 1950, -3.1]  # in brackets, a loss


def _chart(deck, kind, categories, values, number_format="General", edit=lambda chart: None):
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    data = CategoryChartData(number_format=number_format)
    data.categories = categories
    data.add_series("Riders", values)
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    edit(slide.shapes.add_chart(getattr(XL_CHART_TYPE, kind), 0, 0, 4 * EMU, 3 * EMU, data).chart)


def test_a_chart_reads_as_its_audience_saw_it(tmp_path):
    import datetime

    def shares(chart, places="0%"):
        chart.plots[0].has_data_labels = True
        labels = chart.plots[0].data_labels
        labels.show_percentage, labels.show_value = True, False
        labels.number_format, labels.number_format_is_linked = places, False

    def titled(chart):
        chart.value_axis.has_title = True
        chart.value_axis.axis_title.text_frame.text = "$ million, without 7% tax"

    def fill(deck):
        days = [datetime.date(2025, month, 1) for month in (1, 2, 3)]
        _chart(deck, "LINE", days, (41.2, 43, 44))
        _chart(deck, "LINE", [datetime.date(2025, 1, day) for day in (6, 13)], (41.2, 43))
        _chart(deck, "PIE", ["North", "South", "Island"], (1200, 2100, 700), edit=shares)
        _chart(deck, "PIE", ["North", "South"], (1, 2), edit=lambda chart: shares(chart, "0.0%"))
        _chart(deck, "COLUMN_CLUSTERED", ["2022", "2023"], (1850, 1987), edit=titled)
    slides, _, _ = _read(tmp_path, _deck(tmp_path, fill))
    assert [slide.blocks[0][1] for slide in slides] == [
        ("Riders: Jan 2025 = 41.2; Feb 2025 = 43; Mar 2025 = 44",), ("Riders: 2025-01-06 = 41.2; 2025-01-13 = 43",),
        ("Riders: North = 30%; South = 53%; Island = 18%",
         "Values behind the shares: Riders: North = 1200; South = 2100; Island = 700"),
        ("Riders: North = 33.3%; South = 66.7%", "Values behind the shares: Riders: North = 1; South = 2"),
        ("Axis: $ million, without 7% tax", "Riders: 2022 = 1850; 2023 = 1987")]
    assert [[value for _, value, _ in _figures(slide)] for slide in slides] == [
        [41.2, 43, 44], [41.2, 43], [30, 53, 18], [33.3, 66.7], [7, 1850, 1987]]


GERMAN = ("Umsatz 3,5 Mio. Euro", "Marge 12,5%", "Kosten 1.234.567 Euro", "Personal 1.850 Stellen, 3 500 im Jahr 2025",
          "Stand 31.03.2025", "Bilanz 1.234,56")


def test_decimal_commas_become_points(tmp_path):
    def fill(deck):
        _text(deck.slides.add_slide(deck.slide_layouts[6]), "\n".join(GERMAN), "Body")
        _chart(deck, "COLUMN_CLUSTERED", ["2024", "2025"], (1.234, 48.5))
    slides, found, _ = _read(tmp_path, _deck(tmp_path, fill))
    assert slides[0].blocks[0][1] == (
        "Umsatz 3.5 Mio. Euro", "Marge 12.5%", "Kosten 1,234,567 Euro", "Personal 1,850 Stellen, 3,500 im Jahr 2025",
        "Stand 31.03.2025", "Bilanz 1,234.56")
    assert slides[1].blocks[0][1] == ("Riders: 2024 = 1.234; 2025 = 48.5",)  # a chart's values never had a comma
    [warning] = found["warnings"]
    assert "decimal comma" in warning and "12,5" in warning


@pytest.mark.parametrize("lines, warned", [
    (("Fares rose 4.5% to 1,234 riders", "Tiers 1,2 and 3"), False), (("Options 1,2 and 3",), False),
    (("Fares rose 4.5%", "Riders 3.25", "Marge 12,5%"), True)])
def test_a_deck_with_decimal_points_keeps_its_commas(tmp_path, lines, warned):
    def fill(deck):
        _text(deck.slides.add_slide(deck.slide_layouts[6]), "\n".join(lines), "Body")
    slides, found, _ = _read(tmp_path, _deck(tmp_path, fill))
    assert slides[0].blocks[0][1] == lines
    assert ["decimal comma" in warning for warning in found["warnings"]] == [True] * warned


def test_a_currency_code_stands_apart_from_its_number(tmp_path):
    def fill(deck):
        _text(deck.slides.add_slide(deck.slide_layouts[6]), "EUR48m, CHF12m, Rp500 and PS5", "Body")
    slides, _, _ = _read(tmp_path, _deck(tmp_path, fill))
    assert slides[0].blocks[0][1] == ("EUR 48m, CHF 12m, Rp 500 and PS5",)
    assert _figures(slides[0]) == [("48m", 48, "€M"), ("12m", 12, "M"), ("500", 500, "")]


def test_page_furniture_is_known_by_its_kind_not_its_name(tmp_path):
    from pptx.oxml import parse_xml

    def fill(deck):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        for k, (kind, name, text) in enumerate((("dt", "Datumsplatzhalter 3", "31.03.2025"),
                                                ("ftr", "Fusszeile 4", "Version 3.2"), ("sldNum", "Nummer 5", "7"))):
            slide.shapes._spTree.append(parse_xml(
                '<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.'
                'openxmlformats.org/drawingml/2006/main"><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr/><p:nvPr>'
                '<p:ph type="%s" idx="%d"/></p:nvPr></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:p><a:r><a:t>%s</a:t>'
                '</a:r></a:p></p:txBody></p:sp>' % (20 + k, name, kind, 10 + k, text)))
        _text(slide, "Penalty of $77 million", "notes")
        slide.notes_slide.notes_text_frame.text = "Say $5 million"
    slides, _, _ = _read(tmp_path, _deck(tmp_path, fill))
    assert "Version 3.2" in str(slides[0].blocks)  # still read, for the footer may name the author
    assert _figures(slides[0]) == [("$77 million", 77, "$M")]  # a text box named notes is no speaker note
    assert slides[0].blocks[-1] == ("notes", ("Say $5 million",))


# pictures


def _opened(path):
    from PIL import Image
    with Image.open(path) as picture:
        picture.load()
        return picture.format, picture.size, picture.convert("RGB")


def _photo(size=(80, 40), left="red", right="blue"):
    """A JPEG whose left half and right half differ, so a turn or a mirror shows."""
    from PIL import Image
    picture = Image.new("RGB", size, right)
    picture.paste(left, (0, 0, size[0] // 2, size[1]))
    data = io.BytesIO()
    picture.save(data, "JPEG", quality=90)
    return data


def test_a_photo_stays_as_it_is_and_a_changed_one_stays_a_photo(tmp_path):
    photo = _photo()

    def fill(deck):
        def add():
            photo.seek(0)
            return deck.slides.add_slide(deck.slide_layouts[6]).shapes.add_picture(photo, 0, 0)
        add()
        add().crop_left = 0.5
        add().rotation = 90
        add()._element.spPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}xfrm").set("flipH", "1")
    _, found, out = _read(tmp_path, _deck(tmp_path, fill))
    assert found["images"] == ["s0%d-1.jpg" % n for n in (1, 2, 3, 4)]
    assert (out / "s01-1.jpg").read_bytes() == photo.getvalue()
    whole, half, turned, mirrored = (_opened(out / name) for name in found["images"])
    assert [found[:2] for found in (whole, half, turned, mirrored)] == [
        ("JPEG", (80, 40)), ("JPEG", (40, 40)), ("JPEG", (40, 80)), ("JPEG", (80, 40))]

    def colour(picture, x, y):
        red, _, blue = picture[2].getpixel((x, y))
        return "red" if red > blue else "blue"
    assert colour(half, 20, 20) == "blue"
    assert (colour(turned, 20, 10), colour(turned, 20, 70)) == ("red", "blue")  # turned clockwise: left goes to the top
    assert (colour(mirrored, 10, 20), colour(mirrored, 70, 20)) == ("blue", "red")


def test_a_shape_filled_with_a_picture_and_a_shared_id(tmp_path):
    from pptx.oxml import parse_xml

    def fill(deck):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        picture = slide.shapes.add_picture(_png((8, 8)), 0, 0)
        _text(slide, "Saving of $9.9 million a year", "Body")
        body = slide.shapes[1]
        body._element.nvSpPr.cNvPr.set("id", str(picture.shape_id))  # as in decks merged by other tools
        link = picture._element.blip_rId
        body._element.spPr.append(parse_xml(
            '<a:blipFill xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.'
            'openxmlformats.org/officeDocument/2006/relationships"><a:blip r:embed="%s"/><a:srcRect l="50000"/>'
            '<a:stretch><a:fillRect/></a:stretch></a:blipFill>' % link))
    slides, found, out = _read(tmp_path, _deck(tmp_path, fill))
    assert slides[0].blocks == (("Body", ("Saving of $9.9 million a year",)),)
    assert found["images"] == ["s01-1.png", "s01-2.png"]
    assert _opened(out / "s01-2.png")[1] == (4, 8)  # its crop holds as well
    assert found["warnings"] == [found["warnings"][0]] and "2 pictures" in found["warnings"][0]


def test_the_text_is_left_before_the_pictures_are_read(tmp_path, monkeypatch):
    from ucd.extract import pptx_in
    from ucd.extract.pdf import PICTURES_CUT

    def fill(deck):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_picture(_png(), 0, 0)
        _text(slide, "Fares rise 4%", "Body")

    def stopped(*args):
        raise SystemExit
    monkeypatch.setattr(pptx_in, "save_pictures", stopped)
    left = []
    with pytest.raises(SystemExit):
        pptx_in.read_pptx(_deck(tmp_path, fill), tmp_path, left.append)
    [found] = left
    assert "Fares rise 4%" in found["text"] and found["images"] == [] and found["warnings"] == [PICTURES_CUT]


def test_a_locked_deck_is_named_as_one(tmp_path):
    from ucd.extract.pptx_in import read_pptx
    locked = tmp_path / "locked.pptx"
    locked.write_bytes(bytes.fromhex("d0cf11e0a1b11ae1") + bytes(512))
    found = read_pptx(locked, tmp_path)
    assert found["text"] is None and "password" in found["warnings"][0] and ".ppt" in found["warnings"][0]


def test_a_percent_sign_counts_only_where_it_scales_the_value(tmp_path):
    def labelled(places, value=True, percentage=False):
        def edit(chart):
            chart.plots[0].has_data_labels = True
            labels = chart.plots[0].data_labels
            labels.number_format, labels.number_format_is_linked = places, False
            labels.show_value, labels.show_percentage = value, percentage
        return edit

    def fill(deck):
        for number_format in ('0"%"', "0\\%", "#,##0.0_%_);\\(#,##0.0\\)_%", "[Red]0%"):
            _chart(deck, "COLUMN_CLUSTERED", ["2024", "2025"], (58, 61), number_format)
        _chart(deck, "COLUMN_CLUSTERED", ["2024", "2025"], (58, 61), edit=labelled('0"%"'))
        _chart(deck, "COLUMN_CLUSTERED", ["2024", "2025"], (0.58, 0.61), edit=labelled("0.0%"))
        _chart(deck, "BAR_STACKED", ["A; B = C", "D"], (1, 2), edit=labelled("0%", value=False, percentage=True))
        _chart(deck, "PIE", ["A", "B"], (120, 60), edit=labelled("0%", percentage=True))
    slides, _, _ = _read(tmp_path, _deck(tmp_path, fill))
    plain, percent = "Riders: 2024 = 58; 2025 = 61", "Riders: 2024 = 58%; 2025 = 61%"
    assert [slide.blocks[0][1][0] for slide in slides] == [
        plain, plain, plain, "Riders: 2024 = 5800%; 2025 = 6100%", plain, percent, "Riders: A, B is C = 1; D = 2",
        "Riders: A = 120; B = 60"]


def test_text_typed_into_a_chart_is_read(tmp_path):
    def edit(chart):
        chart.category_axis.has_title = True
        chart.category_axis.axis_title.text_frame.text = "Terminal"
        chart.plots[0].series[0].points[1].data_label.text_frame.text = "up 63% on plan"
    slides, _, _ = _read(tmp_path, _deck(tmp_path, lambda deck: _chart(
        deck, "COLUMN_CLUSTERED", ["North", "South"], (44.1, 71.8), edit=edit)))
    assert slides[0].blocks[0][1] == ("Axis: Terminal", "Riders: North = 44.1; South = 71.8", "Label: up 63% on plan")
    assert [text for text, _, _ in _figures(slides[0])] == ["44.1", "71.8", "63%"]


def test_a_picture_behind_the_slide_is_saved_and_one_that_cannot_be_is_named(tmp_path):
    from pptx.oxml import parse_xml

    def fill(deck):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        picture = slide.shapes.add_picture(_png((8, 8)), 0, 0)
        slide._element.cSld.insert(0, parse_xml(
            '<p:bg xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.'
            'openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships"><p:bgPr><a:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></a:blipFill>'
            '<a:effectLst/></p:bgPr></p:bg>' % picture._element.blip_rId))
        picture._element.getparent().remove(picture._element)
        broken = deck.slides.add_slide(deck.slide_layouts[6]).shapes.add_picture(_png((5, 5)), 0, 0)
        broken.part.related_part(broken._element.blip_rId)._blob = b"\x01\x00\x00\x00 a metafile"
    _, found, out = _read(tmp_path, _deck(tmp_path, fill))
    assert found["images"] == ["s01-1.png"] and _opened(out / "s01-1.png")[1] == (8, 8)
    first, second = found["warnings"]
    assert "slide 1 holds a picture" in first
    assert second.startswith("slide 2 holds something that was not read") and "EMF" in second


def test_a_damaged_drawing_is_not_said_to_be_read(tmp_path):
    from pptx.oxml import parse_xml
    main = "http://schemas.openxmlformats.org/drawingml/2006/main"
    diagram = "http://schemas.openxmlformats.org/drawingml/2006/diagram"

    def fill(deck):
        deck.slides.add_slide(deck.slide_layouts[6]).shapes._spTree.append(parse_xml(
            '<p:graphicFrame xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="%s" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><p:nvGraphicFramePr>'
            '<p:cNvPr id="9" name="Steps"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="0" '
            'y="0"/><a:ext cx="9" cy="9"/></p:xfrm><a:graphic><a:graphicData uri="%s"><dgm:relIds xmlns:dgm="%s" '
            'r:dm="rId99"/></a:graphicData></a:graphic></p:graphicFrame>' % (main, diagram, diagram)))
    _, found, _ = _read(tmp_path, _deck(tmp_path, fill))
    assert not any("its text was read" in warning for warning in found["warnings"])
    assert any(warning.startswith("slide 1 holds something that was not read") for warning in found["warnings"])
