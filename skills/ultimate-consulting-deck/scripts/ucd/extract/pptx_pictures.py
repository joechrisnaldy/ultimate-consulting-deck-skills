"""The pictures of a PPTX slide, saved as the slide shows them: without what their crop hides, turned and mirrored.

A picture is one that stands by itself or one that fills a shape. A photo stays a JPEG file, and a JPEG or PNG that the
slide shows whole and upright is copied as it is, so a deck of photos does not grow. Everything else becomes PNG.
"""
import io
from pathlib import Path
from typing import Any

from ucd.extract.pdf import PNG_MODES

PHOTOS = ("JPEG", "MPO")  # MPO is a JPEG with more than one frame, as some phones write it
JPEG_QUALITY = 92
ORIENTATION = 0x0112  # the EXIF tag that says how to turn a photo; 1 is upright
FULL_TURN = 21_600_000  # DrawingML counts in 60000ths of a degree
TRUE = ("1", "true")


def _fill(shape: Any) -> Any | None:
    """The element that holds the shape's picture, or None."""
    found = shape._element.xpath("./*[local-name()='blipFill'] | ./p:spPr/a:blipFill")
    return found[0] if found else None


def picture_of(shape: Any) -> bytes | None:
    """The bytes of the picture a shape shows, or None when it shows none, only links to one, or its part is damaged."""
    fill = _fill(shape)
    links = fill.xpath("./a:blip/@r:embed") if fill is not None else []
    try:
        return shape.part.related_part(links[0]).blob if links else None
    except Exception:  # noqa: BLE001 - a damaged part costs only its own shape
        return None


def _share(text: str) -> float:
    share = float(text[:-1]) / 100 if text.endswith("%") else int(text) / 100_000
    return min(max(share, 0.0), 1.0)


def _shown_part(shape: Any, size: tuple[int, int]) -> tuple[int, int, int, int]:
    """The part of a picture of that size, in pixels, that the slide shows: what its crop hides stays hidden. An empty
    part, as when the whole picture is cropped away, is an error the caller reports."""
    width, height = size
    found = _fill(shape).xpath("./a:srcRect")
    left, right, top, bottom = (_share(found[0].get(side, "0")) if found else 0.0 for side in "lrtb")
    box = (round(width * left), round(height * top), round(width * (1 - right)), round(height * (1 - bottom)))
    if box[0] >= box[2] or box[1] >= box[3]:
        raise ValueError("nothing of the picture is left after its crop")
    return box


def _turns(shape: Any) -> list[Any]:
    """What to do to the picture so that it stands as on the slide: mirrored, then turned by a quarter, a half or three
    quarters. A slight tilt is left out."""
    from PIL.Image import Transpose
    found = shape._element.xpath("./p:spPr/a:xfrm")
    if not found:
        return []
    mirrors = [turn for name, turn in (("flipH", Transpose.FLIP_LEFT_RIGHT), ("flipV", Transpose.FLIP_TOP_BOTTOM))
               if found[0].get(name) in TRUE]
    quarter = round(int(found[0].get("rot", "0")) % FULL_TURN / (FULL_TURN / 4)) % 4
    return mirrors + [[], [Transpose.ROTATE_270], [Transpose.ROTATE_180], [Transpose.ROTATE_90]][quarter]


def _save(shape: Any, blob: bytes, out_dir: Path, stem: str) -> str:
    """Save the picture under stem and the ending that fits it, and return the file name."""
    from PIL import Image
    with Image.open(io.BytesIO(blob)) as whole:
        box, turns, photo = _shown_part(shape, whole.size), _turns(shape), whole.format in PHOTOS
        name = stem + (".jpg" if photo else ".png")
        if box == (0, 0, *whole.size) and not turns and (photo or whole.format == "PNG") and whole.mode in PNG_MODES \
                and whole.getexif().get(ORIENTATION, 1) == 1:
            whole.load()  # a damaged picture fails here
            (out_dir / name).write_bytes(blob)
            return name
        picture = whole.crop(box)
    for turn in turns:
        picture = picture.transpose(turn)
    if photo:
        (picture if picture.mode in ("L", "RGB") else picture.convert("RGB")).save(
            out_dir / name, "JPEG", quality=JPEG_QUALITY)
    else:
        (picture if picture.mode in PNG_MODES else picture.convert("RGBA")).save(out_dir / name, "PNG")
    return name


def save_pictures(shapes: list, number: int, out_dir: Path) -> tuple[list[str], list[Any]]:
    """The file names of the pictures the shapes of slide number show, and the elements of the shapes they were saved
    for. A shape id would not do: a deck merged by another tool may use one twice."""
    names, saved = [], []
    for shape in shapes:
        blob = picture_of(shape)
        if blob is None:
            continue
        stem = "s%02d-%d" % (number, len(names) + 1)
        try:
            names.append(_save(shape, blob, out_dir, stem))
        except Exception:  # noqa: BLE001 - Pillow fails in many ways on a picture it cannot decode, such as an EMF
            for ending in (".jpg", ".png"):
                (out_dir / (stem + ending)).unlink(missing_ok=True)
            continue
        saved.append(shape._element)
    return names, saved
