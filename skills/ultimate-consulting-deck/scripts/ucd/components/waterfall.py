"""Waterfall: a running total built step by step, each step a floating column with its value on it.
The value of an up or down step is its size, never negative, since move says its direction; a total after the first
step equals what the steps before it come to, but for rounding. Rises and falls share one colour and no sign, so let the
step's name or the chart's name say which way it moves.

Each step names its column (label), its value (point) and how it moves the running total (move): total starts a
column from zero and sets the running total to its value, up adds its value and down takes it away. unit and name
caption the chart as in a column bar (A-06). Totals take the structure role and the other steps the secondary role;
highlight names the step whose column takes the highlight role, and the ledger records its value label. A placeholder
point has no value, so it draws no column and takes no highlight: its name in brackets, small and on as many lines as
it needs, sits at the running total after it, or halfway up the plot when there it would cross the axis or the chart's
top. A placeholder up or down step moves nothing. A placeholder
total leaves the running total where it was, unless the steps after it, up to the next total, would take that below
zero: its value is unknown, so they start instead from the least level that keeps them at or above zero. A step that
moves nothing has no column to write its label on, and a column shorter than its value label, as a small step beside a
large total is, leaves most of that label on the page past the column's ends; so unless it is the highlight, whose
label's text role reads on the page as well, either one takes the ghost fill, whose text role reads on the page.

The value labels are the chart's own, as the waterfall chart draws them: bold, centred on each column, in the text role
that reads on that column's fill. Each one is measured: a label wider than its column, whose ends would leave the
fill its colour reads on, or one that centred on its column would cross the axis into the step names or rise out of
the chart into the caption, as on a short step in a short box, reports a fit warning. A label taller than its own
column but clear of both spills past the column's ends, as the waterfall chart draws it, which is why that column
takes the ghost fill unless it is the highlight. Each step name has one line under the axis: a name wider than its
step's share of the plot reports a fit warning, as the renderer would otherwise turn the names on their side and cut
them. A total below zero, or a running total that falls further below zero than rounding explains, is a BodyError: the
columns rise from zero. So is an up or down step with a negative value, which would move the total against its move,
and so is a total further from the running total than rounding explains, unless a placeholder, whose value is
unknown, comes before it. So are steps whose units differ in currency or in K, M or B, which cannot be added up.
So is a box shorter than MIN_H, which leaves no room under the axis for that line of step names.
"""
from collections.abc import Mapping
from decimal import Decimal

from ucd.components.base import BodyError, Ledger, RenderCtx, component, ghost_frame, is_placeholder
from ucd.components.base import GHOST_FILL, GHOST_TEXT
from ucd.components.column_bar import CAPTION_H, HEADROOM, NAME_GAP, NO_ROOM, caption_line, chart_area, label_fit
from ucd.components.column_bar import one_unit, point_value, write_name
from ucd.draw import measure
from ucd.draw.charts import COLUMN_PLOT, plot_layout, waterfall
from ucd.draw.geometry import Box

ROLES = {"total": "structure", "up": "secondary", "down": "secondary"}
HIGHLIGHT = "highlight"
LABEL_PT = 13  # the size the waterfall chart writes its bold value labels at
CAT_PT = 10  # the size the waterfall chart writes its step names at, under the axis
GAP = 30  # the gap between columns, as a share of a column's width
LABEL_H = LABEL_PT * measure.LINE / 72  # one line of a value label
# how far rounding may put the running total from what it should be: this much in any case, and this share of a total
LEAST_SLACK, TOTAL_SHARE = 0.011, 0.01
HALF_UNIT = 0.55  # what rounding takes from or adds to a value, in units of its last decimal, with room for float sums
# the shortest box whose chart has room under the axis for one line of step names
MIN_H = CAPTION_H + CAT_PT * measure.LINE / 72 / (1 - COLUMN_PLOT[1] - COLUMN_PLOT[3])


def _floor(values: list, moves: list, missing: list) -> float:
    """The least running total from which these steps, up to the next total, stay at or above zero."""
    level = low = 0.0
    for value, move, gap in zip(values, moves, missing):
        if move == "total":
            break
        if not gap:
            level += value if move == "up" else -value
            low = min(low, level)
    return -low


def _rounding(ctx: RenderCtx, point: Mapping) -> float:
    """How far the point's value may be from the figure it was rounded from, by the decimals the spec writes it with or
    the slide shows, the more of the two."""
    found = {} if is_placeholder(point) else ctx.spec.points.get(point.get("data_ref", "")) or {}
    written = -Decimal(repr(found.get("value", 0))).normalize().as_tuple().exponent
    return HALF_UNIT * 10.0 ** -max(written, found.get("decimals") or 0, 0) if found else 0.0


def _bars(labels: list, values: list, moves: list, missing: list, rounding: list) -> list[tuple[float, float]]:
    """(base, height) for each step's column, following the running total. A placeholder, marked in missing, has no
    column: its bar is (the running total after it, 0). The running total may be off by the rounding of each value that
    made it, since the last total."""
    bars, running, slack = [], 0.0, 0.0
    for k, (label, value, move, gap, spread) in enumerate(zip(labels, values, moves, missing, rounding)):
        if gap:
            if move == "total":  # its value is unknown, so the steps after it may start from any level they need
                running = max(running, _floor(values[k + 1:], moves[k + 1:], missing[k + 1:]))
            bars.append((running, 0.0))
            continue
        if move == "total":
            if value < 0:
                raise BodyError("waterfall total %r is below zero; a total is drawn from zero up" % label)
            known = k and not any(missing[:k])
            if known and abs(value - running) > max(LEAST_SLACK, TOTAL_SHARE * value, slack + spread):
                raise BodyError("waterfall total %r is %.10g, but the steps before it come to %.10g"
                                % (label, value, running))
            bars.append((0.0, value))
            running, slack = value, spread
            continue
        if value < 0:
            raise BodyError("waterfall step %r has a negative value; give its size, as move says its direction" % label)
        slack += spread
        after = running + value if move == "up" else running - value
        if after < -max(LEAST_SLACK, slack):
            raise BodyError("waterfall step %r takes the running total below zero" % label)
        after = max(after, 0.0)
        bars.append((min(running, after), abs(after - running)))
        running = after
    return bars


def _roles(steps: list, bars: list, marked, per_unit: float) -> list[str]:
    """Each column's fill role: highlight for the marked step; the ghost fill for any other step whose column, at
    per_unit inches to a unit of value, is shorter than its value label, so that the label, which spills past the
    column's ends onto the page, takes a text role that reads there; otherwise its move's role."""
    return [HIGHLIGHT if k == marked else GHOST_FILL if height * per_unit < LABEL_H else ROLES[step["move"]]
            for k, (step, (_, height)) in enumerate(zip(steps, bars))]


def _check(body: Mapping, labels: list) -> None:
    if len(set(labels)) != len(labels):
        raise BodyError("waterfall step labels must differ, since highlight names one")
    if "highlight" in body and body["highlight"] not in labels:
        raise BodyError("highlight %r is not one of the steps %s" % (body["highlight"], ", ".join(labels)))


def _room(area: Box, vmax: float, level: float) -> float:
    """The height a label centred at level has: twice its distance to the axis or to the chart's top, the nearer."""
    _, py, _, ph = COLUMN_PLOT
    axis = area.y + area.h * (py + ph)
    centre = area.y + area.h * (py + ph * (1 - level / vmax))
    return 2 * min(axis - centre, centre - area.y)


def _clear(area: Box, vmax: float, bars: list, missing: list, tall: list) -> list[tuple[float, float]]:
    """Move each placeholder's bar halfway up the plot where its name, as tall as tall says and centred on it, would
    cross the axis or the chart's top."""
    return [(vmax / 2, 0.0) if gap and _room(area, vmax, base) < need else (base, height)
            for (base, height), gap, need in zip(bars, missing, tall)]


def _label_room(ctx: RenderCtx, area: Box, bars: list, vmax: float, texts: list, tall: list) -> None:
    """Report a fit warning for each text that, centred on its column, crosses the axis or the chart's top."""
    for (base, height), text, need in zip(bars, texts, tall):
        ctx.warn_fit("waterfall:", text, need, max(_room(area, vmax, base + height / 2), NO_ROOM))


def _names(ctx: RenderCtx, area: Box, bars: list, vmax: float, texts: list, missing: list, tall: list) -> None:
    """Write each placeholder's name over the chart, across its step's share of the plot, centred on its bar."""
    px, py, pw, ph = COLUMN_PLOT
    slot = area.w * pw / len(bars)
    for k, ((base, _), text, gap, need) in enumerate(zip(bars, texts, missing, tall)):
        if gap:
            y = area.y + area.h * (py + ph * (1 - base / vmax)) - need / 2
            write_name(ctx, Box(area.x + area.w * px + slot * k, y, slot, need), text)


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    steps = body["steps"]
    labels = [step["label"] for step in steps]
    _check(body, labels)
    if box.h < MIN_H:
        raise BodyError("a waterfall needs a box at least %.2f in tall, not %.2f in" % (MIN_H, box.h))
    one_unit(ctx, "waterfall", [step["point"] for step in steps], words=False)
    shown = [point_value(ctx, step["point"]) for step in steps]
    missing = [is_placeholder(step["point"]) for step in steps]
    bars = _bars(labels, [value for value, _ in shown], [step["move"] for step in steps], missing,
                 [_rounding(ctx, step["point"]) for step in steps])
    marked = labels.index(body["highlight"]) if "highlight" in body else None
    marked = None if marked is None or missing[marked] else marked
    vmax = (max(base + height for base, height in bars) * HEADROOM) or 1.0
    area = chart_area(ctx, body, box)
    px, py, pw, ph = COLUMN_PLOT
    roles = _roles(steps, bars, marked, area.h * ph / vmax)
    texts, slot = [text for _, text in shown], area.w * pw / len(steps)
    tall = [ctx.name_height("waterfall:", text, slot - NAME_GAP) if gap else LABEL_H
            for text, gap in zip(texts, missing)]
    bars = _clear(area, vmax, bars, missing, tall)
    values = ["" if gap else text for text, gap in zip(texts, missing)]  # the labels the chart draws itself
    names = [ctx.text(label) for label in labels]
    chart = waterfall(ctx.deck, ctx.slide, area.x, area.y, area.w, area.h, names,
                      [base for base, _ in bars], [height for _, height in bars], roles, values, vmax, gap=GAP)
    plot_layout(chart, px, py, pw, ph)  # the same plot box as a column bar's, so the columns are measured as drawn
    _names(ctx, area, bars, vmax, texts, missing, tall)
    label_fit(ctx, "waterfall", values, slot / (1 + GAP / 100), LABEL_PT, [True] * len(steps))
    label_fit(ctx, "waterfall", names, slot, CAT_PT, [False] * len(steps))
    _label_room(ctx, area, bars, vmax, texts, tall)
    return Ledger() if marked is None else Ledger().with_highlights(texts[marked])


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = [caption_line(ctx, body)]
    lines += ["%s (%s): %s" % (ctx.text(step.get("label")), ctx.text(step.get("move")),
                               ctx.point_text(step.get("point")))
              for step in body.get("steps", ()) if isinstance(step, Mapping)]
    return ghost_frame(ctx, box, "Waterfall", [text for text in lines if text])


COMPONENT = component("waterfall", render, ghost, highlight_budget=1, text_on_fill=(
    ("inverse", "structure"), ("inverse", "secondary"), ("structure", HIGHLIGHT), (GHOST_TEXT, GHOST_FILL)))
