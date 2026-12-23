"""Column bar: one column per category with its value above it, an optional CAGR arrow and an optional benchmark line.
A column that ends just under the benchmark line carries its value label inside its top.

categories names each column and points gives its value, one point per category. unit is the quiet half of the
caption over the chart (A-06) and name, when given, its strong half. highlight names the category whose column
takes the highlight role, with its value label in bold, and the ledger records that label. cagr draws a level dashed
arrow from one column to a later one, above every label it passes and the benchmark, with its point's value and CAGR
in a bubble on it; the value axis grows to make room for it. benchmark draws a dashed line across the plot at its
point's value, captioned with its label and value beside the line's right end, in a strip the plot leaves clear for
it. A placeholder point has no value, so it draws no column and takes no highlight: its name in brackets stands on the
axis there, small and on as many lines as it needs. A placeholder benchmark, whose level is unknown, draws no line,
only its caption, halfway up the plot.

The value labels are the chart's own, as column_chart draws them, over the columns in the text role. The benchmark
line lies on top of the chart, so where it would run through the room a label takes over its column, LABEL_GAP and then
LABEL_H, that label stands inside the column's top instead, in the text role that reads on the column's fill. A line
level with a column's top, or lower, leaves the label over the column. The label of a column too short to hold it, or
narrower than it, stays over the column as well, and reports a fit warning when the line crosses it there. Each label is
measured, and a label wider than its column reports a fit warning, as does a placeholder's name that would rise out of
the chart or holds a word wider than its column's share of the plot. So is each category name, which has one line under
the axis: a name wider than its category's share of the plot reports a fit warning, as the renderer would otherwise
turn the names on their side and cut them. The CAGR bubble is measured against its arrow: one that leaves less than
ARROW_STUB of it showing at each end, as over neighbouring columns of a narrow chart, reports a fit warning, since it
would hide which columns the rate spans and reach over the columns beside them or past the chart. The warning names the
span, since a longer one or a wider box is what gives the bubble room. Columns rise from zero, so a negative value, a
column's or the benchmark's, is a BodyError, and so is a box shorter than MIN_H, which leaves no room under the axis
for the category names or over the tallest column for its value label, or too short to hold the CAGR arrow over its
columns. One scale draws every column and the benchmark, so points in different units, such as $M and $K, are a
BodyError too.
"""
from collections.abc import Iterable, Mapping

from pptx.enum.dml import MSO_LINE_DASH_STYLE as DASH

from ucd.components.base import BodyError, Ledger, RenderCtx, component, ghost_frame, is_placeholder
from ucd.components.base import GHOST_FILL, GHOST_TEXT, PLACEHOLDER_PT
from ucd.draw import measure
from ucd.draw.charts import COLUMN_PLOT, cagr, column_chart
from ucd.draw.furniture import chart_sub
from ucd.draw.geometry import Box
from ucd.draw.primitives import line, tb
from ucd.spec.numbers import unit_scale, unit_words

CAPTION_H = 0.35  # the caption over the chart and the space under it
HEADROOM = 1.15  # the value axis runs this far past the largest value
LABEL_PT = 11  # the size column_chart writes its value labels at
LABEL_GAP, LABEL_H = 0.04, 0.26  # the room a value label takes over its column: a gap, then the label
GAP = 60  # the gap between columns, as a share of a column's width
NO_ROOM = 0.01  # the room a label has where there is none, above zero as warn_fit needs
NAME_GAP = 0.1  # kept clear between a placeholder's name and the next column's share of the plot
CAT_PT = 10  # the size column_chart writes its category names at, under the axis
# the shortest box whose chart has room for one line of category names under the axis, and for a value label over
# the tallest column, which the value axis' HEADROOM leaves clear
MIN_H = CAPTION_H + max(CAT_PT * measure.LINE / 72 / (1 - COLUMN_PLOT[1] - COLUMN_PLOT[3]),
                        (LABEL_GAP + LABEL_H) / (COLUMN_PLOT[1] + COLUMN_PLOT[3] * (1 - 1 / HEADROOM)))
ARROW_GAP = 0.08  # between the CAGR bubble and the highest label or caption under it
BUBBLE_PT = 11  # the size cagr writes its bubble's text at
BUBBLE_H = 0.36
BUBBLE_PAD = 0.06  # each side of the bubble's text
ARROW_STUB = 0.15  # the least of the arrow that shows on each side of its bubble
OVAL_TEXT = 0.707  # an oval holds its text in a box this share of its width, the box inscribed in the oval
BENCH_PT = 9
BENCH_W, BENCH_SHARE = 1.3, 0.15  # the benchmark caption's strip: at most this wide, and this share of the chart
BENCH_GAP = 0.06  # between the end of the benchmark line and its caption
TEXT = "text"
QUIET = "muted"
BUBBLE_FILL = "inverse"


def point_value(ctx: RenderCtx, point) -> tuple[float, str]:
    """A point's value and its shown text. A placeholder, or a data_ref that names no data point, draws as zero."""
    if isinstance(point, Mapping) and not is_placeholder(point):
        found = ctx.spec.points.get(point.get("data_ref", ""))
        if found is not None:
            return float(found["value"]), ctx.point_text(point)
    return 0.0, ctx.point_text(point)


def one_unit(ctx: RenderCtx, kind: str, points: Iterable, words: bool = True) -> None:
    """Refuse points in units that differ, by their currency, by K, M or B or, when words says so, by what they count:
    a chart draws them all on one scale, where 900 of $K would stand far above 48 of $M."""
    found = {}
    for point in points:
        entry = None if is_placeholder(point) else ctx.spec.points.get(point.get("data_ref", ""))
        if entry is not None:
            unit = entry.get("unit", "")
            found.setdefault((unit_scale(unit), unit_words(unit) if words else ""), unit)
    if len(found) > 1:
        raise BodyError("%s draws its points on one scale, but their units differ: %s; give them one unit"
                        % (kind, " and ".join(map(repr, found.values()))))


def chart_area(ctx: RenderCtx, body: Mapping, box: Box) -> Box:
    """Draw the caption, name then unit, along the top of box; returns the box left for the chart below it."""
    chart_sub(ctx.deck, ctx.slide, box.x, box.y, box.w, ctx.text(body.get("name", "")), ctx.text(body["unit"]))
    return Box(box.x, box.y + CAPTION_H, box.w, box.h - CAPTION_H)


def caption_line(ctx: RenderCtx, body: Mapping) -> str:
    """The chart's caption as one line of a ghost: name then unit, leaving out either when missing."""
    return " ".join(part for part in (ctx.text(body.get("name", "")), ctx.text(body.get("unit", ""))) if part)


def label_fit(ctx: RenderCtx, kind: str, texts: list, slot: float, size: float, bold: list) -> None:
    """Report a fit warning, labelled kind, for each text, at size and in bold where bold says, wider than slot, the
    room its column gives it on one line."""
    for text, strong in zip(texts, bold):
        ctx.warn_fit(kind + ":", text, measure.width_pt(text, size, bold=strong) / 72, slot)


def write_name(ctx: RenderCtx, share: Box, name: str) -> None:
    """Write a placeholder's name over the chart, across its column's share of the plot less NAME_GAP."""
    tb(ctx.deck, ctx.slide, share.x + NAME_GAP / 2, share.y, share.w - NAME_GAP, share.h, name, size=PLACEHOLDER_PT,
       bold=True, color=GHOST_TEXT, align="c", anchor="m", check=False)


def _index(categories: list, name: str, what: str) -> int:
    if name not in categories:
        raise BodyError("%s %r is not one of the categories %s" % (what, name, ", ".join(categories)))
    return categories.index(name)


def _check(ctx: RenderCtx, body: Mapping, values: list) -> None:
    categories = list(body["categories"])
    if len(body["points"]) != len(categories):
        raise BodyError("column_bar needs one point per category (%d), not %d" % (len(categories), len(body["points"])))
    if len(set(categories)) != len(categories):
        raise BodyError("column_bar categories must differ, since highlight and cagr name them")
    one_unit(ctx, "column_bar", [*body["points"], *([body["benchmark"]["point"]] if "benchmark" in body else [])])
    negative = [name for name, value in zip(categories, values) if value < 0]
    if negative:
        raise BodyError("column_bar columns rise from zero, so %s cannot show a negative value" % ", ".join(negative))
    if "benchmark" in body and point_value(ctx, body["benchmark"]["point"])[0] < 0:
        raise BodyError("column_bar columns rise from zero, so the benchmark cannot show a negative value")
    _index(categories, body["highlight"], "highlight")
    if "cagr" in body and (_index(categories, body["cagr"]["from"], "cagr from")
                           >= _index(categories, body["cagr"]["to"], "cagr to")):
        raise BodyError("a CAGR runs from one category to a later one, not from %r to %r"
                        % (body["cagr"]["from"], body["cagr"]["to"]))


def _bench_caption(ctx: RenderCtx, benchmark: Mapping) -> str:
    return " ".join(part for part in (ctx.text(benchmark["label"]), point_value(ctx, benchmark["point"])[1]) if part)


def _plot(ctx: RenderCtx, body: Mapping, area: Box) -> tuple[float, float, float, float]:
    """The plot rectangle as shares of the chart area: COLUMN_PLOT, less a strip on the right for the benchmark's
    caption when there is one. The strip takes the caption's width on one line, capped at BENCH_W and BENCH_SHARE of
    the chart, so a longer caption wraps, but never less than its widest word."""
    px, py, pw, ph = COLUMN_PLOT
    if "benchmark" not in body:
        return px, py, pw, ph
    caption = _bench_caption(ctx, body["benchmark"])
    widest = max((measure.width_pt(word, BENCH_PT, False) / 72 for word in caption.split()), default=0.0)
    strip = max(widest, min(BENCH_W, area.w * BENCH_SHARE, measure.width_pt(caption, BENCH_PT, False) / 72))
    return px, py, pw - (strip + BENCH_GAP) / area.w, ph


def _span(body: Mapping) -> tuple[int, int]:
    categories = list(body["categories"])
    return categories.index(body["cagr"]["from"]), categories.index(body["cagr"]["to"])


def _under_arrow(ctx: RenderCtx, body: Mapping, values: list, tall: list) -> list[tuple[float, float]]:
    """(value, rise) for everything the CAGR arrow must clear: the label over each column it spans, as tall as tall
    says, and the benchmark line, which runs across the whole plot. The room over a column counts even when its label
    stands inside the column, as whether it does depends on the value axis this room sets."""
    start, end = _span(body)
    found = [(value, LABEL_GAP + height) for value, height in list(zip(values, tall))[start:end + 1]]
    if "benchmark" in body:
        found.append((point_value(ctx, body["benchmark"]["point"])[0], 0.0))
    return found


def _vmax(ctx: RenderCtx, body: Mapping, values: list, tall: list, area: Box) -> float:
    """The value axis' top: HEADROOM past the largest value, and with a CAGR, high enough that its bubble fits
    above everything under its arrow."""
    scale = values + ([point_value(ctx, body["benchmark"]["point"])[0]] if "benchmark" in body else [])
    vmax = (max(scale) * HEADROOM) or 1.0
    if "cagr" not in body:
        return vmax
    _, py, _, ph = COLUMN_PLOT
    for value, rise in _under_arrow(ctx, body, values, tall):
        share = (ARROW_GAP + BUBBLE_H + rise - area.h * py) / (area.h * ph)  # of the plot, kept clear above value
        if share >= 1:
            needed = CAPTION_H + (ARROW_GAP + BUBBLE_H + rise) / (py + ph)
            raise BodyError("a CAGR arrow needs a box taller than %.2f in, not %.2f in" % (needed, area.h + CAPTION_H))
        vmax = max(vmax, value / (1 - share))
    return vmax


def _inside(ctx: RenderCtx, body: Mapping, values: list, labels: list, marked: int | None, column: float,
            per_unit: float) -> frozenset[int]:
    """The columns whose value label stands inside their top, as the benchmark line would run through it over them, at
    per_unit inches to a unit of value. One shorter than a label, or, at column inches wide, narrower than its own,
    keeps its label over it, and reports a fit warning unless the line runs in the gap under that label."""
    if "benchmark" not in body or is_placeholder(body["benchmark"]["point"]):
        return frozenset()
    level, height = point_value(ctx, body["benchmark"]["point"])[0], LABEL_GAP + LABEL_H
    held = []
    for k, (value, text) in enumerate(zip(values, labels)):
        rise = (level - value) * per_unit  # how far over the column's top the line runs
        if not text or not 0 < rise <= height:
            continue
        rooms = ((height, value * per_unit), (measure.width_pt(text, LABEL_PT, bold=k == marked) / 72, column))
        short = [(needed, room) for needed, room in rooms if needed > room]
        if not short:
            held.append(k)
        elif rise > LABEL_GAP:
            ctx.warn_fit("column_bar:", "on the benchmark line: %s: enlarge the chart" % text, short[0][0],
                         max(short[0][1], NO_ROOM))
    return frozenset(held)


def _cagr(ctx: RenderCtx, body: Mapping, drawn: dict, under: list, area: Box, vmax: float) -> None:
    _, py, _, ph = COLUMN_PLOT
    start, end = _span(body)
    ceiling = min(area.y + area.h * (py + ph * (1 - value / vmax)) - rise  # the top of the highest thing under it
                  for value, rise in under)
    y = ceiling - ARROW_GAP - BUBBLE_H / 2
    text = point_value(ctx, body["cagr"]["point"])[1] + " CAGR"
    width = (measure.width_pt(text, BUBBLE_PT, bold=True) / 72 + 2 * BUBBLE_PAD) / OVAL_TEXT
    left, right = drawn["centers"][start], drawn["centers"][end]
    span = tuple(ctx.text(body["cagr"][key]) for key in ("from", "to"))
    ctx.warn_fit("column_bar:", text + " from %s to %s: arrow too short" % span, width + 2 * ARROW_STUB, right - left)
    cagr(ctx.deck, ctx.slide, left, y, right, y, text, bw=width, bh=BUBBLE_H)


def _benchmark(ctx: RenderCtx, benchmark: Mapping, area: Box, plot: tuple, vmax: float) -> None:
    px, py, pw, ph = plot
    known = not is_placeholder(benchmark["point"])
    value = point_value(ctx, benchmark["point"])[0] if known else vmax / 2
    y = area.y + area.h * (py + ph * (1 - value / vmax))
    left, right = area.x + area.w * px, area.x + area.w * (px + pw)
    if known:
        line(ctx.deck, ctx.slide, left, y, right, y, color=QUIET, w=1.0, dash=DASH.DASH)
    caption = _bench_caption(ctx, benchmark)
    width = area.x + area.w - right - BENCH_GAP
    height = measure.height_in(caption, width, BENCH_PT)
    tb(ctx.deck, ctx.slide, right + BENCH_GAP, y - height / 2, width, height, caption, size=BENCH_PT, color=QUIET,
       anchor="m")


def _names(ctx: RenderCtx, area: Box, plot: tuple, texts: list, missing: list, tall: list) -> None:
    """Write each placeholder's name on the axis, where its column would stand. One that would rise out of the chart
    reports a fit warning."""
    px, py, pw, ph = plot
    slot, room = area.w * pw / len(texts), area.h * (py + ph) - LABEL_GAP
    for k, (text, gap, height) in enumerate(zip(texts, missing, tall)):
        if gap:
            ctx.warn_fit("column_bar:", text, height, room)
            write_name(ctx, Box(area.x + area.w * px + slot * k, area.y + room - height, slot, height), text)


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    shown = [point_value(ctx, point) for point in body["points"]]
    values, texts = [value for value, _ in shown], [text for _, text in shown]
    missing = [is_placeholder(point) for point in body["points"]]
    _check(ctx, body, values)
    if box.h < MIN_H:
        raise BodyError("a column chart needs a box at least %.2f in tall, not %.2f in" % (MIN_H, box.h))
    categories = list(body["categories"])
    marked = categories.index(body["highlight"])
    marked = None if missing[marked] else marked
    area = chart_area(ctx, body, box)
    plot = _plot(ctx, body, area)
    slot = area.w * plot[2] / len(texts)
    tall = [ctx.name_height("column_bar:", text, slot - NAME_GAP) if gap else LABEL_H
            for text, gap in zip(texts, missing)]
    vmax = _vmax(ctx, body, values, tall, area)
    names = [ctx.text(c) for c in categories]
    labels = ["" if gap else text for text, gap in zip(texts, missing)]  # the labels the chart draws itself
    inside = _inside(ctx, body, values, labels, marked, slot / (1 + GAP / 100), area.h * plot[3] / vmax)
    drawn = column_chart(ctx.deck, ctx.slide, area.x, area.y, area.w, area.h, names, values, labels=labels,
                         highlight=marked, vmax=vmax, plot=plot, gap=GAP, label_size=LABEL_PT, cat_size=CAT_PT,
                         inside=inside)
    _names(ctx, area, plot, texts, missing, tall)
    label_fit(ctx, "column_bar", labels, slot, LABEL_PT, [k == marked for k in range(len(texts))])
    label_fit(ctx, "column_bar", names, slot, CAT_PT, [False] * len(names))
    if "benchmark" in body:
        _benchmark(ctx, body["benchmark"], area, plot, vmax)
    if "cagr" in body:
        _cagr(ctx, body, drawn, _under_arrow(ctx, body, values, tall), area, vmax)
    return Ledger() if marked is None else Ledger().with_highlights(texts[marked])


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = [caption_line(ctx, body)]
    lines += ["%s: %s" % (ctx.text(c), ctx.point_text(p)) for c, p in zip(body.get("categories", ()),
                                                                          body.get("points", ()))]
    if isinstance(body.get("cagr"), Mapping):
        found = body["cagr"]
        lines.append("CAGR from %s to %s: %s" % (ctx.text(found.get("from")), ctx.text(found.get("to")),
                                                 ctx.point_text(found.get("point"))))
    if isinstance(body.get("benchmark"), Mapping):
        found = body["benchmark"]
        lines.append("Benchmark: %s %s" % (ctx.text(found.get("label")), ctx.point_text(found.get("point"))))
    return ghost_frame(ctx, box, "Column chart", [text for text in lines if text])


COMPONENT = component("column_bar", render, ghost, highlight_budget=1,
                      text_on_fill=((TEXT, BUBBLE_FILL), ("inverse", "structure"), ("structure", "highlight"),
                                    (GHOST_TEXT, GHOST_FILL)))
