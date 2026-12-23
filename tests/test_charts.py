"""Charts: geometry parity with the original engine, role colours, formats and text-only chart workbooks."""
import io
import json
import re
import zipfile
from pathlib import Path

import pytest
from lxml import etree
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.oxml.ns import qn
from pptx.util import Inches

GEOMETRY = Path(__file__).resolve().parent / "parity" / "original_geometry.json"
TOLERANCE = 0.01
FORMULA_LIKE = '=HYPERLINK("x")'
SHARED_ITEM = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}si"
A_NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
C_NS = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}
# chart type, gap width and overlap of each chart in the charts scene, in slide order; the original engine draws
# the same scene with these same values
SCENE_CHART_SETTINGS = [(XL_CHART_TYPE.COLUMN_CLUSTERED, 60, 0), (XL_CHART_TYPE.BAR_CLUSTERED, 40, 0),
                        (XL_CHART_TYPE.COLUMN_STACKED, 55, 100)]
COLUMN_PLOT = (0.04, 0.10, 0.92, 0.80)  # the engine's inner plot box as fractions of the frame: x, y, w, h
BAR_PLOT = (0.25, 0.03, 0.70, 0.94)
HEADROOM = 1.15  # the value axis runs this far past the largest value
CONTROL_TEXTS = ["Page\x0cbreak", "Tab\x0bstop", "Bell\x07ring"]  # form feed, vertical tab and BEL
CLEANED_TEXTS = ["Page break", "Tab stop", "Bellring"]


@pytest.fixture
def make_deck(tmp_path):
    def make():
        from ucd.draw.deck import Deck
        from ucd.draw.report import Report
        from ucd.draw.theme import load_theme
        return Deck(load_theme("jc"), "Harbour Line", tmp_path / "cache", Report())
    return make


def _scene_call(name):
    from parity import scenes
    return next(c for c in scenes.SCENES["charts"] if c[0] == name)


def _point_fill_rgbs(chart):
    """The srgb value of each point's fill, per series, read from the chart XML."""
    return [[(p.xpath("c:idx/@val")[0], p.xpath("c:spPr/a:solidFill/a:srgbClr/@val"))
             for p in series._element.xpath("c:dPt")] for plot in chart.plots for series in plot.series]


def _save(prs):
    out = io.BytesIO()
    prs.save(out)
    return zipfile.ZipFile(io.BytesIO(out.getvalue()))


def _chart_settings(prs):
    """(chart type, gap width, overlap) of every chart, slide by slide in drawing order."""
    return [(shape.chart.chart_type, shape.chart.plots[0].gap_width, shape.chart.plots[0].overlap)
            for slide in prs.slides for shape in slide.shapes if getattr(shape, "has_chart", False)]


def _label_rgbs(series):
    """The srgb value of each data label's text, in point order."""
    return [label.xpath("c:tx//a:rPr/a:solidFill/a:srgbClr/@val")
            for label in series._element.xpath("c:dLbls/c:dLbl")]


def _plot_layout(chart):
    """Local name of the plot area's first child, and the (name, value) settings of its manual layout."""
    first = chart._chartSpace.chart.plotArea[0]
    manual = first.find(qn("c:manualLayout"))
    settings = [] if manual is None else [(etree.QName(e).localname, e.get("val")) for e in manual]
    return etree.QName(first).localname, settings


def _assert_plot_box(chart, box, values):
    """The plot box is fixed by hand, first in the plot area, and the value axis runs from 0 with headroom."""
    name, settings = _plot_layout(chart)
    assert name == "layout"
    assert settings[:3] == [("layoutTarget", "inner"), ("xMode", "edge"), ("yMode", "edge")]
    assert [(key, float(val)) for key, val in settings[3:]] == list(zip("xywh", box))
    assert (chart.value_axis.maximum_scale, chart.value_axis.minimum_scale) == (max(values) * HEADROOM, 0)


def test_chart_geometry_matches_original(make_deck):
    import parity_snapshot
    from parity import adapter_ucd, scenes
    from ucd.draw import charts
    from ucd.draw.primitives import text_role
    from ucd.draw.theme import TEXT_CONTRAST_FLOOR, contrast
    expected = json.loads(GEOMETRY.read_text(encoding="utf-8"))["charts"]
    built = adapter_ucd.build(scenes.SCENES["charts"])
    actual = parity_snapshot.shape_rows(built, adapter_ucd.palette())
    # the rows leave out chart type, gap width and overlap, so they are compared here, chart by chart
    assert _chart_settings(built) == SCENE_CHART_SETTINGS
    assert len(actual) == len(expected) == 1
    assert len(actual[0]) == len(expected[0])
    # a chart row carries its series as a ninth field and no other row does
    chart_rows = [r for r in expected[0] if r[0] == "CHART"]
    assert len(chart_rows) == 3
    assert all(len(r) == (9 if r[0] == "CHART" else 8) for r in expected[0])
    waterfall = next(r for r in chart_rows if len(r[8]) == 2)
    assert [s[0] for s in waterfall[8]] == ["base", "value"]
    assert waterfall[8][0][1] == [None] * 5  # the invisible base series paints nothing
    assert "highlight" in {f for r in chart_rows for s in r[8] for f in s[1]}
    assert not any(str(v).startswith("#") for row in expected[0] for v in row[6:8])
    for want, got in zip(expected[0], actual[0]):
        assert (got[0], got[5], got[6], got[7]) == (want[0], want[5], want[6], want[7]), (want, got)
        assert got[8:] == want[8:], (want, got)
        for a, b in zip(want[1:5], got[1:5]):
            assert abs(a - b) <= TOLERANCE + 1e-9, (want, got)
    # the base series is invisible because its own fill is "no fill", not because nothing was read
    deck = make_deck()
    _, args, kwargs = _scene_call("waterfall")
    base = charts.waterfall(deck, deck.new_slide(), *args[1:], **kwargs).plots[0].series[0]
    palette = adapter_ucd.palette()
    assert base._element.xpath("c:spPr/a:noFill")
    assert parity_snapshot._point_fills(base, palette) == [None] * 5
    sppr = base._element.xpath("c:spPr")[0]
    sppr.remove(sppr.xpath("a:noFill")[0])  # bring the base back with no fill of its own
    assert parity_snapshot._point_fills(base, palette) == ["inherit"] * 5
    etree.SubElement(sppr, "{%s}solidFill" % A_NS["a"]).append(
        etree.Element("{%s}srgbClr" % A_NS["a"], val=str(deck.theme.rgb("highlight"))))
    sppr.insert(0, sppr[-1])
    assert parity_snapshot._point_fills(base, palette) == ["highlight"] * 5
    # every waterfall data label is drawn in the text role the rule picks for its bar, and reads on it
    deck = make_deck()
    _, args, kwargs = _scene_call("waterfall")
    chart = charts.waterfall(deck, deck.new_slide(), *args[1:], **kwargs)
    colours, labels = args[8], args[9]
    value = chart.plots[0].series[1]
    runs = value._element.xpath("c:dLbls/c:dLbl")
    assert len(runs) == len(colours) == len(labels)
    for k, (role, label) in enumerate(zip(colours, labels)):
        rgb = runs[k].xpath("c:tx//a:rPr/a:solidFill/a:srgbClr/@val")
        assert rgb == [str(deck.theme.rgb(text_role(deck, role)))], (k, role)
        assert contrast(deck.theme.hex(text_role(deck, role)), deck.theme.hex(role)) >= TEXT_CONTRAST_FLOOR, role
        assert "".join(runs[k].xpath("c:tx//a:t/text()")) == label
    # on muted and accent bars the theme's own pick, structure, is too faint, so their labels use text
    deck = make_deck()
    assert {deck.theme.text_on(role) for role in ("muted", "accent")} == {"structure"}
    chart = charts.waterfall(deck, deck.new_slide(), 6.92, 1.55, 5.8, 2.6, ["2025 fuel", "Shore power", "2026 fuel"],
                             [0, 9.6, 0], [12.4, 2.8, 9.6], ["muted", "accent", "structure"], ["12.4", "(2.8)", "9.6"],
                             14)
    rgbs = _label_rgbs(chart.plots[0].series[1])
    assert rgbs[:2] == [[str(deck.theme.rgb("text"))]] * 2
    assert [str(deck.theme.rgb("structure"))] not in rgbs[:2]
    assert rgbs[2] == [str(deck.theme.rgb(text_role(deck, "structure")))]


def test_column_chart_highlights_one_bar(make_deck):
    from ucd.draw import charts
    deck = make_deck()
    x, y, w, h, categories, values = 0.61, 1.55, 5.8, 3.0, ["2023", "2024", "2025"], [4.0, 5.5, 3.2]
    result = charts.column_chart(deck, deck.new_slide(), x, y, w, h, categories, values, highlight=1)
    fills = _point_fill_rgbs(result["chart"])
    assert len(fills) == 1 and len(fills[0]) == 3
    by_role = {role: str(deck.theme.rgb(role)) for role in ("highlight", "structure")}
    assert [(i, rgb) for i, rgb in fills[0]] == [("0", [by_role["structure"]]), ("1", [by_role["highlight"]]),
                                                 ("2", [by_role["structure"]])]
    assert sum(rgb == [by_role["highlight"]] for _, rgb in fills[0]) == 1
    # the geometry returned for overlays: columns share the plot box's width in equal slots, rising from its floor
    vmax = max(values) * HEADROOM
    left, top, width, height = x + w * COLUMN_PLOT[0], y + h * COLUMN_PLOT[1], w * COLUMN_PLOT[2], h * COLUMN_PLOT[3]
    assert result["centers"] == pytest.approx([left + width / 3 * k + width / 6 for k in range(3)])
    assert [result["top"](k) for k in range(3)] == pytest.approx([top + height - height * v / vmax for v in values])
    _assert_plot_box(result["chart"], COLUMN_PLOT, values)
    # bars share the plot box's height from the top down in the caller's order, growing from its left edge
    bars = charts.column_chart(deck, deck.new_slide(), x, y, w, h, categories, values, highlight=1, kind="bar")
    left, top, width, height = x + w * BAR_PLOT[0], y + h * BAR_PLOT[1], w * BAR_PLOT[2], h * BAR_PLOT[3]
    assert bars["centers"] == pytest.approx([top + height / 3 * k + height / 6 for k in range(3)])
    assert [bars["end"](k) for k in range(3)] == pytest.approx([left + width * v / vmax for v in values])
    _assert_plot_box(bars["chart"], BAR_PLOT, values)
    # each label stands past its bar in the text role; one that inside names stands inside the bar's end, in the role
    # that reads on that bar's fill, whichever way the bars run
    past, held = ("outEnd", "text"), [("inEnd", "inverse"), ("inEnd", "structure")]
    for kind, order in (("column", 1), ("bar", -1)):
        for inside, expected in (((), [past] * 3), ((0, 1), [*held, past])):
            series = charts.column_chart(deck, deck.new_slide(), x, y, w, h, categories, values, highlight=1,
                                         kind=kind, inside=inside)["chart"].plots[0].series[0]
            found = list(zip(series._element.xpath("c:dLbls/c:dLbl/c:dLblPos/@val"), _label_rgbs(series)))[::order]
            assert found == [(place, [str(deck.theme.rgb(role))]) for place, role in expected], (kind, inside)


def test_slope_chart_uses_given_format(make_deck):
    from ucd.draw import charts
    deck = make_deck()
    slide = deck.new_slide()
    charts.slope_chart(deck, slide, 3.0, 8.0, 2.0, 5.0, 6, [(3.1, 4.2, "highlight", 3.0, "Harbour crossing")],
                       ("2024", "2026"), fmt=lambda v: "%g years" % v)
    texts = [s.text_frame.text for s in slide.shapes if s.has_text_frame and s.text_frame.text]
    assert texts == ["2024", "2026", "3.1 years", "4.2 years  Harbour crossing"]
    assert not any("%" in t for t in texts)


def test_chart_category_starting_with_equals_stays_text(make_deck):
    from ucd.draw import charts
    deck = make_deck()
    charts.column_chart(deck, deck.new_slide(), 0.61, 1.55, 5.8, 3.0, [FORMULA_LIKE, "Island run"], [4.0, 3.0])
    with _save(deck.prs) as pptx_zip:
        blobs = [pptx_zip.read(n) for n in pptx_zip.namelist() if n.startswith("ppt/embeddings/")]
    assert len(blobs) == 1
    with zipfile.ZipFile(io.BytesIO(blobs[0])) as book:
        shared = book.read("xl/sharedStrings.xml").decode("utf-8")
        sheet = book.read("xl/worksheets/sheet1.xml").decode("utf-8")
    items = ["".join(si.itertext()) for si in etree.fromstring(shared.encode("utf-8")).findall(SHARED_ITEM)]
    assert FORMULA_LIKE in items  # the whole category, leading "=" included, is one string item
    assert "<f>" not in sheet  # no cell holds a formula
    assert "hyperlink" not in sheet.lower()
    # control characters, common in text pasted from a PDF, are cleaned as run text is, in categories and labels
    deck = make_deck()
    chart = charts.column_chart(deck, deck.new_slide(), 0.61, 1.55, 5.8, 3.0, CONTROL_TEXTS, [4.0, 3.0, 2.0],
                                labels=CONTROL_TEXTS)["chart"]
    assert list(chart.plots[0].categories) == CLEANED_TEXTS
    with _save(deck.prs) as pptx_zip:
        parts = [pptx_zip.read(n).decode("utf-8") for n in pptx_zip.namelist() if n.startswith("ppt/charts/chart")]
        blobs = [pptx_zip.read(n) for n in pptx_zip.namelist() if n.startswith("ppt/embeddings/")]
    assert len(parts) == len(blobs) == 1
    with zipfile.ZipFile(io.BytesIO(blobs[0])) as book:
        texts = [book.read(n).decode("utf-8") for n in book.namelist() if n.endswith(".xml")]
    shared = next(t for t in texts if "<sst" in t)
    assert [t for t in CLEANED_TEXTS if t in shared] == CLEANED_TEXTS
    labels = etree.fromstring(parts[0].encode("utf-8")).xpath("//c:dLbl", namespaces=C_NS)
    assert ["".join(dl.xpath("c:tx//a:t/text()", namespaces={**A_NS, **C_NS})) for dl in labels] == CLEANED_TEXTS
    for text in parts + texts:
        assert not any(c in text for c in "\x0c\x0b\x07")
        assert "_x000" not in text
    # the waterfall cleans its categories and labels the same way
    deck = make_deck()
    chart = charts.waterfall(deck, deck.new_slide(), 6.92, 1.55, 5.8, 2.6, CONTROL_TEXTS, [0, 9.6, 0],
                             [12.4, 2.8, 9.6], ["structure", "accent", "structure"], CONTROL_TEXTS, 14)
    assert list(chart.plots[0].categories) == CLEANED_TEXTS
    with _save(deck.prs) as pptx_zip:
        part = next(pptx_zip.read(n).decode("utf-8") for n in pptx_zip.namelist() if n.startswith("ppt/charts/chart"))
    assert not any(c in part for c in "\x0c\x0b\x07") and "_x000" not in part
    # a label left empty, or empty once cleaned, is deleted: it neither stops the build nor shows its point's value,
    # which a renderer writes in place of an empty text
    deck = make_deck()
    chart = charts.column_chart(deck, deck.new_slide(), 0.61, 1.55, 5.8, 3.0, ["A", "B", "C"], [4.0, 3.0, 2.0],
                                labels=["", "\x07", "2.0"])["chart"]
    texts = [("".join(dl.xpath("c:tx//a:t/text()")), dl.xpath("c:delete/@val"), len(dl.xpath("c:showVal")))
             for dl in chart._chartSpace.xpath("//c:dLbl")]
    assert texts == [("", ["1"], 0), ("", ["1"], 0), ("2.0", [], 1)]
    chart = charts.waterfall(deck, deck.new_slide(), 6.92, 1.55, 5.8, 2.6, ["A", "B", "C"], [0, 9.6, 0],
                             [12.4, 2.8, 9.6], ["structure", "accent", "structure"], ["", "\x07", "9.6"], 14)
    labels = chart._chartSpace.xpath("//c:ser[2]//c:dLbl")
    assert ["".join(dl.xpath("c:tx//a:t/text()")) for dl in labels] == ["", "", "9.6"]
    assert [dl.xpath("c:delete/@val") for dl in labels] == [["1"], ["1"], []]
    assert labels[2].xpath("c:tx//a:rPr/@b") == ["1"]  # the label that has text is still bold


def test_chart_workbook_patch_is_restored():
    import pptx.chart.xlsx as chart_xlsx
    from ucd.draw import chartxlsx

    def make_blob():
        data = CategoryChartData()
        data.categories = [FORMULA_LIKE]
        data.add_series("s", [1.0])
        return chart_xlsx.CategoryWorkbookWriter(data).xlsx_blob

    def has_formula(blob):
        with zipfile.ZipFile(io.BytesIO(blob)) as book:
            return "<f>" in book.read("xl/worksheets/sheet1.xml").decode("utf-8")

    original = chart_xlsx.Workbook
    assert has_formula(make_blob())  # the library's own behaviour, before and after the block
    with chartxlsx.text_only_chart_workbooks():
        assert chart_xlsx.Workbook is not original
        assert not has_formula(make_blob())
    assert chart_xlsx.Workbook is original
    assert has_formula(make_blob())
    with pytest.raises(RuntimeError):
        with chartxlsx.text_only_chart_workbooks():
            raise RuntimeError("boom")
    assert chart_xlsx.Workbook is original  # restored even when the block fails
    with chartxlsx.text_only_chart_workbooks():
        with chartxlsx.text_only_chart_workbooks():
            assert not has_formula(make_blob())
        assert not has_formula(make_blob())  # the inner exit leaves the outer block in force
    assert chart_xlsx.Workbook is original
