"""PPTX inputs: the text of each slide, shape by shape, read with python-pptx.

Each shape with text gets a locator line [s<N>/<shape name>], then its text, one line per paragraph or line break.
A table gives one line per row, its cells joined by tabs. A native chart gives its title, then one line per series,
such as "Revenue: 2024 = 44.1; 2025 = 48.5". The speaker notes come last, under [s<N>/notes]. A slide that holds
anything else, such as a picture or SmartArt, gets a warning. The module is not named pptx.py, so it never stands in
for python-pptx when its own folder is on sys.path."""
import zipfile
from pathlib import Path
from typing import Any, Iterator

NOT_READ = ("slide %d holds something that was not read, such as a picture or SmartArt; ask the user what it shows, or "
            "for the deck as a PDF, whose pages can be looked at")
MAX_UNPACKED = 500_000_000  # bytes; python-pptx holds every part of the file in memory, and a small file can unpack to
# many times its size
TOO_LARGE = ("this deck is too large to open: it unpacks to more than %d MB; ask the user for a copy without its "
             "videos and large pictures, or for the deck as a PDF")
# PowerPoint wraps a shape that older versions cannot show in this element, and python-pptx passes over it
ALTERNATE_CONTENT = "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"


def _leaf_shapes(shapes: Any) -> Iterator[Any]:
    """Every shape that is not a group, the shapes inside groups included, in the slide's order."""
    from pptx.shapes.group import GroupShape
    for shape in shapes:
        if isinstance(shape, GroupShape):
            yield from _leaf_shapes(shape.shapes)
        else:
            yield shape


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
            pairs = zip(labels, series.values, strict=True)
            lines.append("%s: %s" % (series.name, "; ".join("%s = %.15g" % pair for pair in pairs
                                                            if pair[1] is not None)))
    return title + lines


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
    return [] if isinstance(shape, Connector) else None


def _slide_blocks(slide: Any) -> list[tuple[str, list[str] | None]]:
    """The name and the lines of each shape on the slide, then of its speaker notes."""
    shapes = [(shape.name, _shape_lines(shape)) for shape in _leaf_shapes(slide.shapes)]
    notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
    return shapes + ([("notes", notes.text.splitlines())] if notes is not None else [])


def _unpacked_size(path: Path) -> int:
    """The bytes the file's parts state they unpack to. A file made to state less than it holds is not caught."""
    with zipfile.ZipFile(path) as parts:
        return sum(part.file_size for part in parts.infolist())


def read_pptx(path: Path) -> dict:
    """{"text", "pages", "images", "tool", "warnings"} for the deck at path: the text under a locator line for each
    shape that has any and for the speaker notes, the slide count, and one warning for each slide that holds something
    that was not read. A deck whose parts state more than MAX_UNPACKED bytes is not opened, and the one warning says
    so."""
    import pptx
    if zipfile.is_zipfile(path) and _unpacked_size(path) > MAX_UNPACKED:  # python-pptx names a file that is no zip
        return {"text": None, "pages": None, "images": [], "tool": None,
                "warnings": [TOO_LARGE % (MAX_UNPACKED // 1_000_000)]}
    deck = pptx.Presentation(str(path))
    lines, warnings = [], []
    for number, slide in enumerate(deck.slides, 1):
        blocks = _slide_blocks(slide)
        for name, text in blocks:
            if text and any(line.strip() for line in text):
                lines += ["[s%d/%s]" % (number, " ".join(name.split()))] + text
        wrapped = next(slide.shapes.element.iter(ALTERNATE_CONTENT), None)
        if wrapped is not None or any(text is None for _, text in blocks):
            warnings.append(NOT_READ % number)
    return {"text": "\n".join(lines), "pages": len(deck.slides), "images": [],
            "tool": "python-pptx " + pptx.__version__, "warnings": warnings}
