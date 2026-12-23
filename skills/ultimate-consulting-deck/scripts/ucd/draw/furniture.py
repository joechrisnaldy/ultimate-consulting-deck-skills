"""Page furniture and small components: chrome, titles, panel headers, pills, label boxes and bands."""
from pptx.enum.dml import MSO_LINE_DASH_STYLE as DASH
from pptx.enum.shapes import MSO_SHAPE

from ucd.draw import measure
from ucd.draw.geometry import CW, XL, XR
from ucd.draw.primitives import (_norm, icon, icon_circle, line, rect, report_glyphs, shape_text, slide_no, tb,
                                  text_role)
from ucd.draw.report import BuildWarning

TITLE_SIZE = 25
MAX_TITLE_LINES = 2


def chrome(deck, s, tracker=None, source=None, footnote=None, page_no=None, top_rule=True):
    """Add the repeating page furniture: rules, optional tracker, notes, footer and a numbered corner."""
    if tracker:
        tb(deck, s, 8.34, 0.11, 4.38, 0.2, tracker, size=8, color="muted", align="r", check=False)
    if top_rule:
        line(deck, s, XL, 1.29, XR, 1.29, color="text", w=0.5)
    line(deck, s, XL, 7.06, XR, 7.06, color="text", w=0.5)
    if footnote:
        tb(deck, s, XL, 6.83, 11.0, 0.18, footnote, size=8, color="muted", check=False)
    if source:
        tb(deck, s, XL, 7.11, 8.6, 0.2, source, size=8, color="muted", check=False)
    tb(deck, s, 9.62, 7.11, 2.65, 0.2, deck.footer, size=9, color="text", align="r", check=False)
    if page_no is not None:
        tb(deck, s, 12.37, 7.11, 0.36, 0.2, str(page_no), size=9, color="text", align="r", check=False)
    parts = [content for content in (tracker, footnote, source, deck.footer) if content]
    texts = [t for content in parts for runs in _norm(content) for t, _ in runs]
    report_glyphs(deck, " ".join(texts), number=slide_no(deck, s))


def title(deck, s, content, color=None):
    """Headline in bold 25 pt across the content width; more than two lines in all goes to the report."""
    paragraphs = _norm(content)
    texts = ["".join(t for t, _ in runs) for runs in paragraphs]
    number = slide_no(deck, s)
    if sum(measure.line_count(text, CW, TITLE_SIZE, True) for text in texts) > MAX_TITLE_LINES:
        deck.report.add(BuildWarning("title_lines", number, "", " ".join(texts)[:60], None))
    report_glyphs(deck, " ".join(texts), number=number)
    tb(deck, s, XL, 0.39, CW, 0.8, paragraphs, size=TITLE_SIZE, bold=True, color=color, check=False)


def prefix_title(deck, s, prefix, rest):
    """Title with a highlighted lead-in, such as a section name, before the message."""
    title(deck, s, [[(prefix, {"color": "highlight"}), (rest, {"color": "text"})]])


def content_slide(deck, title_text, tracker=None, source=None, footnote=None, prefix=None, page_no=None):
    """Open a slide, set its headline and add the furniture; unnumbered calls use the slide's own count."""
    s = deck.new_slide()
    if prefix:
        prefix_title(deck, s, prefix, title_text)
    else:
        title(deck, s, title_text)
    chrome(deck, s, tracker=tracker, source=source, footnote=footnote,
           page_no=deck.idx() if page_no is None else page_no)
    return s


def panel_header(deck, s, x, y, w, text, size=14, color=None, rule=True, icon_name=None, icon_fill=None):
    """Section heading above a panel: bold text, a rule beneath it, and an optional icon disc at the left."""
    if icon_name:
        icon_circle(deck, s, x + 0.19, y + 0.15, 0.38, icon_name, fill=icon_fill)
        tb(deck, s, x + 0.5, y, w - 0.5, 0.3, text, size=size, bold=True, color=color, anchor="m")
    else:
        tb(deck, s, x, y, w, 0.3, text, size=size, bold=True, color=color, anchor="m")
    if rule:
        line(deck, s, x, y + 0.38, x + w, y + 0.38, color="text", w=0.5)


def chart_sub(deck, s, x, y, w, name, unit):
    """Two-tone caption above a chart: a strong series name followed by a quiet unit."""
    tb(deck, s, x, y, w, 0.25, [[(name, {"bold": True}), ("  " + unit, {"color": "muted"})]], size=11)


def vdivider(deck, s, x, y1=1.7, y2=6.55):
    """Draw a round-dotted vertical line in the muted role, to separate side-by-side panels."""
    line(deck, s, x, y1, x, y2, color="muted", w=0.75, dash=DASH.ROUND_DOT)


def pill(deck, s, x, y, w, h, text, fill, size=10.5, color=None, outline=None):
    """Fully rounded capsule holding a short label, filled with a theme role."""
    p = rect(deck, s, x, y, w, h, fill=fill, line=outline, lw=0.75, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    p.adjustments[0] = 0.5
    shape_text(deck, p, text, size=size, bold=True, color=color, on=fill, ml=0.02, mt=0)
    return p


def label_box(deck, s, x, y, w, h, text, fill=None, size=11.5, align="l"):
    """Solid block carrying one bold caption, used for row headers and lane names."""
    fill = fill or "structure"
    b = rect(deck, s, x, y, w, h, fill=fill)
    shape_text(deck, b, text, size=size, bold=True, align=align, ml=0.14, on=fill)
    return b


def band(deck, s, y, h, text, fill=None, color=None, size=13.5, icon_name=None, x=XL, w=CW):
    """Wide strip for the slide's key message, with an optional icon; it takes the highlight fill unless told otherwise."""
    fill = fill or "highlight"
    role = text_role(deck, fill, color)
    b = rect(deck, s, x, y, w, h, fill=fill)
    if icon_name:
        icon(deck, s, x + 0.24, y + (h - 0.42) / 2, 0.42, icon_name, role=role)
        tb(deck, s, x + 0.89, y, w - 1.1, h, text, size=size, color=role, anchor="m", spacing=1.05)
    else:
        tb(deck, s, x + 0.24, y, w - 0.48, h, text, size=size, color=role, anchor="m", spacing=1.05)
    return b
