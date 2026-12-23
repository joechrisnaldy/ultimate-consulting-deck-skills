"""Layout audit on the saved deck, and the reading of slides and shapes the other audits share.

L-FIT fails text that needs more height than its frame gives, measured as the drawing functions measure it, and two
text shapes whose lines of text overlap. On a slide whose allow_fit gives a reason the first does not apply, and the
second reads only the lines inside each text's own box: the lines a text runs past it are the overflow allow_fit
accepts. Neither applies to a frame that does not wrap, such as a divider's large numeral, whose one line is sized by
hand. L-OFF fails a shape that runs
off the slide. L-LOW fails content that reaches below LOWEST_Y on a slide with page furniture: the footnote line, and
the bottom rule, source line, footer and page number in the boxes the chrome draws them in (FURNITURE_BOXES), are not
content; any other shape there is, even one wholly under the bottom rule. L-HALF warns when the shapes on a content
slide cover less than HALF_SHARE of its body box, or of a panel of a slotted layout, whether or not the spec fills it;
OWN_SHARE gives the components that have a limit of their own.

pages() reads the saved deck slide by slide, beside its planned entry, its ledger and the slide id and JSON pointer
its findings carry; placed() lists a slide's shapes, groups opened, each with its box in inches on the slide.
"""
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.enum.dml import MSO_COLOR_TYPE, MSO_FILL
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu

from ucd.checks.core import Finding
from ucd.compile.chrome import FOOTNOTE_BOTTOM, FOOTNOTE_W, FOOTNOTE_X
from ucd.compile.compiler import BuildResult, Planned, describe, plan
from ucd.compile.layouts import LAYOUTS
from ucd.compile.nav import BARE
from ucd.components.base import Ledger
from ucd.draw import measure
from ucd.draw.geometry import BODY, XL, XR, Box
from ucd.draw.primitives import FIT_SLACK_IN
from ucd.spec.load import Spec

NEAR = 0.01  # inches an edge may pass another before it counts
ROUNDING_IN = 1e-6  # a frame's height is its bottom less its top, which floats may leave a hair under the height drawn
LOWEST_Y = 6.8  # content stops above this line
FOOTER_TOP = 7.06  # furniture.chrome's bottom rule
FOOTER_TEXT_TOP, FOOTER_TEXT_H = 7.11, 0.2
# left, top, right, bottom in inches of what furniture.chrome, and draw.nav.divider after it, draw on and under the
# bottom rule: the rule, the source line, the footer and the page number
FURNITURE_BOXES = (
    (XL, FOOTER_TOP, XR, FOOTER_TOP),
    (XL, FOOTER_TEXT_TOP, XL + 8.6, FOOTER_TEXT_TOP + FOOTER_TEXT_H),
    (9.62, FOOTER_TEXT_TOP, 9.62 + 2.65, FOOTER_TEXT_TOP + FOOTER_TEXT_H),
    (12.37, FOOTER_TEXT_TOP, 12.37 + 0.36, FOOTER_TEXT_TOP + FOOTER_TEXT_H),
)
HALF_SHARE = 0.55
# for mitigation levers: no shape fills the space beside a chip or between two measures, so three levers with three
# short measures each cover about a third of the body, and with one each about a fifth
LEVERS_SHARE = 0.3
# a slope chart always takes the full height of its box, and has only thin lines between its two rules
OWN_SHARE = {"mitigation_levers": LEVERS_SHARE, "slope": 0.0}
DEFAULT_PT = 18.0  # the size PowerPoint gives a run that sets none
SNIPPET = 60  # characters of a shape's text a finding quotes
IDENTITY = (1.0, 0.0, 1.0, 0.0)  # x' = ax * x + bx, y' = ay * y + by, in EMU


@dataclass(frozen=True)
class Page:
    """One slide of the saved deck: its 1-based number, the pptx slide, its planned entry (None past the plan), its
    ledger, and the slide id and JSON pointer its findings carry (a navigation slide is named as describe() names
    it, with no pointer)."""
    number: int
    slide: Any
    entry: Planned | None
    ledger: Ledger
    name: str
    pointer: str


@dataclass(frozen=True)
class Placed:
    """A shape and its box on the slide in inches: left, top, right, bottom."""
    shape: Any
    box: tuple[float, float, float, float]


def pages(prs: Any, spec: Spec, result: BuildResult) -> Iterator[Page]:
    planned = plan(spec)
    index = {id(slide): k for k, slide in enumerate(spec.slides)}
    for number, slide in enumerate(prs.slides, start=1):
        entry = planned[number - 1] if number <= len(planned) else None
        ledger = result.ledgers[number - 1] if number <= len(result.ledgers) else Ledger()
        if entry is not None and entry.slide is not None:
            name, pointer = str(entry.slide.get("id")), "/slides/%d" % index[id(entry.slide)]
        else:
            name, pointer = describe(spec, number), ""
        yield Page(number, slide, entry, ledger, name, pointer)


def _group_map(group: Any, outer: tuple) -> tuple:
    """The map from a group's child coordinates to the slide's, given the map that places the group itself."""
    xfrm = group._element.find(qn("p:grpSpPr") + "/" + qn("a:xfrm"))
    parts = [xfrm.find(qn("a:" + tag)) if xfrm is not None else None for tag in ("off", "ext", "chOff", "chExt")]
    if any(part is None for part in parts):
        return outer
    off, ext, ch_off, ch_ext = parts
    scale_x = int(ext.get("cx")) / int(ch_ext.get("cx")) if int(ch_ext.get("cx")) else 1.0
    scale_y = int(ext.get("cy")) / int(ch_ext.get("cy")) if int(ch_ext.get("cy")) else 1.0
    ax, bx, ay, by = outer
    inner = (scale_x, int(off.get("x")) - int(ch_off.get("x")) * scale_x,
             scale_y, int(off.get("y")) - int(ch_off.get("y")) * scale_y)
    return ax * inner[0], ax * inner[1] + bx, ay * inner[2], ay * inner[3] + by


def placed(shapes: Any, where: tuple = IDENTITY) -> list[Placed]:
    """Every shape in z-order, each group opened into its shapes, with its box on the slide in inches."""
    found = []
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            found += placed(shape.shapes, _group_map(shape, where))
            continue
        if shape.left is None or shape.top is None or shape.width is None or shape.height is None:
            continue  # a placeholder that inherits its place from the layout
        ax, bx, ay, by = where
        left, top = ax * shape.left + bx, ay * shape.top + by
        box = (left, top, left + ax * shape.width, top + ay * shape.height)
        found.append(Placed(shape, tuple(Emu(int(round(v))).inches for v in box)))
    return found


def fill_hex(shape: Any) -> str | None:
    """The shape's solid fill as RRGGBB, or None: no fill, a fill of another kind, or no fill at all (a picture)."""
    try:
        fill = shape.fill
        if fill.type != MSO_FILL.SOLID or fill.fore_color.type != MSO_COLOR_TYPE.RGB:
            return None
        return str(fill.fore_color.rgb)
    except (AttributeError, TypeError):
        return None


def run_hex(run: Any) -> str | None:
    """The run's own colour as RRGGBB, or None when it sets no RGB colour."""
    color = run.font.color
    return str(color.rgb) if color.type == MSO_COLOR_TYPE.RGB else None


def inside(inner: Sequence[float], outer: Sequence[float]) -> bool:
    return (outer[0] - NEAR <= inner[0] and outer[1] - NEAR <= inner[1] and inner[2] <= outer[2] + NEAR
            and inner[3] <= outer[3] + NEAR)


def overlap(one: Sequence[float], other: Sequence[float]) -> bool:
    return (one[0] + NEAR < other[2] and other[0] + NEAR < one[2] and one[1] + NEAR < other[3]
            and other[1] + NEAR < one[3])


def text_of(shape: Any) -> str:
    return shape.text_frame.text if shape.has_text_frame else ""


def snippet(text: str) -> str:
    return " ".join(text.split())[:SNIPPET]


def allowed_fit(page: Page) -> bool:
    """True when the slide's allow_fit gives a reason, as the compiler's fit rule reads it."""
    slide = page.entry.slide if page.entry is not None else None
    allow = slide.get("allow_fit") if slide is not None else None
    return isinstance(allow, Mapping) and isinstance(allow.get("reason"), str) and bool(allow["reason"].strip())


def _wraps(frame: Any) -> bool:
    return frame.word_wrap is not False


def _paragraph_lines(paragraph: Any, width: float, wrap: bool) -> tuple[list[str], float, bool, float, float, float]:
    """(lines, size in pt, bold, line spacing, space after in inches, left indent in inches) of one paragraph, read
    as the drawing functions measure it: the largest run's size and bold when any run is bold."""
    sizes = [run.font.size.pt for run in paragraph.runs if run.font.size is not None]
    size = max(sizes) if sizes else DEFAULT_PT
    bold = any(run.font.bold for run in paragraph.runs)
    spacing = paragraph.line_spacing if isinstance(paragraph.line_spacing, float) else 1.0
    after = paragraph.space_after.pt / 72 if paragraph.space_after is not None else 0.0
    indent = Emu(int(paragraph._p.pPr.get("marL", "0"))).inches if paragraph._p.pPr is not None else 0.0
    text = paragraph.text
    lines = measure.wrap_lines(text, width - indent, size, bold) if wrap else text.split("\v")
    return lines or [""], size, bold, spacing, after, indent


def _frame(item: Placed) -> tuple[float, float, float, float]:
    """The text area of a shape's frame: left, top, width, height in inches, its insets taken off."""
    frame = item.shape.text_frame
    left, top, right, bottom = item.box
    insets = [Emu(value).inches for value in (frame.margin_left, frame.margin_top, frame.margin_right,
                                              frame.margin_bottom)]
    return left + insets[0], top + insets[1], right - left - insets[0] - insets[2], bottom - top - insets[1] - insets[3]


def _needed(item: Placed) -> float:
    _, _, width, _ = _frame(item)
    total = 0.0
    for paragraph in item.shape.text_frame.paragraphs:
        lines, size, _, spacing, after, _ = _paragraph_lines(paragraph, width, True)
        total += len(lines) * size * measure.LINE * spacing / 72 + after
    return total


def _ink(item: Placed) -> list[tuple[float, float, float, float]]:
    """A box for each line of text in the frame, as wide as the line and one em high, placed by the frame's anchor
    and each paragraph's alignment."""
    frame = item.shape.text_frame
    left, top, width, height = _frame(item)
    rows, total = [], 0.0
    for paragraph in frame.paragraphs:
        lines, size, bold, spacing, after, indent = _paragraph_lines(paragraph, width, _wraps(frame))
        step = size * measure.LINE * spacing / 72
        for line in lines:
            rows.append((total, step, size, measure.width_pt(line, size, bold) / 72, paragraph.alignment, indent))
            total += step
        total += after
    anchor = frame.vertical_anchor
    shift = (height - total) / 2 if anchor == MSO_ANCHOR.MIDDLE else height - total if anchor == MSO_ANCHOR.BOTTOM \
        else 0.0
    boxes = []
    for y, step, size, line_w, align, indent in rows:
        if line_w <= 0:
            continue
        x = left + (width - line_w) / 2 if align == PP_ALIGN.CENTER else left + width - line_w \
            if align == PP_ALIGN.RIGHT else left + indent
        em = size / 72
        y0 = top + shift + y + (step - em) / 2
        boxes.append((x, y0, x + line_w, y0 + em))
    return boxes


def _finding(rule: str, level: str, page: Page, message: str, fix: str) -> Finding:
    return Finding(rule=rule, level=level, slide=page.name, pointer=page.pointer, message=message, fix=fix)


def _within(lines: list[tuple[float, float, float, float]],
            box: tuple[float, float, float, float]) -> list[tuple[float, float, float, float]]:
    """The parts of the line boxes that lie inside box."""
    left, top, right, bottom = box
    clipped = [(max(x0, left), max(y0, top), min(x1, right), min(y1, bottom)) for x0, y0, x1, y1 in lines]
    return [line for line in clipped if line[0] < line[2] and line[1] < line[3]]


def _fits(page: Page, items: list[Placed], allowed: bool) -> Iterator[Finding]:
    """Text that needs more height than its frame gives, and two texts whose lines overlap. When allowed, as on a
    slide whose allow_fit gives a reason, the first does not apply and the lines a text runs past its own box, the
    overflow allow_fit accepts, are left out of the second."""
    texts = [item for item in items if item.shape.has_text_frame and text_of(item.shape).strip()]
    for item in texts:
        if allowed or not _wraps(item.shape.text_frame):
            continue
        needed, room = _needed(item), _frame(item)[3]
        if needed > room + FIT_SLACK_IN + ROUNDING_IN:
            yield _finding("L-FIT", "fail", page, "the text \"%s\" needs %.2f in but its frame gives %.2f in"
                           % (snippet(text_of(item.shape)), needed, room),
                           "Shorten the text or give it a larger box, or give the slide allow_fit with a reason.")
    inks = [(item, _within(_ink(item), item.box) if allowed else _ink(item)) for item in texts
            if _wraps(item.shape.text_frame)]
    for k, (item, lines) in enumerate(inks):
        for other, other_lines in inks[k + 1:]:
            if any(overlap(one, two) for one in lines for two in other_lines):
                yield _finding("L-FIT", "fail", page, "the text \"%s\" runs into the text \"%s\""
                               % (snippet(text_of(other.shape)), snippet(text_of(item.shape))),
                               "Move one of the two texts or shorten it so their lines no longer overlap.")


def _edges(page: Page, items: list[Placed], width: float, height: float) -> Iterator[Finding]:
    for item in items:
        left, top, right, bottom = item.box
        if left < -NEAR or top < -NEAR or right > width + NEAR or bottom > height + NEAR:
            yield _finding("L-OFF", "fail", page, "%s at %.2f, %.2f to %.2f, %.2f in runs off the %.2f by %.2f in "
                           "slide" % (_label(item.shape), left, top, right, bottom, width, height),
                           "Move or resize the shape so it sits on the slide.")


def footnote_line(item: Placed) -> bool:
    """True for the footnote line chrome writes: its left edge, width and bottom edge, whatever its height."""
    left, _, right, bottom = item.box
    return (abs(left - FOOTNOTE_X) <= NEAR and abs(right - left - FOOTNOTE_W) <= NEAR
            and abs(bottom - FOOTNOTE_BOTTOM) <= NEAR)


def furniture(item: Placed) -> bool:
    """The footnote line, or the bottom rule, source line, footer or page number in the box the chrome draws it in."""
    return footnote_line(item) or any(all(abs(edge - want) <= NEAR for edge, want in zip(item.box, box))
                                      for box in FURNITURE_BOXES)


def _low(page: Page, items: list[Placed]) -> Iterator[Finding]:
    if page.entry is not None and page.entry.kind in BARE:
        return
    for item in items:
        if item.box[3] > LOWEST_Y + NEAR and not furniture(item):
            yield _finding("L-LOW", "fail", page, "%s reaches %.2f in, below the %.2f in line content stops at"
                           % (_label(item.shape), item.box[3], LOWEST_Y),
                           "Move the content up or shorten it so it ends above %.2f in." % LOWEST_Y)


def _label(shape: Any) -> str:
    text = snippet(text_of(shape))
    return "%s \"%s\"" % (shape.name, text) if text else shape.name


def _least(part: Any) -> float:
    """The share of its box that the shapes of a body, or of the part in a slot, must cover."""
    kind = part.get("kind") if isinstance(part, Mapping) else None
    return OWN_SHARE.get(kind, HALF_SHARE) if isinstance(kind, str) else HALF_SHARE


def _boxes(page: Page) -> list[tuple[str, Box, float]]:
    """(name, box, the share of it the shapes must cover) for the body box of a content slide, or for each panel of its
    slotted layout."""
    slide = page.entry.slide if page.entry is not None else None
    body = slide.get("body") if slide is not None else None
    if not isinstance(body, Mapping):
        return []
    layout = LAYOUTS.get(slide.get("layout") or "full")
    if "slots" not in body or layout is None:
        return [("the body", BODY, _least(body))]
    slots = body["slots"] if isinstance(body["slots"], Mapping) else {}
    return [("the %s panel" % name, box, _least(slots.get(name))) for name, box in layout(BODY).items()]


def _covered(rects: list[tuple[float, float, float, float]]) -> float:
    """The area the rectangles cover together, each overlap counted once."""
    xs = sorted({x for rect in rects for x in (rect[0], rect[2])})
    area = 0.0
    for x0, x1 in zip(xs, xs[1:]):
        spans = sorted((rect[1], rect[3]) for rect in rects if rect[0] <= x0 and x1 <= rect[2])
        reach, length = None, 0.0
        for y0, y1 in spans:
            if reach is None or y0 > reach:
                length += y1 - y0
                reach = y1
            elif y1 > reach:
                length += y1 - reach
                reach = y1
        area += (x1 - x0) * length
    return area


def _half(page: Page, items: list[Placed]) -> Iterator[Finding]:
    for name, box, least in _boxes(page):
        clipped = [(max(left, box.x), max(top, box.y), min(right, box.x + box.w), min(bottom, box.y + box.h))
                   for left, top, right, bottom in (item.box for item in items)]
        share = _covered([rect for rect in clipped if rect[0] < rect[2] and rect[1] < rect[3]]) / (box.w * box.h)
        if share < least:
            yield _finding("L-HALF", "warn", page, "the shapes cover %d%% of %s, under %d%%"
                           % (int(share * 100), name, round(least * 100)),
                           "Give the content a smaller slot or a layout with less empty space, or add the takeaway it "
                           "lacks, such as one more row or a band. If you keep it, name the slide in the delivery "
                           "note.")


def audit(pptx: Path, spec: Spec, result: BuildResult) -> tuple[Finding, ...]:
    prs = Presentation(str(pptx))
    width, height = Emu(prs.slide_width).inches, Emu(prs.slide_height).inches
    found: list[Finding] = []
    for page in pages(prs, spec, result):
        items = placed(page.slide.shapes)
        found += _fits(page, items, allowed_fit(page))
        found += _edges(page, items, width, height)
        found += _low(page, items)
        found += _half(page, items)
    return tuple(found)
