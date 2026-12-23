"""Navigation slides: cover, executive summary, agenda, section divider and end slide."""
from pathlib import Path

from pptx.enum.dml import MSO_LINE_DASH_STYLE as DASH

from ucd.draw import measure
from ucd.draw.furniture import chrome, content_slide
from ucd.draw.geometry import SLIDE_H, SLIDE_W, XL, XR
from ucd.draw.primitives import chip, crop_fill, line, pic, rect, shape_text, tb

BLOCK_X = XL
TITLE_PT = 44
HALF_W = 6.667
AGENDA_Y = 1.85  # the top of the first agenda row
LOWEST_Y = 6.8  # content that reaches below this line fails the layout audit


def _left_block(deck, s, title_text, subtitle, kicker=None, team=None, date=None, w=5.9):
    """Text stack on the dark left half: kicker, title, subtitle, date and team, top to bottom."""
    if kicker:
        tb(deck, s, BLOCK_X, 0.62, 6.0, 0.3, kicker, size=11, bold=True, color="highlight")
    n = measure.line_count(title_text, w, TITLE_PT, True)
    ty = 2.2 if n >= 2 else 2.6
    th = n * TITLE_PT * 1.17 * 0.95 / 72 + 0.1
    tb(deck, s, BLOCK_X, ty, w, th, title_text, size=TITLE_PT, bold=True, color="inverse", spacing=0.95)
    y = ty + th + 0.15
    if subtitle:
        sh = measure.height_in(subtitle, w - 0.3, 16, spacing=1.05) + 0.08
        tb(deck, s, BLOCK_X, y, w - 0.3, sh, subtitle, size=16, color="inverse", spacing=1.05)
        y += sh + 0.12
    if date:
        tb(deck, s, BLOCK_X, y, w, 0.3, date, size=14, color="ghost")
        y += 0.45
    if team:
        tb(deck, s, BLOCK_X, y + 0.2, w, 0.25 * len(team) + 0.2, team, size=12, color="ghost", space_after=2)


def _right_half(deck, s, photo=None, motif=None):
    """Paint the page's right side from photo when given, else from motif; with neither it stays bare."""
    if photo:
        cropped = crop_fill(deck, photo, "_half_%s.jpg" % Path(photo).stem, HALF_W / SLIDE_H)
        pic(deck, s, cropped, HALF_W, 0, w=HALF_W, h=SLIDE_H)
    elif motif:
        motif(deck, s)


def _dark_slide(deck, title_text, subtitle, kicker, team, date, photo, motif):
    s = deck.new_slide()
    rect(deck, s, 0, 0, SLIDE_W, SLIDE_H, fill="structure")
    _right_half(deck, s, photo, motif)
    _left_block(deck, s, title_text, subtitle, kicker, team, date)
    return s


def cover(deck, title_text, subtitle=None, kicker=None, team=None, date=None, photo=None, motif=None):
    """Deck opener on a full-bleed structure background: text stacked on one side, artwork on the other."""
    return _dark_slide(deck, title_text, subtitle, kicker, team, date, photo, motif)


def end_slide(deck, title_text="Thank you", subtitle=None, kicker=None, team=None, photo=None, motif=None):
    """Final page; it shares the cover's layout but never shows a date."""
    return _dark_slide(deck, title_text, subtitle, kicker, team, None, photo, motif)


def exec_summary(deck, rest, rows, source, page_no, tracker="Executive summary", prefix="Executive summary: "):
    """Stacked (label, text) rows separated by dashed rules. The final row carries the takeaway, so its
    label chip uses highlight where the others use structure."""
    s = content_slide(deck, rest, tracker=tracker, source=source, prefix=prefix, page_no=page_no)
    n = len(rows)
    y0, rh = 1.6, min(0.86, 5.16 / n)
    label_h = min(0.58, rh - 0.06)  # lower when the rows close up, so that the labels never run together
    for i, (label, text) in enumerate(rows):
        yy = y0 + i * rh
        fill = "highlight" if i == n - 1 else "structure"
        box = rect(deck, s, XL, yy + (rh - label_h) / 2, 2.05, label_h, fill=fill)
        shape_text(deck, box, label, size=12.5, bold=True, color="inverse", on=fill)
        tb(deck, s, 2.92, yy, 9.8, rh, text, size=12, anchor="m", spacing=1.05)
        if i < n - 1:
            line(deck, s, XL, yy + rh, XR, yy + rh, color="muted", w=0.5, dash=DASH.DASH)
    return s


def agenda(deck, items, page_no, current=None, label="Content"):
    """Chapter list with a numbered chip beside each entry; an entry is a plain string or a name/subline
    tuple. Give current as a position counted from 1 to spotlight one chapter and grey out the rest.
    The chip numerals come back in order."""
    s = deck.new_slide()
    tb(deck, s, XL, 1.82, 3.5, 0.6, label, size=25, bold=True)
    step, row_h = (0.96, 0.72) if any(isinstance(it, (tuple, list)) for it in items) else (0.85, 0.4)
    # a list too long for its page closes up, because the spec has no field that moves a generated slide's rows
    step = min(step, (LOWEST_Y - AGENDA_Y - row_h) / max(len(items) - 1, 1))
    numerals = []
    for i, it in enumerate(items):
        name, sub = it if isinstance(it, (tuple, list)) else (it, None)
        yy = AGENDA_Y + i * step
        lit = current is None or current == i + 1
        numerals.append(str(i + 1))
        chip(deck, s, 5.64, yy + 0.2, numerals[-1], fill="highlight" if lit else "ghost")
        tb(deck, s, 6.1, yy, 6.6, 0.4, name, size=16, bold=(current == i + 1),
           color="text" if lit else "muted", anchor="m")
        if sub:
            tb(deck, s, 6.1, yy + 0.42, 6.6, 0.3, sub, size=11, color="muted")
    chrome(deck, s, tracker=label, page_no=page_no)
    return numerals


def divider(deck, num, name, page_no, question=None, w=5.6):
    """Chapter title page whose oversized number sits on the right while the name occupies the left;
    a guiding question, if given, goes beneath the name. Returns the number as text for registration."""
    s = deck.new_slide()
    line(deck, s, XL, 1.29, XR, 1.29, color="text", w=0.5)
    tb(deck, s, XL, 1.87, w, 2.4, name, size=48, bold=True, color="text")
    numeral = str(num)
    tb(deck, s, 5.88, 1.22, 6.84, 4.51, numeral, size=413, color="text", align="r", wrap=False,
       spacing=1.0, check=False)
    if question:
        n = measure.line_count(name, w, 48, True)
        qh = max(1.0, measure.height_in(question, 4.9, 14, spacing=1.05) + 0.08)  # a case can word it at length
        tb(deck, s, XL, 1.87 + n * 48 * 1.17 / 72 + 0.35, 4.9, qh, question, size=14, color="muted", spacing=1.05)
    line(deck, s, XL, 7.06, XR, 7.06, color="text", w=0.5)
    tb(deck, s, 9.62, 7.11, 2.65, 0.2, deck.footer, size=9, color="text", align="r", check=False)
    tb(deck, s, 12.37, 7.11, 0.36, 0.2, str(page_no), size=9, color="text", align="r", check=False)
    return numeral


def big_icon_motif(name, role="secondary", size=4.6, cx=10.0, cy=3.75):
    """Return a callable that stamps a single oversized icon, tinted with a theme role, around (cx, cy)."""
    def draw(deck, s):
        from ucd.draw import icons
        pic(deck, s, icons.tinted(deck, name, role, big=True), cx - size / 2, cy - size / 2, w=size, h=size)
    return draw
