"""PPTX inputs: the text of each slide, shape by shape, and its pictures, read with python-pptx.

Each shape with text gets a locator line [s<N>/<shape name>], then its text (see pptx_text.py). The speaker notes come
last, under [s<N>/notes], and a footer, date or slide number placeholder is named so in any language. Pictures are saved
as s<NN>-<K>.png or .jpg (see pptx_pictures.py). A slide gets a warning when it holds a picture, whose text nobody
read, SmartArt, whose layout is lost, or anything else that is not read. The module is not named pptx.py, so it never
stands in for python-pptx when its own folder is on sys.path."""
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator

from ucd.extract.pdf import PICTURES_CUT
from ucd.extract.pptx_pictures import picture_of, save_pictures
from ucd.extract.pptx_text import DIAGRAM, chart_lines, frame_lines, smartart_lines, table_lines, with_points

NOTES = "notes"
NOT_READ = ("slide %d holds something that was not read, such as a picture in a format that cannot be saved (EMF or "
            "WMF), a video, an embedded file, a 3-D chart or a drawing of a newer version; ask the user what it shows, "
            "or for the deck as a PDF, whose pages can be looked at")
PICTURES = "slide %d holds %s, saved in media/ (%s); look at each, since no script reads what a picture shows"
HIDDEN = "slide %d is hidden, so its audience never saw it; ask the user whether to keep it"
SMARTART = "slide %d holds a SmartArt drawing; its text was read, its layout was not"
MAX_UNPACKED = 500_000_000  # bytes; python-pptx holds every part of the file in memory, and a small file can unpack to
# many times its size
TOO_LARGE = ("this deck is too large to open: it unpacks to more than %d MB; ask the user for a copy without its "
             "videos and large pictures, or for the deck as a PDF")
OLD_FORMAT = bytes.fromhex("d0cf11e0")  # how a .ppt starts, and any file Office locks with a password
LOCKED = "this deck is locked with a password, or is a .ppt under another name; ask the user for an unlocked .pptx"
# PowerPoint wraps a shape that older versions cannot show in this element, and python-pptx passes over it
ALTERNATE_CONTENT = "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"
DAMAGED = "this file is no PowerPoint deck, or it is damaged; ask the user to open it and save it as a new .pptx"
LOCATOR_START = re.compile(r"^(\s*\[)(?=s[0-9]+/)")  # slide text that reads as a locator line gets a space in it


@dataclass(frozen=True)
class _Block:
    """A shape, or the speaker notes, with its name and lines; lines is None for one that no script reads."""
    name: str
    lines: list[str] | None
    shape: Any = None


def _leaf_shapes(shapes: Any) -> Iterator[Any]:
    """Every shape that is not a group, the shapes inside groups included, in the slide's order."""
    from pptx.shapes.group import GroupShape
    for shape in shapes:
        if isinstance(shape, GroupShape):
            yield from _leaf_shapes(shape.shapes)
        else:
            yield shape


def _shape_lines(shape: Any) -> list[str] | None:
    """The shape's text, or None when it holds something this module does not read. A connector holds nothing."""
    from pptx.shapes.connector import Connector
    if shape.has_text_frame:
        return frame_lines(shape.text_frame)
    if shape.has_table:
        return table_lines(shape.table)
    if shape.has_chart:
        try:
            return chart_lines(shape.chart)
        except Exception:  # noqa: BLE001 - a damaged chart part fails in many ways, and costs only its own shape
            return None
    return [] if isinstance(shape, Connector) else smartart_lines(shape)


def _shape_name(shape: Any) -> str:
    """The name its locator gives: a placeholder for a footer, a date or the slide number under its English name, and
    no other shape under the name of the speaker notes."""
    from pptx.enum.shapes import PP_PLACEHOLDER
    kinds = {PP_PLACEHOLDER.FOOTER: "Footer Placeholder", PP_PLACEHOLDER.DATE: "Date Placeholder",
             PP_PLACEHOLDER.SLIDE_NUMBER: "Slide Number Placeholder"}
    name = " ".join(shape.name.split())
    if shape.is_placeholder and shape.placeholder_format.type in kinds:
        return kinds[shape.placeholder_format.type]
    return "%s (shape)" % name if name == NOTES else name


def _slide_blocks(slide: Any) -> list[_Block]:
    """The blocks of the slide's shapes, then of its speaker notes."""
    blocks = [_Block(_shape_name(shape), _shape_lines(shape), shape) for shape in _leaf_shapes(slide.shapes)]
    notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
    return blocks + ([_Block(NOTES, frame_lines(notes))] if notes is not None else [])


def _unpacked_size(path: Path) -> int:
    """The bytes the file's parts state they unpack to. A file made to state less than it holds is not caught."""
    with zipfile.ZipFile(path) as parts:
        return sum(part.file_size for part in parts.infolist())


def _background(slide: Any) -> Any:
    """The slide's own background, in the form the pictures are saved from. One of its master is not the slide's."""
    held = slide._element.xpath("./p:cSld/p:bg/p:bgPr")
    return SimpleNamespace(_element=held[0], part=slide.part) if held else None


def _showing(slide: Any, blocks: list[_Block]) -> list[Any]:
    """The shapes of the slide that show a picture, and its background when that is one."""
    held = [block.shape for block in blocks if block.shape is not None] + [_background(slide)]
    return [shape for shape in held if shape is not None and picture_of(shape) is not None]


def _is_read_smartart(block: _Block) -> bool:
    if block.shape is None or not block.lines:
        return False
    return next(block.shape._element.iter("{%s}relIds" % DIAGRAM), None) is not None


def _slide_warnings(slide: Any, number: int, names: list[str], drawn: bool, unread: bool) -> list[str]:
    """What of the slide its text leaves out. drawn says whether it holds a SmartArt drawing whose text was read."""
    count = "a picture" if len(names) == 1 else "%d pictures" % len(names)
    found = [HIDDEN % number] if slide._element.get("show") in ("0", "false") else []
    found += [PICTURES % (number, count, ", ".join(names))] if names else []
    found += [SMARTART % number] if drawn else []
    if unread or next(slide.shapes.element.iter(ALTERNATE_CONTENT), None) is not None:
        found.append(NOT_READ % number)
    return found


def _refused(warning: str) -> dict:
    return {"text": None, "pages": None, "images": [], "tool": None, "warnings": [warning]}


def _text(slides: list[list[_Block]]) -> str:
    lines = []
    for number, blocks in enumerate(slides, 1):
        for block in blocks:
            if block.lines and any(line.strip() for line in block.lines):
                lines += ["[s%d/%s]" % (number, block.name)] + [LOCATOR_START.sub(r"\1 ", line) for line in block.lines]
    return "\n".join(lines)


def read_pptx(path: Path, out_dir: Path, leave: Callable[[dict], None] | None = None) -> dict:
    """{"text", "pages", "images", "tool", "warnings"} for the deck at path: the text under a locator line for each
    shape that has any and for the speaker notes, the slide count, the pictures saved in out_dir, and warnings for each
    slide whose text is not all it holds. Text is quick to read and pictures are slow, so leave is called with the text
    and the warning that the pictures were left out before the first picture is decoded. A deck that is locked, or whose
    parts state more than MAX_UNPACKED bytes, is not opened, and the one warning says so."""
    import pptx
    with path.open("rb") as file:
        if file.read(len(OLD_FORMAT)) == OLD_FORMAT:
            return _refused(LOCKED)
    if not zipfile.is_zipfile(path):
        return _refused(DAMAGED)
    if _unpacked_size(path) > MAX_UNPACKED:
        return _refused(TOO_LARGE % (MAX_UNPACKED // 1_000_000))
    deck = pptx.Presentation(str(path))
    slides = [_slide_blocks(slide) for slide in deck.slides]
    changed, commas = with_points([block.lines or [] for blocks in slides for block in blocks])
    slides = [[replace(block, lines=[changed.get(line, line) for line in block.lines]) if block.lines else block
               for block in blocks] for blocks in slides]
    first = [commas] if commas else []
    found = {"text": _text(slides), "pages": len(slides), "images": [], "tool": "python-pptx " + pptx.__version__}
    shown = [_showing(slide, blocks) for slide, blocks in zip(deck.slides, slides)]
    if leave is not None and any(shown):
        leave(dict(found, warnings=first + [PICTURES_CUT]))
    images, warnings = [], []
    for number, (slide, blocks, pictured) in enumerate(zip(deck.slides, slides, shown), 1):
        names, saved = save_pictures(pictured, number, out_dir)
        images += names
        unread = any(block.lines is None and block.shape._element not in saved for block in blocks)
        warnings += _slide_warnings(slide, number, names, any(map(_is_read_smartart, blocks)),
                                    unread or len(saved) < len(pictured))
    return dict(found, images=images, warnings=first + warnings)
