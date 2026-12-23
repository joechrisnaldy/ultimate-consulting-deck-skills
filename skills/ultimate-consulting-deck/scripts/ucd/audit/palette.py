"""Palette audit on the saved deck: colours come from the theme's roles (C-01), and text reads on its fill (C-02).

C-01 reads every colour a slide or one of its charts writes, as a fill, a line or a text colour: an RGB colour must
be the colour of one of the theme's roles, and a colour written any other way (a scheme, system or preset colour)
names none. Each colour is reported once per slide.

C-02 fails a text run whose contrast with its fill is under TEXT_CONTRAST_FLOOR. The fill is the run's own shape
fill, or for a shape with no fill of its own, such as a text box, the fill of the topmost filled shape under the box's
centre. Text on the bare slide background is out of scope, and so are chart data labels: a chart that writes a label on
a bar picks the text role that reads on it. A run that sets no colour of its own is not read.

The theme is the one the spec names in meta.theme, else DEFAULT_THEME; build.py hands the hooks a spec naming the
theme it drew with.
"""
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.oxml.ns import qn

from ucd.audit.layout import Page, Placed, fill_hex, pages, placed, run_hex, snippet
from ucd.checks.core import Finding
from ucd.compile.compiler import BuildResult
from ucd.draw.theme import TEXT_CONTRAST_FLOOR, Theme, contrast, load_theme
from ucd.spec.load import Spec

DEFAULT_THEME = "jc"  # build.py's theme when the spec names none
COLOUR_TAGS = ("srgbClr", "schemeClr", "sysClr", "prstClr", "scrgbClr", "hslClr")
TEXT_PARENTS = ("rPr", "defRPr", "endParaRPr", "buClr")
SHAPE_TAGS = ("sp", "cxnSp", "pic", "graphicFrame", "grpSp")
C01_FIX = "Draw the shape with a theme role, such as structure, highlight or text, in place of this colour."
C02_FIX = "Draw the text in text_on of its fill, or put it on a fill it reads on."


def theme_for(spec: Spec) -> Theme:
    meta = spec.deck.get("meta")
    name = meta.get("theme", DEFAULT_THEME) if isinstance(meta, Mapping) else DEFAULT_THEME
    return load_theme(name)


def _use(element: Any) -> tuple[str, str]:
    """(how the colour is used, the name of the shape it belongs to) for one colour element; a chart's colours belong
    to the chart."""
    use, tag = None, ""
    for parent in element.iterancestors():
        tag = parent.tag.rsplit("}", 1)[-1]
        if use is None and tag in TEXT_PARENTS:
            use = "text"
        elif use is None and tag == "ln":
            use = "line"
        if tag in SHAPE_TAGS:
            names = parent.xpath("./*/p:cNvPr/@name")
            return use or "fill", str(names[0]) if names else tag
    return use or "fill", "a chart" if tag == "chartSpace" else "the slide"


def _colours(page: Page) -> Iterator[Any]:
    """Every colour element of the slide, then of each of its charts."""
    elements = [page.slide._element] + [item.shape.chart._chartSpace for item in placed(page.slide.shapes)
                                        if getattr(item.shape, "has_chart", False)]
    for element in elements:
        for tag in COLOUR_TAGS:
            yield from element.iter(qn("a:" + tag))


def _off_palette(page: Page, roles: frozenset[str]) -> Iterator[Finding]:
    seen = set()
    for element in _colours(page):
        tag = element.tag.rsplit("}", 1)[-1]
        value = str(element.get("val") or "")
        colour = value.upper() if tag == "srgbClr" else ("%s %s" % (tag, value)).strip()
        if (tag == "srgbClr" and colour in roles) or colour in seen:
            continue
        seen.add(colour)
        use, where = _use(element)
        yield Finding(rule="C-01", level="fail", slide=page.name, pointer=page.pointer,
                      message="the %s colour %s of %s is not one of the theme's roles" % (use, colour, where),
                      fix=C01_FIX)


def _under(items: list[Placed], k: int) -> str | None:
    """The fill of the topmost filled shape below items[k] that holds its centre."""
    left, top, right, bottom = items[k].box
    x, y = (left + right) / 2, (top + bottom) / 2
    for item in reversed(items[:k]):
        fill = fill_hex(item.shape)
        if fill is not None and item.box[0] <= x <= item.box[2] and item.box[1] <= y <= item.box[3]:
            return fill
    return None


def _unreadable(page: Page) -> Iterator[Finding]:
    items = placed(page.slide.shapes)
    for k, item in enumerate(items):
        if not item.shape.has_text_frame:
            continue
        fill = fill_hex(item.shape) or _under(items, k)
        if fill is None:
            continue
        runs = [run for paragraph in item.shape.text_frame.paragraphs for run in paragraph.runs if run.text.strip()]
        low = sorted({colour for colour in (run_hex(run) for run in runs)
                      if colour is not None and contrast(colour, fill) < TEXT_CONTRAST_FLOOR})
        for colour in low:
            yield Finding(rule="C-02", level="fail", slide=page.name, pointer=page.pointer,
                          message="the text \"%s\" in %s on %s has a contrast of %.2f, under %.1f"
                          % (snippet(item.shape.text_frame.text), colour, fill, contrast(colour, fill),
                             TEXT_CONTRAST_FLOOR), fix=C02_FIX)


def audit(pptx: Path, spec: Spec, result: BuildResult) -> tuple[Finding, ...]:
    theme = theme_for(spec)
    roles = frozenset(theme.hex(role).lstrip("#").upper() for role in theme.roles)
    found: list[Finding] = []
    for page in pages(Presentation(str(pptx)), spec, result):
        found += _off_palette(page, roles)
        found += _unreadable(page)
    return tuple(found)
