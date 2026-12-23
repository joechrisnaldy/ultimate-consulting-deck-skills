"""Slope: one line per item between two periods, its value written at each end and its label after the end value.

periods names the left and right rules. Each line has a label and a point at each end, from and to. unit and name
caption the chart as in a column bar (A-06). highlight names the line drawn in the highlight role, thicker, with both
its end texts in the highlight colour, and the ledger records them; the other lines are drawn in the muted role. A
placeholder point has no value, so it is written as its name in brackets at its line's other end's level, the line
moving nothing, as a waterfall's placeholder step moves nothing, or halfway up the scale when both ends are
placeholders. The name is small and takes as many lines as it needs, and a start column that holds one is wider, up to
NAME_W; a name that would run into the caption or a period name reports a fit warning. The lines rise from zero at the
foot of the rules, so a negative value is a BodyError, as in a column bar, and so are points in different units, a box
too short to leave MIN_RISE between the foot of the rules and the top of the scale, and a box too narrow for MIN_SPAN
between the rules.

The period names, the start values and the end texts sit in boxes of fixed size, so each one that needs more than
one line reports a fit warning. The start values stand one above another by the left rule and the end texts by the
right rule, each in a box centred at its value's level, LINE_H tall or as tall as a placeholder's name; so a text whose
box reaches into the box of the next text down, as two values within a line's height of each other do, reports a fit
warning too. The period names stand PERIOD_GAP under the foot of the rules, clear of the box of a value at zero.
"""
from collections.abc import Iterator, Mapping

from ucd.components.base import BodyError, Ledger, RenderCtx, component, ghost_frame, is_placeholder
from ucd.components.base import GHOST_FILL, GHOST_TEXT, PLACEHOLDER_PT
from ucd.components.column_bar import CAPTION_H, caption_line, chart_area, one_unit, point_value
from ucd.draw import measure
from ucd.draw.charts import slope_chart
from ucd.draw.geometry import Box

HEADROOM = 1.1
LABEL_PT = 11  # slope_chart writes every text in bold at this size
LINE_H = 0.26  # the height of slope_chart's value and label boxes
START_W = 0.7  # the width of slope_chart's start value boxes
START_GAP = 0.15  # from the start texts to the left rule
NAME_W, NAME_SHARE = 1.5, 0.15  # start boxes that hold a placeholder's name take this share of the box, at most NAME_W
PERIOD_W, PERIOD_H = 1.0, 0.25  # the size of slope_chart's period boxes
LEFT_PAD = 0.1  # from the box's left edge to the start texts
END_GAP = 0.17  # from the right rule to the end texts
END_SHARE, END_W = 0.4, 2.75  # the end texts take this share of the box's width, at most END_W
MIN_SPAN = 0.5  # the shortest distance between the two rules
# the narrowest box that leaves MIN_SPAN
MIN_W = (LEFT_PAD + START_W + START_GAP + MIN_SPAN + END_GAP) / (1 - END_SHARE)
TOP_ROOM = 0.25  # from the top of the chart area to the highest value
PERIOD_GAP = 0.15  # between the foot of a rule and its period name, over half a LINE_H, which a value at zero takes
BOTTOM_ROOM = PERIOD_GAP + PERIOD_H  # under the lowest value, for the period names
MIN_RISE = LINE_H  # the shortest scale, from the foot of the rules up to vmax: one text line
MIN_H = CAPTION_H + TOP_ROOM + MIN_RISE + BOTTOM_ROOM  # the shortest box that leaves MIN_RISE
NO_ROOM = 0.01  # the room of a text level with the next one down, above zero as warn_fit needs
WIDTHS = {"highlight": 3.0, "muted": 1.5}
END_SEP = "  "  # slope_chart's separator between an end value and its label


def _ordered(expected: list[tuple[float, str]]):
    """The fmt slope_chart takes: each call returns the next text, and checks it was asked for the value it expects,
    so the texts follow the order slope_chart writes them (each line's start, then its end)."""
    queue: Iterator[tuple[float, str]] = iter(expected)

    def fmt(value: float) -> str:
        wanted, text = next(queue)
        if value != wanted:
            raise RuntimeError("slope_chart asked for %r where %r was expected" % (value, wanted))
        return text
    return fmt


def _fits(ctx: RenderCtx, text: str, width: float, height: float) -> None:
    ctx.warn_fit("slope:", text, measure.height_in(text, width, LABEL_PT, True), height)


def _level(value: float, vmax: float, y_top: float, y_bottom: float) -> float:
    """Where slope_chart draws value on the slide: zero at the foot of the rules, y_bottom, and vmax at y_top."""
    return y_bottom - value / vmax * (y_bottom - y_top)


def _placed(entry: Mapping, ends: tuple, vmax: float) -> tuple:
    """A line's two (value, text) ends with each placeholder end, which has no value, level with the other end, or
    both halfway up the scale when both are placeholders."""
    (v0, t0), (v1, t1) = ends
    gap0, gap1 = (is_placeholder(entry[end]) for end in ("from", "to"))
    if gap0 and gap1:
        return (vmax / 2, t0), (vmax / 2, t1)
    return (v1 if gap0 else v0, t0), (v0 if gap1 else v1, t1)


def _stacked(ctx: RenderCtx, side: list[tuple[float, str, float]]) -> None:
    """Report a fit warning for each (level, text, height) on one side whose box, centred at its level, reaches into
    the box of the next text down."""
    placed = sorted(side)
    for (level, text, height), (below, _, next_height) in zip(placed, placed[1:]):
        ctx.warn_fit("slope:", text, (height + next_height) / 2, max(below - level, NO_ROOM))


def _text_height(ctx: RenderCtx, text: str, missing: bool, width: float, room: float) -> float:
    """The height of a text's box, with a fit warning when the text needs more than it can have: one line for a value,
    and room for a placeholder's name, whose box is as tall as the name."""
    if not missing:
        _fits(ctx, text, width, LINE_H)
        return LINE_H
    height = ctx.name_height("slope:", text, width)
    ctx.warn_fit("slope:", text, height, max(room, NO_ROOM))
    return height


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = body["lines"]
    labels = [entry["label"] for entry in lines]
    if len(set(labels)) != len(labels):
        raise BodyError("slope line labels must differ, since highlight names one")
    if "highlight" in body and body["highlight"] not in labels:
        raise BodyError("highlight %r is not one of the lines %s" % (body["highlight"], ", ".join(labels)))
    one_unit(ctx, "slope", [entry[end] for entry in lines for end in ("from", "to")])
    ends = [(point_value(ctx, entry["from"]), point_value(ctx, entry["to"])) for entry in lines]
    negative = [label for label, pair in zip(labels, ends) if any(value < 0 for value, _ in pair)]
    if negative:
        raise BodyError("slope lines rise from zero, so %s cannot show a negative value" % ", ".join(negative))
    area = chart_area(ctx, body, box)
    end_w = min(END_W, area.w * END_SHARE)
    named = any(is_placeholder(entry["from"]) for entry in lines)
    start_w = max(START_W, min(NAME_W, area.w * NAME_SHARE)) if named else START_W
    x_left, x_right = area.x + LEFT_PAD + start_w + START_GAP, area.x + area.w - end_w - END_GAP
    if x_right - x_left < MIN_SPAN:
        raise BodyError("a slope chart needs a box at least %.2f in wide, not %.2f in" % (MIN_W, box.w))
    y_top, y_bottom = area.y + TOP_ROOM, area.y + area.h - BOTTOM_ROOM
    if y_bottom - y_top < MIN_RISE:
        raise BodyError("a slope chart needs a box at least %.2f in tall, not %.2f in" % (MIN_H, box.h))
    vmax = (max(value for pair in ends for value, _ in pair) * HEADROOM) or 1.0
    placed = [_placed(entry, pair, vmax) for entry, pair in zip(lines, ends)]
    series, expected, starts, finishes, looks, ledger = [], [], [], [], {}, Ledger()
    for entry, ((v0, t0), (v1, t1)) in zip(lines, placed):
        role = "highlight" if entry["label"] == body.get("highlight") else "muted"
        label = ctx.text(entry["label"])
        series.append((v0, v1, role, WIDTHS[role], label))
        expected += [(v0, t0), (v1, t1)]
        for side, value, text, end, width in ((starts, v0, t0, "from", start_w),
                                              (finishes, v1, t1 + END_SEP + label, "to", end_w)):
            level, missing = _level(value, vmax, y_top, y_bottom), is_placeholder(entry[end])
            room = 2 * min(level - area.y, y_bottom + PERIOD_GAP - level)
            height = _text_height(ctx, text, missing, width, room)
            side.append((level, text, height))
            looks.update({text: (PLACEHOLDER_PT, height)} if missing else {})
        if role == "highlight":
            ledger = ledger.with_highlights(t0, t1 + END_SEP + label)
    periods = [ctx.text(period) for period in body["periods"]]
    for period in periods:
        _fits(ctx, period, PERIOD_W, PERIOD_H)
    for side in (starts, finishes):
        _stacked(ctx, side)
    slope_chart(ctx.deck, ctx.slide, x_left, x_right, y_top, y_bottom, vmax, series, periods, _ordered(expected),
                label_w=end_w, year_gap=PERIOD_GAP, start_w=start_w, looks=looks)
    return ledger


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = [caption_line(ctx, body)]
    lines.append(" to ".join(ctx.text(period) for period in body.get("periods", ())))
    lines += ["%s: %s to %s" % (ctx.text(entry.get("label")), ctx.point_text(entry.get("from")),
                                ctx.point_text(entry.get("to")))
              for entry in body.get("lines", ()) if isinstance(entry, Mapping)]
    return ghost_frame(ctx, box, "Slope chart", [text for text in lines if text])


COMPONENT = component("slope", render, ghost, highlight_budget=2, text_on_fill=((GHOST_TEXT, GHOST_FILL),))
