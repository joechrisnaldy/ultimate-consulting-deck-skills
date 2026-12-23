"""Drawing primitives: text, shapes, lines, bullets and pictures. Every colour is a theme role name."""
import math
import zipfile
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx.enum.dml import MSO_FILL
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

from ucd.draw import measure
from ucd.draw.report import BuildWarning
from ucd.draw.theme import TEXT_CONTRAST_FLOOR, contrast

ALIGN = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}
ANCH = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}
FIT_SLACK_IN = 0.06
SNIPPET_CHARS = 50
TEXT_ROLES = ("inverse", "structure", "text")


def text_role(deck, fill, color=None):
    """Role for text on a fill: an explicit role that reads on it, otherwise what the theme picks."""
    if fill is None:
        return color or "text"

    def reads(role):
        return contrast(deck.theme.hex(role), deck.theme.hex(fill)) >= TEXT_CONTRAST_FLOOR
    if color is not None and reads(color):
        return color
    picked = deck.theme.text_on(fill)
    if reads(picked):
        return picked
    return max(TEXT_ROLES, key=lambda r: contrast(deck.theme.hex(r), deck.theme.hex(fill)))


def _set_run(deck, r, size, bold, role, italic):
    font = deck.theme.font
    r.font.name = font
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.italic = italic
    r.font.color.rgb = deck.theme.rgb(role)
    rpr = r._r.get_or_add_rPr()
    for tag in ("a:latin", "a:ea", "a:cs"):
        element = rpr.find(qn(tag))
        if element is None:
            element = etree.SubElement(rpr, qn(tag))
        element.set("typeface", font)


def _strip_style(shape):
    """Detach the inherited style element so no viewer adds an unwanted effect to the shape."""
    style = shape._element.find(qn("p:style"))
    if style is not None:
        shape._element.remove(style)


def _run_text(text):
    return measure.run_text(text)


def _norm(content):
    """A string, a list of strings or a list of run lists becomes paragraphs of (text, options) runs.
    In a string, CR, CRLF, vertical tab and form feed also start a paragraph."""
    if isinstance(content, str):
        content = measure.paragraph_text(content).split("\n")
    return [[(_run_text(p), {})] if isinstance(p, str) else [(_run_text(t), o) for t, o in p] for p in content]


def slide_no(deck, slide):
    """Number of the given slide in the deck, counting from 1."""
    return deck.prs.slides.index(slide) + 1


def report_glyphs(deck, text, label="", number=None):
    """Add one missing_glyph warning for the slide, the first time its text holds a glyph the fonts lack.
    number is the slide's number; without it the newest slide is assumed."""
    missing = measure.missing_glyphs(text)
    number = deck.idx() if number is None else number
    if missing and not any(w.kind == "missing_glyph" and w.slide_no == number for w in deck.report.warnings):
        deck.report.add(BuildWarning("missing_glyph", number, label, "".join(sorted(missing)), None))


def _wide_word(text, width_in, size, bold):
    limit = width_in * 72.0 + measure.TOLERANCE_PT
    return next((w for w in measure.words(text) if measure.width_pt(w, size, bold) > limit), None)


def _check_fit(deck, content, w, h, size, bold, spacing, space_after, label="", number=None):
    number = deck.idx() if number is None else number
    total, wide, texts = 0.0, None, []
    for runs in _norm(content):
        text = "".join(t for t, _ in runs)
        texts.append(text)
        sz = max([o.get("size", size) for _, o in runs] or [size])
        b = any(o.get("bold", bold) for _, o in runs)
        total += measure.height_in(text, w, sz, b, spacing or 1.0) + (space_after or 0) / 72
        wide = wide or _wide_word(text, w, sz, b)
    snippet = texts[0][:SNIPPET_CHARS] if texts else ""
    if total > 0 and total > h + FIT_SLACK_IN:
        cut = max(1, math.ceil((total - max(h, 0.0)) / total * 100))
        deck.report.add(BuildWarning("fit", number, label, snippet, cut))
    if wide:
        deck.report.add(BuildWarning("word_too_wide", number, label, wide, None))
    report_glyphs(deck, " ".join(texts), label, number)


def _fill_paragraphs(deck, tf, content, size, bold, role, italic, align, spacing, space_after):
    for i, runs in enumerate(_norm(content)):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = ALIGN[align]
        if spacing:
            p.line_spacing = spacing
        if space_after is not None:
            p.space_after = Pt(space_after)
        for txt, o in runs:
            r = p.add_run()
            r.text = txt
            _set_run(deck, r, o.get("size", size), o.get("bold", bold), o.get("color", role), o.get("italic", italic))


def tb(deck, slide, x, y, w, h, content, size=12, bold=False, color=None, align="l", anchor="t",
       wrap=True, italic=False, spacing=None, space_after=None, rot=None, check=True):
    """Text frame with no inner margins, placed in inches; reports text that will not fit.

    Accepted content: a string, where each line becomes a paragraph; a list of strings, one per paragraph;
    or a list of paragraphs given as (text, options) pairs, where options may set size, bold, color or italic."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = wrap
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = ANCH[anchor]
    for margin in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, margin, 0)
    _fill_paragraphs(deck, tf, content, size, bold, color or "text", italic, align, spacing, space_after)
    if rot is not None:
        box.rotation = rot
    if check and wrap:
        _check_fit(deck, content, w, h, size, bold, spacing, space_after, number=slide_no(deck, slide))
    return box


def rect(deck, slide, x, y, w, h, fill=None, line=None, lw=0.75, dash=None, shape=MSO_SHAPE.RECTANGLE):
    """Shape with an optional fill role and outline role; None means no fill or no outline."""
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    _strip_style(s)
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = deck.theme.rgb(fill)
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = deck.theme.rgb(line)
        s.line.width = Pt(lw)
        if dash:
            s.line.dash_style = dash
    s.text_frame.word_wrap = True
    return s


def _fill_role(deck, s):
    """Role whose colour the shape is filled with, or None for an unfilled shape."""
    if s.fill.type != MSO_FILL.SOLID:
        return None
    return next((r for r in deck.theme.roles if deck.theme.rgb(r) == s.fill.fore_color.rgb), None)


def shape_text(deck, s, content, size=12, bold=False, color=None, align="c", anchor="m", italic=False,
               spacing=None, space_after=None, ml=0.08, mt=0.04, check=True, on=None):
    """Put text in a shape. on names the fill role the text sits on, which decides a readable colour."""
    tf = s.text_frame
    on = on or _fill_role(deck, s)
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = ANCH[anchor]
    tf.margin_left = tf.margin_right = Inches(ml)
    tf.margin_top = tf.margin_bottom = Inches(mt)
    _fill_paragraphs(deck, tf, content, size, bold, text_role(deck, on, color), italic, align, spacing, space_after)
    if check:
        w = Emu(s.width).inches - 2 * ml
        h = Emu(s.height).inches - 2 * mt
        _check_fit(deck, content, w, h, size, bold, spacing, space_after, label="shape:",
                   number=slide_no(deck, s.part.slide))


def line(deck, slide, x1, y1, x2, y2, color=None, w=0.5, dash=None):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    _strip_style(c)
    c.line.color.rgb = deck.theme.rgb(color or "text")
    c.line.width = Pt(w)
    if dash:
        c.line.dash_style = dash
    return c


def arrow(deck, slide, x1, y1, x2, y2, color=None, w=1.0, dash=None):
    c = line(deck, slide, x1, y1, x2, y2, color=color or "muted", w=w, dash=dash)
    tail = etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    return c


def _bullet(deck, p, char="•", marl=0.17, color=None):
    ppr = p._p.get_or_add_pPr()
    ppr.set("marL", str(int(Inches(marl))))
    ppr.set("indent", str(-int(Inches(marl))))
    if color is not None:
        srgb = etree.SubElement(etree.SubElement(ppr, qn("a:buClr")), qn("a:srgbClr"))
        srgb.set("val", str(deck.theme.rgb(color)))
    etree.SubElement(ppr, qn("a:buFont")).set("typeface", deck.theme.font)
    etree.SubElement(ppr, qn("a:buChar")).set("char", char)


def bullets(deck, slide, x, y, w, h, items, size=12, gap=6, color=None, spacing=None, char="•",
            bucolor=None, marl=0.17):
    """Add a hanging-indent list in one text frame; items follow the same forms as tb content.
    Pass another char for a different marker, such as a dash on nested points."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    for margin in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, margin, 0)
    role = color or "text"
    for i, runs in enumerate(_norm(items)):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        p.space_after = Pt(gap)
        if spacing:
            p.line_spacing = spacing
        for txt, o in runs:
            r = p.add_run()
            r.text = txt
            _set_run(deck, r, o.get("size", size), o.get("bold", False), o.get("color", role), o.get("italic", False))
        _bullet(deck, p, char=char, color=bucolor, marl=marl)
    _check_fit(deck, items, w - marl, h, size, False, spacing, gap, label="bullets:", number=slide_no(deck, slide))
    return box


def pic(deck, slide, path, x, y, w=None, h=None):
    """Place an image file; give width, height or both."""
    kw = {}
    if w:
        kw["width"] = Inches(w)
    if h:
        kw["height"] = Inches(h)
    return slide.shapes.add_picture(str(path), Inches(x), Inches(y), **kw)


def fit_pic(deck, slide, path, cx, cy, max_w, max_h):
    """Place an image centred on (cx, cy), as large as fits in max_w x max_h without distortion."""
    with Image.open(path) as im:
        aspect = im.size[0] / im.size[1]
    w = max_w
    h = w / aspect
    if h > max_h:
        h = max_h
        w = h * aspect
    return pic(deck, slide, path, cx - w / 2, cy - h / 2, w=w, h=h), w, h


def crop_fill(deck, src, dst_name, aspect):
    """Trim an image around its centre to the width/height ratio aspect and save it under the
    deck cache folder; the file name is reduced to its last component so nothing escapes the cache."""
    deck.cache_dir.mkdir(parents=True, exist_ok=True)
    dst = deck.cache_dir / Path(dst_name).name
    with Image.open(src) as source:
        im = source.convert("RGB")
    width, height = im.size
    if width / height > aspect:
        new_w = int(height * aspect)
        im = im.crop(((width - new_w) // 2, 0, (width - new_w) // 2 + new_w, height))
    else:
        new_h = int(width / aspect)
        im = im.crop((0, (height - new_h) // 2, width, (height - new_h) // 2 + new_h))
    im.save(dst, quality=92)
    return dst


def extract_media(pptx_path, outdir):
    """Unpack the embedded pictures of a .pptx file into outdir; returns the paths written."""
    out_dir = Path(outdir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written, taken = [], set()
    with zipfile.ZipFile(pptx_path) as z:
        for name in z.namelist():
            base = Path(name).name
            if not name.startswith("ppt/media/") or name.endswith("/") or base in ("", ".", ".."):
                continue
            target, n = out_dir / base, 1
            while target.name.casefold() in taken:  # names differing only in case are one file on macOS
                target = out_dir / ("%s-%d%s" % (Path(base).stem, n, Path(base).suffix))
                n += 1
            target.write_bytes(z.read(name))
            taken.add(target.name.casefold())
            written.append(target)
    return written


def icon(deck, slide, x, y, size, name, role=None):
    """Place a bundled icon painted in a theme role (default structure)."""
    from ucd.draw import icons
    return pic(deck, slide, icons.tinted(deck, name, role or "structure"), x, y, w=size, h=size)


def icon_circle(deck, slide, cx, cy, d, icon_name, fill=None, role=None, scale=0.52):
    """Filled circle with a line icon centred in it; the role defaults to a readable one on the fill."""
    fill = fill or "structure"
    rect(deck, slide, cx - d / 2, cy - d / 2, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    s = d * scale
    return icon(deck, slide, cx - s / 2, cy - s / 2, s, icon_name, role=role or deck.theme.text_on(fill))


def chip(deck, slide, cx, cy, text, d=0.36, fill=None, tcolor=None, size=13):
    """Draw a small filled circle holding one bold character, centred on (cx, cy)."""
    fill = fill or "highlight"
    c = rect(deck, slide, cx - d / 2, cy - d / 2, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    shape_text(deck, c, [[(text, {})]], size=size, bold=True, color=tcolor, on=fill, ml=0.0, mt=0.0, check=False)
    return c
