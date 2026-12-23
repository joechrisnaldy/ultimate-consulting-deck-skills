"""Native charts in theme roles: column and bar, waterfall, slope, and the CAGR bubble."""
from collections.abc import Callable, Mapping
from types import MappingProxyType

from lxml import etree
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_TICK_MARK
from pptx.enum.dml import MSO_LINE_DASH_STYLE as DASH
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from ucd.draw.chartxlsx import text_only_chart_workbooks
from ucd.draw.primitives import _run_text, arrow, line, rect, shape_text, tb, text_role

DEFAULT_VMAX_HEADROOM = 1.15
COLUMN_PLOT = (0.04, 0.10, 0.92, 0.80)  # inner plot box as fractions of the frame: x, y, w, h
BAR_PLOT = (0.25, 0.03, 0.70, 0.94)


def plot_layout(chart, x, y, w, h):
    """Set the plotting rectangle by hand (x, y, w, h as fractions of the frame) so overlays line up with the bars."""
    area = chart._chartSpace.chart.plotArea
    old = area.find(qn("c:layout"))
    if old is not None:
        area.remove(old)
    layout = etree.Element(qn("c:layout"))
    manual = etree.SubElement(layout, qn("c:manualLayout"))
    for tag, val in (("c:layoutTarget", "inner"), ("c:xMode", "edge"), ("c:yMode", "edge"),
                     ("c:x", str(x)), ("c:y", str(y)), ("c:w", str(w)), ("c:h", str(h))):
        etree.SubElement(manual, qn(tag)).set("val", val)
    area.insert(0, layout)


def style_chart(deck, chart, vmax, cat_size=10, vmin=0):
    """Strip a chart to its bars: no legend, title, value axis or gridlines; a hairline axis in the text role."""
    chart.has_legend = False
    chart.has_title = False
    chart.font.name = deck.theme.font
    chart.font.size = Pt(9)
    value_axis = chart.value_axis
    value_axis.visible = False
    value_axis.has_major_gridlines = False
    value_axis.maximum_scale = vmax
    value_axis.minimum_scale = vmin
    cats = chart.category_axis
    cats.has_major_gridlines = False
    cats.major_tick_mark = XL_TICK_MARK.NONE
    cats.tick_labels.font.size = Pt(cat_size)
    cats.tick_labels.font.name = deck.theme.font
    cats.format.line.color.rgb = deck.theme.rgb("text")
    cats.format.line.width = Pt(0.75)


def color_points(deck, series, colors, labels, size=11, bold_idx=None, pos=XL_LABEL_POSITION.OUTSIDE_END,
                 label_color="text"):
    """Paint each point from its role and attach a custom label; bold_idx picks the one bold label.
    label_color is a single role for all labels or a list with one role per point, and pos a single position or a list.
    A point whose label is empty gets none: a renderer writes the point's value in place of an empty text."""
    per_point = [label_color] * len(labels) if isinstance(label_color, str) else list(label_color)
    places = list(pos) if isinstance(pos, (list, tuple)) else [pos] * len(labels)
    for k, (role, text) in enumerate(zip(colors, labels)):
        point = series.points[k]
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = deck.theme.rgb(role)
        label = point.data_label
        if not _clean(text):
            _delete_label(label)
            continue
        label.has_text_frame = True
        label.text_frame.text = _clean(text)
        label.position = places[k]
        run = label.text_frame.paragraphs[0].runs[0]
        run.font.size = Pt(size)
        run.font.name = deck.theme.font
        run.font.color.rgb = deck.theme.rgb(per_point[k])
        run.font.bold = k == bold_idx


def _delete_label(label) -> None:
    """Mark the point's label as deleted, which leaves it only its index."""
    element = label._get_or_add_dLbl()
    for child in element.xpath("./*[not(self::c:idx)]"):
        element.remove(child)
    etree.SubElement(element, qn("c:delete")).set("val", "1")


def _clean(value):
    """A string with control characters cleaned as run text is cleaned; anything else unchanged."""
    return _run_text(value) if isinstance(value, str) else value


def _chart_data(categories, series):
    """Chart data from categories and (name, values) pairs, every category and name cleaned first."""
    data = CategoryChartData()
    data.categories = [_clean(c) for c in categories]
    for name, values in series:
        data.add_series(_clean(name), values)
    return data


def _add_chart(slide, kind, x, y, w, h, data):
    with text_only_chart_workbooks():
        return slide.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), data).chart


def column_chart(deck, s, x, y, w, h, categories, values, labels=None, highlight=None, vmax=None,
                 kind="column", gap=60, label_size=11, cat_size=10, plot=None, inside=()):
    """Column chart, or a horizontal bar chart when kind is 'bar', listing categories from the top down.
    Every bar takes the structure role except the highlight index, which takes highlight and a bold label. A label
    stands past its bar's end in the text role, or inside the end of each bar whose index inside holds, in the role
    that reads on that bar's fill.
    Returns a dict: 'chart'; 'centers', each bar's middle on the category axis in slide inches; and either
    'top' (columns) or 'end' (bars), a function from bar index to that bar's far edge in slide inches."""
    cats, vals = list(categories), list(values)
    texts = list(labels) if labels else ["%g" % v for v in vals]
    vmax = vmax or max(vals) * DEFAULT_VMAX_HEADROOM
    n = len(cats)
    marked, held = highlight, set(inside)
    if kind == "bar":  # bar charts plot upward from the axis, so hand them the data backwards
        cats, vals, texts = cats[::-1], vals[::-1], texts[::-1]
        marked, held = None if highlight is None else n - 1 - highlight, {n - 1 - k for k in inside}
    data = _chart_data(cats, [("s", vals)])
    chart_type = XL_CHART_TYPE.BAR_CLUSTERED if kind == "bar" else XL_CHART_TYPE.COLUMN_CLUSTERED
    chart = _add_chart(s, chart_type, x, y, w, h, data)
    style_chart(deck, chart, vmax, cat_size=cat_size)
    chart.plots[0].gap_width = gap
    px, py, pw, ph = plot or (BAR_PLOT if kind == "bar" else COLUMN_PLOT)
    plot_layout(chart, px, py, pw, ph)
    roles = ["highlight" if k == marked else "structure" for k in range(n)]
    places = [XL_LABEL_POSITION.INSIDE_END if k in held else XL_LABEL_POSITION.OUTSIDE_END for k in range(n)]
    label_roles = [text_role(deck, role) if k in held else "text" for k, role in enumerate(roles)]
    color_points(deck, chart.plots[0].series[0], roles, texts, size=label_size, bold_idx=marked, pos=places,
                 label_color=label_roles)
    if kind == "bar":
        centers = [y + h * (py + ph * (k + 0.5) / n) for k in range(n)]
        return {"chart": chart, "centers": centers, "end": lambda k: x + w * (px + pw * values[k] / vmax)}
    centers = [x + w * (px + pw * (k + 0.5) / n) for k in range(n)]
    return {"chart": chart, "centers": centers, "top": lambda k: y + h * (py + ph * (1 - values[k] / vmax))}


def cagr(deck, s, x1, y1, x2, y2, text, bw=0.84, bh=0.36):
    """Annotate a trend: a dashed arrow from the first point to the last, with the rate in an oval at its centre."""
    arrow(deck, s, x1, y1, x2, y2, color="text", w=0.75, dash=DASH.DASH)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    bubble = rect(deck, s, mx - bw / 2, my - bh / 2, bw, bh, fill="inverse", line="text", lw=0.75,
                  shape=MSO_SHAPE.OVAL)
    shape_text(deck, bubble, text, size=11, bold=True, color="text", ml=0, mt=0)


def waterfall(deck, s, x, y, w, h, categories, bases, values, colors, labels, vmax, gap=55):
    """Floating-bar steps built on stacked columns: an unfilled base series lifts each visible bar.
    Labels are bold, in whichever text role stays readable on that bar's colour."""
    data = _chart_data(categories, [("base", bases), ("value", values)])
    chart = _add_chart(s, XL_CHART_TYPE.COLUMN_STACKED, x, y, w, h, data)
    style_chart(deck, chart, vmax)
    plot = chart.plots[0]
    plot.gap_width = gap
    plot.overlap = 100
    base, shown = plot.series[0], plot.series[1]
    base.format.fill.background()
    base.format.line.fill.background()
    label_roles = [text_role(deck, role) for role in colors]
    color_points(deck, shown, colors, labels, size=13, pos=XL_LABEL_POSITION.CENTER, label_color=label_roles)
    for k, label in enumerate(labels):
        if _clean(label):  # an empty label is deleted
            shown.points[k].data_label.text_frame.paragraphs[0].runs[0].font.bold = True
    return chart


def slope_chart(deck, s, x_left, x_right, y_top, y_bottom, vmax, series, years, fmt: Callable[[float], str],
                label_w=2.75, year_gap: float = 0.05, start_w: float = 0.7, looks: Mapping = MappingProxyType({})):
    """Compare two periods with one line per item, drawn between two vertical rules.
    Each series entry is (start, end, role, line width, label); fmt renders a value as its end-point text. The period
    names stand year_gap under the feet of the rules. The start texts stand in boxes start_w wide. looks gives a text
    of either side a (size, box height) of its own, in place of one line at 11 pt."""
    def ys(v):
        return y_bottom - v / vmax * (y_bottom - y_top)

    for xx, year in ((x_left, years[0]), (x_right, years[1])):
        line(deck, s, xx, y_top - 0.1, xx, y_bottom, color="rule", w=0.75)
        tb(deck, s, xx - 0.5, y_bottom + year_gap, 1.0, 0.25, year, size=11, bold=True, align="c", check=False)
    for v0, v1, role, width, label in series:
        line(deck, s, x_left, ys(v0), x_right, ys(v1), color=role, w=width)
        for xx, v in ((x_left, v0), (x_right, v1)):
            rect(deck, s, xx - 0.08, ys(v) - 0.08, 0.16, 0.16, fill=role, shape=MSO_SHAPE.OVAL)
        start, end = fmt(v0), "%s  %s" % (fmt(v1), label)
        size, h = looks.get(start, (11, 0.26))
        tb(deck, s, x_left - (0.15 + start_w), ys(v0) - h / 2, start_w, h, start, size=size, bold=True, color=role,
           align="r", anchor="m", check=False)
        size, h = looks.get(end, (11, 0.26))
        tb(deck, s, x_right + 0.17, ys(v1) - h / 2, label_w, h, [[(end, {"bold": True})]],
           size=size, color=role, anchor="m", check=False)
