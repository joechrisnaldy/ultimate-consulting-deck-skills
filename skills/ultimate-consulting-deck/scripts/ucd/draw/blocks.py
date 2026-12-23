"""Content blocks: stacked text, tables, option matrices, icon columns, process chevrons, plans and risk charts.

Every colour is a theme role name. Rating words map to wash roles through RATINGS, so a colour never
carries a rating on its own.
"""
import math
from types import MappingProxyType

from pptx.enum.dml import MSO_LINE_DASH_STYLE as DASH
from pptx.enum.shapes import MSO_SHAPE

from ucd.draw import measure
from ucd.draw.furniture import label_box, pill
from ucd.draw.geometry import CW, XL, XR
from ucd.draw.primitives import (_strip_style, arrow, bullets, chip, icon_circle, line, rect, shape_text, slide_no,
                                  tb, text_role)
from ucd.draw.report import BuildWarning

RATINGS = MappingProxyType({
    "Low": "wash_good", "Good": "wash_good", "Strong": "wash_good", "Yes": "wash_good",
    "Medium": "wash_caution", "Fair": "wash_caution", "Mixed": "wash_caution", "Partly": "wash_caution",
    "Partly holds": "wash_caution",
    "Medium-High": "wash_bad", "Weak": "wash_bad", "Poor": "wash_bad", "No": "wash_bad", "Reversed": "wash_bad",
    "High": "wash_worst",
    "Expired": "panel", "Neutral": "panel",
})
MATRIX_WORDS = ("Good", "Fair", "Poor")
STEP_LAP = 0.17  # every chevron but the last runs this far on towards the next one
STEP_INSET = (0.08, 0.04)  # shape_text's own margins, at each side and above and below


def _rating_role(word):
    """Fill role for a rating word; a word outside the vocabulary is an error, not a guess."""
    try:
        return RATINGS[word]
    except KeyError:
        raise ValueError("rating %r is not one of: %s" % (word, ", ".join(RATINGS))) from None


def stack_items(deck, s, x, y, w, items, name_size=11.5, desc_size=10.5, gap=0.14, sep=True, max_y=6.6,
                tag_size=9, tag_color="muted"):
    """Lay items down the page as a bold name over a description, with an optional small tag line. Each block
    takes the height its wrapped text needs. Returns the y below the last item; past max_y it records a fit
    warning."""
    yy = y
    for k, it in enumerate(items):
        name, desc = it[0], it[1]
        tag = it[2] if len(it) > 2 else None
        h1 = measure.height_in(name, w, name_size, True)
        h2 = measure.height_in(desc, w, desc_size, spacing=1.04)
        tb(deck, s, x, yy, w, h1 + 0.02, name, size=name_size, bold=True)
        tb(deck, s, x, yy + h1 + 0.03, w, h2 + 0.04, desc, size=desc_size, spacing=1.04)
        yy += h1 + h2 + 0.08
        if tag:
            tb(deck, s, x, yy, w, 0.2, tag, size=tag_size, bold=True, color=tag_color)
            yy += 0.2
        if sep and k < len(items) - 1:
            line(deck, s, x, yy + gap / 2 - 0.02, x + w, yy + gap / 2 - 0.02, color="rule", w=0.5, dash=DASH.DASH)
        yy += gap
    if yy > max_y:
        cut = max(1, math.ceil((yy - max_y) / (yy - y) * 100))
        deck.report.add(BuildWarning("fit", slide_no(deck, s), "stack_items:", str(items[0][0])[:50], cut))
    return yy


def _table_cell(deck, s, kind, val, x, w, yy, rh, size, al):
    pad = 0.12 if al == "l" else 0.04
    if kind == "num":
        chip(deck, s, x + w / 2, yy + rh / 2, val, d=0.36, fill="highlight", size=12)
    elif kind == "label":
        label_box(deck, s, x, yy + 0.07, w - 0.08, rh - 0.14, val, size=11.5)
    elif kind == "bold":
        tb(deck, s, x + pad, yy + 0.05, w - 2 * pad, rh - 0.1, val, size=size + 0.5, bold=True, anchor="m",
           align=al, spacing=1.02)
    else:
        tb(deck, s, x + pad, yy + 0.05, w - 2 * pad, rh - 0.1, val, size=size, anchor="m", align=al,
           spacing=1.04, color="muted" if kind == "grey" else "text")


def table(deck, s, cols, rows, y0=1.6, hh=0.45, rhh=1.0, size=11, x0=XL, x_end=None, pill_w=None,
          aligns=None, head_size=11):
    """Grid with a filled header band and a dashed rule between rows. cols pairs each header with its width;
    each row is a list of (kind, value) cells, where kind is num (numbered chip), pill (a RATINGS word),
    label (solid caption), bold, txt or grey (quiet text such as n/a). aligns names l, c or r for each
    column and defaults to left everywhere. rhh sets every row's height, or one height per row as a list.
    Returns the y of the table's bottom edge."""
    xs = [x0]
    for _, w in cols[:-1]:
        xs.append(xs[-1] + w)
    x_end = x_end or (xs[-1] + cols[-1][1])
    for j, (lab, w) in enumerate(cols):
        hb = rect(deck, s, xs[j] + (0 if j == 0 else 0.04), y0, w - (0 if j == 0 else 0.04), hh, fill="structure")
        al = aligns[j] if aligns else "l"
        shape_text(deck, hb, lab, size=head_size, bold=True, align=al, ml=0.12 if al == "l" else 0.03)
    yy = y0 + hh + 0.05
    for i, row in enumerate(rows):
        rh = rhh[i] if isinstance(rhh, (list, tuple)) else rhh
        for j, (kind, val) in enumerate(row):
            x, w = xs[j], cols[j][1]
            if kind == "pill":
                pw = pill_w or (w - 0.3)
                pill(deck, s, x + (w - pw) / 2, yy + rh / 2 - 0.17, pw, 0.34, val, _rating_role(val), size=10)
            else:
                _table_cell(deck, s, kind, val, x, w, yy, rh, size, aligns[j] if aligns else "l")
        yy += rh
        if i < len(rows) - 1:
            line(deck, s, x0, yy, x_end, yy, color="muted", w=0.5, dash=DASH.DASH)
    return yy


def _matrix_head(deck, s, opts, win, xc0, colw, gx, y0, headh):
    for c, (let, name) in enumerate(opts):
        xx = xc0 + c * (colw + gx)
        won = c == win
        chip(deck, s, xx + 0.2, y0 + headh / 2, let, d=0.34, fill="highlight" if won else "ghost", size=12)
        tb(deck, s, xx + 0.45, y0, colw - 0.47, headh, name, size=11.5, bold=True,
           color="text" if won else "muted", anchor="m", spacing=1.0)
        line(deck, s, xx, y0 + headh + 0.05, xx + colw, y0 + headh + 0.05, color="text" if won else "muted", w=1.0)


def _matrix_legend(deck, s, x, y):
    for word in MATRIX_WORDS:
        rect(deck, s, x, y + 0.04, 0.22, 0.16, fill=RATINGS[word])
        tb(deck, s, x + 0.28, y, 0.6, 0.24, word, size=9, color="muted", anchor="m", check=False)
        x += 0.95
    rect(deck, s, x + 0.05, y + 0.03, 0.3, 0.18, fill=None, line="caution", lw=2.0)
    tb(deck, s, x + 0.45, y, 2.0, 0.24, "Preferred option", size=9, color="muted", anchor="m", check=False)


def options_matrix(deck, s, opts, crits, cells, overall, win, y0=1.55, labw=2.3, rowh=0.7, headh=0.6, size=10):
    """Score options against criteria, framing the favoured option in the caution role.
    opts pairs a letter with a name, crits lists the criteria, and cells[r][c] is a (Good|Fair|Poor, text)
    pair for criterion r and option c; each cell opens with its rating word. overall holds one verdict per
    option and win picks the favoured column, so the rest are drawn in quieter tones. Returns the y of the
    matrix's bottom edge."""
    for row in cells:
        for rating, _ in row:
            if rating not in MATRIX_WORDS:
                raise ValueError("cell rating %r is not one of: %s" % (rating, ", ".join(MATRIX_WORDS)))
    n = len(opts)
    gx = 0.1
    xc0 = XL + labw + 0.12
    colw = (XR - xc0 - gx * (n - 1)) / n
    _matrix_head(deck, s, opts, win, xc0, colw, gx, y0, headh)
    yy = y0 + headh + 0.15
    for r, crit in enumerate(crits):
        label_box(deck, s, XL, yy, labw, rowh - 0.08, crit, size=11)
        for c in range(n):
            rating, txt = cells[r][c]
            cell = rect(deck, s, xc0 + c * (colw + gx), yy, colw, rowh - 0.08, fill=RATINGS[rating])
            runs = [(rating + (": " if txt else ""), {"bold": True})] + ([(txt, {})] if txt else [])
            shape_text(deck, cell, [runs], size=size, color="text", align="l", anchor="m", ml=0.1, mt=0.03,
                       spacing=1.0)
        yy += rowh
    line(deck, s, XL, yy + 0.01, XR, yy + 0.01, color="text", w=0.75)
    yy += 0.1
    tb(deck, s, XL, yy, labw, 0.4, "Overall", size=12, bold=True, anchor="m")
    for c in range(n):
        tb(deck, s, xc0 + c * (colw + gx) + 0.1, yy, colw - 0.2, 0.4, overall[c], size=12, bold=True,
           color="highlight" if c == win else "muted", anchor="m")
    yend = yy + 0.42
    xw = xc0 + win * (colw + gx)
    rect(deck, s, xw - 0.05, y0 - 0.05, colw + 0.1, yend - y0 + 0.08, fill=None, line="caution", lw=2.5)
    _matrix_legend(deck, s, XL, yend + 0.14)
    return yend


def four_columns(deck, s, heads, icons, bullet_lists, implications, highlight=0, impl_label="Implication",
                 y_icon=2.1, d=0.86, bullet_size=11, impl_h=1.32, impl_y=5.15):
    """One column per issue (three or four). Each stacks a round icon on a vertical stem, a heading, a thin
    divider, a bullet list and a closing box that carries that column's implication. Only the column at
    index highlight gets a coloured closing box; the rest stay neutral."""
    n = len(heads)
    cw = (CW - (n - 1) * 0.25) / n
    for i in range(n):
        xx = XL + i * (cw + 0.25)
        cx = xx + cw / 2
        icon_circle(deck, s, cx, y_icon, d, icons[i])
        line(deck, s, cx, y_icon + d / 2, cx, y_icon + d / 2 + 0.23, color="text", w=0.75)
        tb(deck, s, xx, y_icon + d / 2 + 0.29, cw, 0.3, heads[i], size=12.5, bold=True, align="c")
        ytop = y_icon + d / 2 + 0.67
        line(deck, s, xx, ytop, xx + cw, ytop, color="text", w=0.5)
        bullets(deck, s, xx + 0.05, ytop + 0.13, cw - 0.1, impl_y - ytop - 0.25, bullet_lists[i], size=bullet_size,
                gap=6, spacing=1.04)
        if implications:
            fill = "highlight" if i == highlight else "panel"
            tcol = text_role(deck, fill, "inverse" if i == highlight else "text")
            rect(deck, s, xx, impl_y, cw, impl_h, fill=fill)
            tb(deck, s, xx + 0.16, impl_y + 0.1, cw - 0.32, 0.25, impl_label, size=10.5, bold=True, color=tcol)
            tb(deck, s, xx + 0.16, impl_y + 0.37, cw - 0.32, impl_h - 0.45, implications[i], size=11, color=tcol,
               spacing=1.04)


def icon_rows(deck, s, x, y, w, items, d=0.52, step=0.82, label_size=12, text_size=10.5, text_h=0.52):
    """Draw one row per item, step apart: a round icon at the left, then a bold label with a line of
    explanation. Each item is a tuple of icon name, label and text, in that order."""
    for k, (ic, lab, txt) in enumerate(items):
        yy = y + k * step
        icon_circle(deck, s, x + d / 2, yy + 0.3, d, ic)
        tb(deck, s, x + d + 0.18, yy, w - d - 0.18, 0.26, lab, size=label_size, bold=True)
        tb(deck, s, x + d + 0.18, yy + 0.27, w - d - 0.18, text_h, txt, size=text_size, spacing=1.03)


def stat_rows(deck, s, x, y, w, stats, step=1.05, big_w=1.85, big_size=30, sep=True):
    """Draw one row per statistic, step apart: an oversized figure in a left column, then its label and an
    explanation. Each stat is a tuple of figure, label and text, in that order. big_size is one size for every figure
    or a list with one per row."""
    sizes = big_size if isinstance(big_size, (list, tuple)) else [big_size] * len(stats)
    for k, ((big, lab, txt), size) in enumerate(zip(stats, sizes)):
        yy = y + k * step
        tb(deck, s, x, yy, big_w, 0.85, big, size=size, bold=True, color="structure", anchor="m", check=False)
        tb(deck, s, x + big_w + 0.09, yy + 0.08, w - big_w - 0.09, 0.3, lab, size=12.5, bold=True)
        tb(deck, s, x + big_w + 0.09, yy + 0.4, w - big_w - 0.09, step - 0.5, txt, size=11, spacing=1.03)
        if sep and k < len(stats) - 1:
            line(deck, s, x, yy + step - 0.07, x + w, yy + step - 0.07, color="muted", w=0.5, dash=DASH.DASH)


def chevron_room(k: int, count: int, total_w: float, h: float, gap: float) -> tuple[float, float]:
    """The width and height the label of step k has in a row that chevrons draws. A chevron keeps its text clear of its
    notch and its point, half its height each, and the first step, which has no notch, clear of half its point. The
    width is zero or less for a step too narrow to hold any text."""
    step_w = (total_w - gap * (count - 1)) / count + (STEP_LAP if k < count - 1 else 0)
    return step_w - (h / 4 if k == 0 else h) - 2 * STEP_INSET[0], h - 2 * STEP_INSET[1]


def chevrons(deck, s, x0, y, total_w, labels, h=0.58, gap=0.12, colors=("highlight", "secondary", "structure"),
             size=12):
    """Spread one labelled step per entry of labels across total_w, with the first step squared off on its
    left edge and the rest notched. Step fills repeat the theme roles listed in colors. Returns the
    left edge of every step as a list, plus the shared step width."""
    n = len(labels)
    cw = (total_w - gap * (n - 1)) / n
    xs = []
    for c, lab in enumerate(labels):
        xx = x0 + c * (cw + gap)
        shp = MSO_SHAPE.PENTAGON if c == 0 else MSO_SHAPE.CHEVRON
        b = rect(deck, s, xx, y, cw + (STEP_LAP if c < n - 1 else 0), h, fill=colors[c % len(colors)], shape=shp)
        shape_text(deck, b, lab, size=size, bold=True)
        xs.append(xx)
    return xs, cw


def plan_grid(deck, s, phases, tracks, milestones=None, labw=1.95, top=1.55, row_h=None, size=10.5):
    """Phased plan: a chevron per phase, caution triangles for milestones, and one labelled row per track
    with bullets under each phase. tracks pairs a row label with one bullet list per phase, in phase order;
    milestones pairs the index of the phase a milestone closes with its caption."""
    xc0 = XL + labw + 0.15
    gx = 0.1
    xs, cw = chevrons(deck, s, xc0, top, XR - xc0, phases, h=0.55, gap=gx, size=11.5)
    for pi, mlab in milestones or []:
        mx = (xs[pi] + cw + gx / 2) if pi < len(phases) - 1 else XR - 0.1
        rect(deck, s, mx - 0.11, top + 0.63, 0.22, 0.19, fill="caution", shape=MSO_SHAPE.ISOSCELES_TRIANGLE)
        tb(deck, s, mx - 2.4, top + 0.85, 2.4, 0.22, mlab, size=9, bold=True, align="r", check=False)
    ty0 = top + 1.17
    trh = row_h or min(1.0, (6.55 - ty0) / len(tracks))
    for r, (lab, cols_) in enumerate(tracks):
        yy = ty0 + r * trh
        label_box(deck, s, XL, yy + 0.06, labw, trh - 0.12, lab, size=11)
        for c, items in enumerate(cols_):
            bullets(deck, s, xs[c] + 0.08, yy + 0.1, cw - 0.16, trh - 0.15, items, size=size, gap=3, spacing=1.03)
        if r < len(tracks) - 1:
            line(deck, s, XL, yy + trh, XR, yy + trh, color="muted", w=0.5, dash=DASH.DASH)
    for c in range(1, len(phases)):
        x = xs[c] - gx / 2
        line(deck, s, x, ty0, x, ty0 + len(tracks) * trh, color="muted", w=0.75, dash=DASH.ROUND_DOT)


def _risk_markers(deck, s, xi, xr, cy):
    if xi != xr:
        arrow(deck, s, xi - 0.2 if xr < xi else xi + 0.2, cy, xr + 0.22 if xr < xi else xr - 0.22, cy,
              color="text", w=1.25)
        rect(deck, s, xi - 0.17, cy - 0.17, 0.34, 0.34, fill="inverse", line="muted", lw=1.5, shape=MSO_SHAPE.OVAL)
    else:
        rect(deck, s, xr - 0.27, cy - 0.27, 0.54, 0.54, fill="inverse", line="muted", lw=1.5, shape=MSO_SHAPE.OVAL)
    rect(deck, s, xr - 0.2, cy - 0.2, 0.4, 0.4, fill="structure", shape=MSO_SHAPE.OVAL)


def risk_shift(deck, s, rows, levels=("Low", "Medium", "Medium-High", "High"), notes=None, y0=2.3, step=0.95,
               label_w=3.0, lx0=3.85, lw_=1.72, legend=("Inherent (before controls)", "Residual (after controls)")):
    """Plot every risk on a strip of coloured level bands, marking where it sits before controls and where
    it lands after. Each row is a tuple of risk name, starting level and ending level. The optional notes
    line up with the rows, each a tuple of text and a flag; flagged notes use the highlight role. A level
    missing from RATINGS is drawn on the neutral panel fill."""
    fills = [RATINGS.get(lv, "panel") for lv in levels]
    lcx = {lv: lx0 + lw_ * (k + 0.5) for k, lv in enumerate(levels)}
    band_h = step * len(rows) + 0.2
    tb(deck, s, lx0, y0 - 0.8, lw_ * len(levels), 0.25, "Risk level", size=9, bold=True, color="muted", align="c")
    for k, lv in enumerate(levels):
        xx = lx0 + k * lw_
        rect(deck, s, xx + 0.03, y0 - 0.22, lw_ - 0.06, band_h, fill=fills[k])
        tb(deck, s, xx, y0 - 0.54, lw_, 0.28, lv, size=11, bold=True, align="c", anchor="m")
    for i, (nm, inh, res) in enumerate(rows):
        yy = y0 + i * step
        label_box(deck, s, XL, yy, label_w, 0.6, nm, size=11.5)
        _risk_markers(deck, s, lcx[inh], lcx[res], yy + 0.3)
        if notes:
            txt, hi = notes[i]
            nx = lx0 + lw_ * len(levels) + 0.12
            tb(deck, s, nx, yy, XR - nx, 0.6, txt, size=11, bold=hi, color="highlight" if hi else "text",
               anchor="m")
    ly = y0 - 0.22 + band_h + 0.12
    rect(deck, s, lx0 + 0.1, ly + 0.03, 0.2, 0.2, fill="inverse", line="muted", lw=1.5, shape=MSO_SHAPE.OVAL)
    tb(deck, s, lx0 + 0.4, ly, 2.6, 0.26, legend[0], size=9.5, color="muted", anchor="m", check=False)
    rect(deck, s, lx0 + 2.9, ly + 0.03, 0.2, 0.2, fill="structure", shape=MSO_SHAPE.OVAL)
    tb(deck, s, lx0 + 3.2, ly, 2.6, 0.26, legend[1], size=9.5, color="muted", anchor="m", check=False)


def _lens_points(x1, x2, cy, r, steps=60):
    """Outline of the overlap of two circles of radius r centred on (x1, cy) and (x2, cy), in inches."""
    a = math.acos(((x2 - x1) / 2) / r)
    pts = [(x1 + r * math.cos(-a + 2 * a * k / steps), cy - r * math.sin(-a + 2 * a * k / steps))
           for k in range(steps + 1)]
    pts += [(x2 + r * math.cos(math.pi - a + 2 * a * k / steps), cy - r * math.sin(math.pi - a + 2 * a * k / steps))
            for k in range(1, steps)]
    return pts


def venn(deck, s, cx, cy, r, d, lab_l, sub_l, lab_r, sub_r, center=("JV", "50:50")):
    """Draw a two-set diagram for a dark page: circle outlines of radius r with centres d apart, and the
    shared region filled in the highlight role. center holds the text placed in that region (first line
    big); lab_l, sub_l, lab_r and sub_r caption the left and right sets."""
    x1, x2 = cx - d / 2, cx + d / 2
    for x in (x1, x2):
        rect(deck, s, x - r, cy - r, 2 * r, 2 * r, fill=None, line="ghost", lw=1.25, shape=MSO_SHAPE.OVAL)
    m = [(int(round(px * 1000)), int(round(py * 1000))) for px, py in _lens_points(x1, x2, cy, r)]
    builder = s.shapes.build_freeform(m[0][0], m[0][1], scale=914.4)
    builder.add_line_segments(m[1:], close=True)
    lens = builder.convert_to_shape()
    _strip_style(lens)
    lens.fill.solid()
    lens.fill.fore_color.rgb = deck.theme.rgb("highlight")
    lens.line.fill.background()
    lens_w = 2 * r - d
    tb(deck, s, cx - lens_w / 2, cy - 0.55, lens_w, 1.1,
       [[(center[0], {"size": 22, "bold": True})]] + [[(t, {"size": 11})] for t in center[1:]],
       color=text_role(deck, "highlight", "inverse"), align="c", anchor="m", check=False)
    for lx, lab, sub in ((x1 - 0.55 * r, lab_l, sub_l), (x2 + 0.55 * r, lab_r, sub_r)):
        tb(deck, s, lx - 1.0, cy - 0.62, 2.0, 0.45, lab, size=22, bold=True, color="inverse", align="c",
           anchor="m", check=False)
        tb(deck, s, lx - 1.0, cy - 0.12, 2.0, 0.6, sub, size=11, color="ghost", align="c", check=False)
