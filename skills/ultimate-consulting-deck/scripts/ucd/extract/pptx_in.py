"""PPTX inputs: the text of each slide, shape by shape, read with python-pptx.

Each shape with text gets a locator line [s<N>/<shape name>], then its text, one line per paragraph or line break.
A table gives one line per row, its cells joined by tabs. A native chart gives its title, then one line per series,
such as "Revenue: 2024 = 44.1; 2025 = 48.5". SmartArt gives the text of each of its points. The speaker notes come
last, under [s<N>/notes]. Pictures are saved as s<NN>-<K>.png. A slide gets a warning when it holds a picture, whose
text nobody read, SmartArt, whose layout is lost, or anything else that is not read. The module is not named pptx.py,
so it never stands in for python-pptx when its own folder is on sys.path."""
import io
import re
import zipfile
from pathlib import Path
from typing import Any, Iterator

from ucd.extract.pdf import PNG_MODES

NOT_READ = ("slide %d holds something that was not read, such as a 3-D chart or a drawing of a newer version; ask the "
            "user what it shows, or for the deck as a PDF, whose pages can be looked at")
PICTURES = "slide %d holds %s, saved in media/ (%s); look at each, since no script reads what a picture shows"
HIDDEN = "slide %d is hidden, so its audience never saw it; ask the user whether to keep it"
SMARTART = "slide %d holds a SmartArt drawing; its text was read, its layout was not"
MAX_UNPACKED = 500_000_000  # bytes; python-pptx holds every part of the file in memory, and a small file can unpack to
# many times its size
TOO_LARGE = ("this deck is too large to open: it unpacks to more than %d MB; ask the user for a copy without its "
             "videos and large pictures, or for the deck as a PDF")
# PowerPoint wraps a shape that older versions cannot show in this element, and python-pptx passes over it
ALTERNATE_CONTENT = "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"
DIAGRAM = "http://schemas.openxmlformats.org/drawingml/2006/diagram"
DATA_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}dm"  # SmartArt's link to its text
MAIN = "http://schemas.openxmlformats.org/drawingml/2006/main"
LOCATOR_START = re.compile(r"^(\s*\[)(?=s[0-9]+/)")  # slide text that reads as a locator line gets a space in it


def _leaf_shapes(shapes: Any) -> Iterator[Any]:
    """Every shape that is not a group, the shapes inside groups included, in the slide's order."""
    from pptx.shapes.group import GroupShape
    for shape in shapes:
        if isinstance(shape, GroupShape):
            yield from _leaf_shapes(shape.shapes)
        else:
            yield shape


def _in_percent(plot: Any, series: Any) -> bool:
    """Whether the chart shows the series' values, such as 0.58, in percent: by the format of its data labels when they
    have one of their own, else by the format of the values."""
    own = [found.get("formatCode") for part in (series._element, plot._element)
           for found in part.xpath("./c:dLbls/c:numFmt[@sourceLinked='0']")]
    held = own[:1] or [found.text for found in series._element.xpath("./c:val//c:formatCode")]
    return any("%" in (code or "") for code in held)


def _chart_lines(chart: Any) -> list[str]:
    """The chart's title, then one line per series: its name, then each category and its value. Raises ValueError for
    a plot python-pptx does not open, such as a 3-D one, and for a series whose values do not pair up with categories,
    such as a scatter's."""
    title = chart.chart_title.text_frame.text.splitlines() if (
        chart.has_title and chart.chart_title.has_text_frame) else []
    lines = []
    for plot in chart.plots:
        labels = [" ".join(levels) for levels in plot.categories.flattened_labels]
        for series in plot.series:
            percent = _in_percent(plot, series)
            pairs = [(label, "%.12g%%" % (value * 100) if percent else "%.15g" % value)
                     for label, value in zip(labels, series.values, strict=True) if value is not None]
            lines.append("%s: %s" % (series.name, "; ".join("%s = %s" % pair for pair in pairs)))
    return title + lines


def _smartart_lines(shape: Any) -> list[str] | None:
    """The text of each point of a SmartArt drawing, one line per paragraph, or None when the shape is none."""
    from pptx.oxml import parse_xml
    link = next(shape._element.iter("{%s}relIds" % DIAGRAM), None)
    if link is None:
        return None
    try:
        data = parse_xml(shape.part.related_part(link.get(DATA_REL)).blob)
    except Exception:  # noqa: BLE001 - a damaged part costs only its own shape
        return None
    lines = ["".join(run.text or "" for run in paragraph.iter("{%s}t" % MAIN))
             for text in data.iter("{%s}t" % DIAGRAM) for paragraph in text.iter("{%s}p" % MAIN)]
    return [line for line in lines if line.strip()]


def _picture(shape: Any) -> bytes | None:
    """The bytes of the picture a shape shows, or None when it is no picture or only links to one."""
    try:
        return shape.image.blob
    except Exception:  # noqa: BLE001 - no picture, a linked one, or one whose part is damaged
        return None


def _uncropped(shape: Any, size: tuple[int, int]) -> tuple[int, int, int, int]:
    """The part of a picture of that size, in pixels, that the slide shows: what its crop hides stays hidden. An empty
    part, as when the whole picture is cropped away, is an error the caller reports."""
    width, height = size
    left, right, top, bottom = (min(max(getattr(shape, "crop_" + side, 0.0), 0.0), 1.0)
                                for side in ("left", "right", "top", "bottom"))
    box = (round(width * left), round(height * top), round(width * (1 - right)), round(height * (1 - bottom)))
    if box[0] >= box[2] or box[1] >= box[3]:
        raise ValueError("nothing of the picture is left after its crop")
    return box


def _save_pictures(slide: Any, number: int, out_dir: Path) -> tuple[list[str], set[int]]:
    """The file names of the slide's pictures, saved as PNG in out_dir, and the ids of the shapes that show them."""
    from PIL import Image
    names, saved = [], set()
    for shape in _leaf_shapes(slide.shapes):
        blob = _picture(shape)
        if blob is None:
            continue
        name = "s%02d-%d.png" % (number, len(names) + 1)
        try:
            with Image.open(io.BytesIO(blob)) as whole:
                picture = whole.crop(_uncropped(shape, whole.size))
                (picture if picture.mode in PNG_MODES else picture.convert("RGBA")).save(out_dir / name, "PNG")
        except Exception:  # noqa: BLE001 - Pillow fails in many ways on a picture it cannot decode, such as an EMF
            (out_dir / name).unlink(missing_ok=True)
            continue
        names.append(name)
        saved.add(shape.shape_id)
    return names, saved


def _shape_lines(shape: Any) -> list[str] | None:
    """The shape's text, or None when it holds something this module does not read. A connector holds nothing."""
    from pptx.shapes.connector import Connector
    if shape.has_text_frame:
        return shape.text_frame.text.splitlines()
    if shape.has_table:
        return ["\t".join(cell.text for cell in row.cells) for row in shape.table.rows]
    if shape.has_chart:
        try:
            return _chart_lines(shape.chart)
        except Exception:  # noqa: BLE001 - a damaged chart part fails in many ways, and costs only its own shape
            return None
    return [] if isinstance(shape, Connector) else _smartart_lines(shape)


def _slide_blocks(slide: Any, saved: set[int]) -> list[tuple[str, list[str] | None]]:
    """The name and the lines of each shape on the slide, then of its speaker notes. A picture in saved has no lines."""
    shapes = [(shape.name, [] if shape.shape_id in saved else _shape_lines(shape))
              for shape in _leaf_shapes(slide.shapes)]
    notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
    return shapes + ([("notes", notes.text.splitlines())] if notes is not None else [])


def _unpacked_size(path: Path) -> int:
    """The bytes the file's parts state they unpack to. A file made to state less than it holds is not caught."""
    with zipfile.ZipFile(path) as parts:
        return sum(part.file_size for part in parts.infolist())


def _slide_warnings(slide: Any, number: int, names: list[str], blocks: list) -> list[str]:
    """What of the slide its text leaves out."""
    count = "a picture" if len(names) == 1 else "%d pictures" % len(names)
    found = [HIDDEN % number] if slide._element.get("show") in ("0", "false") else []
    found += [PICTURES % (number, count, ", ".join(names))] if names else []
    if next(slide.shapes.element.iter("{%s}relIds" % DIAGRAM), None) is not None:
        found.append(SMARTART % number)
    wrapped = next(slide.shapes.element.iter(ALTERNATE_CONTENT), None)
    if wrapped is not None or any(text is None for _, text in blocks):
        found.append(NOT_READ % number)
    return found


def read_pptx(path: Path, out_dir: Path) -> dict:
    """{"text", "pages", "images", "tool", "warnings"} for the deck at path: the text under a locator line for each
    shape that has any and for the speaker notes, the slide count, the pictures saved in out_dir, and warnings for each
    slide whose text is not all it holds. A deck whose parts state more than MAX_UNPACKED bytes is not opened, and the
    one warning says so."""
    import pptx
    if zipfile.is_zipfile(path) and _unpacked_size(path) > MAX_UNPACKED:  # python-pptx names a file that is no zip
        return {"text": None, "pages": None, "images": [], "tool": None,
                "warnings": [TOO_LARGE % (MAX_UNPACKED // 1_000_000)]}
    deck = pptx.Presentation(str(path))
    lines, images, warnings = [], [], []
    for number, slide in enumerate(deck.slides, 1):
        names, saved = _save_pictures(slide, number, out_dir)
        blocks = _slide_blocks(slide, saved)
        for name, text in blocks:
            if text and any(line.strip() for line in text):
                lines += ["[s%d/%s]" % (number, " ".join(name.split()))] + [
                    LOCATOR_START.sub(r"\1 ", line) for line in text]
        images += names
        warnings += _slide_warnings(slide, number, names, blocks)
    return {"text": "\n".join(lines), "pages": len(deck.slides), "images": images,
            "tool": "python-pptx " + pptx.__version__, "warnings": warnings}
