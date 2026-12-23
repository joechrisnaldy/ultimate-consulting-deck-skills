"""PDF inputs: the text of each page and the pictures drawn on it, read with the bundled pypdf.

load_pypdf() is the only code that imports pypdf. pypdf's own modules import it by its top-level name, so it cannot be
imported as the subpackage _vendor.pypdf: scripts/_vendor goes first on sys.path instead, and a pypdf installed
anywhere else is refused."""
import logging
import sys
import zlib
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Iterator

VENDOR = Path(__file__).resolve().parents[2] / "_vendor"  # scripts/_vendor
LOCKED = ("this PDF is locked or uses a format the bundled reader cannot open; ask the user for an unlocked copy or "
          "the text")
PAGE_UNREAD = "the text of page %d could not be read (%s); look at the page itself, or ask the user for its text"
PAGE_DAMAGED = ("page %d is damaged and its text may be incomplete or wrong; check it against the page itself, or ask "
                "the user for its text")
PAGES_BLANK = "no text was found on these pages: %s; look at them, or ask the user for their text"
PICTURES_CUT = ("the reader was stopped before it had read every picture in this file, so they were left out; run "
                "extract again with a larger --timeout to get them")
# the pypdf loggers that say part of a page was skipped or repaired; those of its font modules also note harmless gaps
DAMAGE_LOGS = ("pypdf.filters", "pypdf._page")
FLATE_ONLY = ("/FlateDecode", ["/FlateDecode"])  # the two ways to write a /Filter that is Flate alone
PNG_MODES = frozenset({"1", "L", "LA", "P", "RGB", "RGBA"})  # Pillow modes PNG stores as they are


def load_pypdf() -> ModuleType:
    """The bundled pypdf module. Puts scripts/_vendor first on sys.path once, then imports pypdf, and raises
    ImportError unless the module's file lies under scripts/_vendor/pypdf/. It then sets pypdf's jbig2dec_binary to
    None for the calling context. Without that, pypdf starts the jbig2dec it finds on PATH, with no timeout, to decode
    a JBIG2 image; with it, such an image raises DependencyError. pypdf keeps its configuration in a ContextVar, so a
    new thread starts from the default: call this in the thread that reads, as read_pdf does."""
    vendor = str(VENDOR)
    if vendor not in sys.path:
        sys.path.insert(0, vendor)
    import pypdf
    if not Path(pypdf.__file__).resolve().is_relative_to(VENDOR / "pypdf"):
        raise ImportError("pypdf was loaded from %s, not from the bundled copy in %s" % (pypdf.__file__, VENDOR))
    pypdf.overwrite_configuration(jbig2dec_binary=None)
    return pypdf


class _Heard(logging.Handler):
    """Counts what pypdf logs, because it reads on past a damaged stream and says so only in its log."""

    def __init__(self) -> None:
        super().__init__()
        self.count = 0

    def emit(self, record: logging.LogRecord) -> None:
        self.count += 1


def _text_streams(page: Any) -> Iterator[Any]:
    """The streams the page's text comes from: its content, then the character map of each font it names."""
    content = page["/Contents"] if "/Contents" in page else []
    yield from content if isinstance(content, list) else [content]
    resources = page["/Resources"] if "/Resources" in page else {}
    fonts = resources["/Font"].values() if "/Font" in resources else ()
    for font in (entry.get_object() for entry in fonts):
        if isinstance(font, dict) and "/ToUnicode" in font:
            yield font["/ToUnicode"]


def _fails_checksum(stream: Any) -> bool:
    """Whether a stream packed with Flate alone does not unpack to the checksum at its end; False for any other."""
    stream = stream.get_object()
    if not isinstance(stream, dict) or "/Filter" not in stream or stream["/Filter"] not in FLATE_ONLY:
        return False
    try:
        zlib.decompressobj().decompress(stream._data)
    except zlib.error:
        return True
    return False


def _altered(page: Any) -> bool:
    """Whether a stream the page's text comes from has changed since it was written. pypdf cuts the end off such a
    stream until the rest unpacks, and logs nothing, so a figure can be read wrong. This only adds a warning, so a page
    it cannot make out counts as unchanged."""
    try:
        return any(_fails_checksum(stream) for stream in _text_streams(page))
    except Exception:  # noqa: BLE001
        return False


def _page_text(page: Any, number: int, locked: tuple) -> tuple[str, str | None]:
    """The page's text, and the warning to give when it was lost or may be wrong. pypdf raises many kinds of error for
    a damaged page, so any one costs that page only, except the locked errors, which refuse the whole file."""
    heard = _Heard()
    for name in DAMAGE_LOGS:
        logging.getLogger(name).addHandler(heard)
    try:
        text = page.extract_text() or ""
    except locked:
        raise
    except Exception as exc:  # noqa: BLE001
        return "", PAGE_UNREAD % (number, type(exc).__name__)
    finally:
        for name in DAMAGE_LOGS:
            logging.getLogger(name).removeHandler(heard)
    return text, PAGE_DAMAGED % number if heard.count or _altered(page) else None


def _read_texts(pages: list, locked: tuple) -> tuple[list[str], list[str]]:
    """The text of each page, and a warning for each damaged one. When some pages have text, one more warning lists
    the undamaged pages that have none; a file with no text at all gets its warning from run.py."""
    read = [_page_text(page, number, locked) for number, page in enumerate(pages, 1)]
    texts = [text for text, _ in read]
    warnings = [warning for _, warning in read if warning]
    blank = [str(number) for number, (text, warning) in enumerate(read, 1) if not text.strip() and not warning]
    if blank and any(text.strip() for text in texts):
        warnings.append(PAGES_BLANK % ", ".join(blank))
    return texts, warnings


def _xobjects(owner: Any) -> Any:
    """The images and forms that the resources of a page or a form name, by name."""
    resources = owner["/Resources"] if "/Resources" in owner else {}
    return resources["/XObject"] if "/XObject" in resources else {}


def _drawn_images(content: Any, xobjects: Any, seen: set[int]) -> Iterator[Any]:
    """The image objects that content draws, in drawing order, those inside the forms it draws included. An object
    whose number is in seen was drawn before and is passed over; the others are added to it. What a page draws is read
    from its content because its resources may name more: LibreOffice gives every page the pictures of all of them."""
    generic = load_pypdf().generic
    for operands, operator in content.operations:
        name = operands[0] if operator == b"Do" and operands else None
        drawn = xobjects[name] if isinstance(name, str) and name in xobjects else None  # damage can leave a list there
        if not isinstance(drawn, generic.StreamObject) or drawn.indirect_reference.idnum in seen:
            continue
        seen.add(drawn.indirect_reference.idnum)
        if drawn.get("/Subtype") == "/Image":
            yield drawn
        elif drawn.get("/Subtype") == "/Form":
            form = generic.ContentStream(drawn, drawn.indirect_reference.pdf)
            yield from _drawn_images(form, _xobjects(drawn) or xobjects, seen)


def _picture_readers(page: Any, seen: set[int]) -> list[Callable[[], Any]]:
    """One function per picture first drawn on this page, which decodes it: the image objects, then the images written
    into the page's content itself, which pypdf names ~0~, ~1~ and so on."""
    content = page.get_contents()
    if content is None:
        return []
    inline = sum(1 for _, operator in content.operations if operator == b"INLINE IMAGE")
    within = [page.images["~%d~" % k] for k in range(inline)]
    return [image.decode_as_image for image in _drawn_images(content, _xobjects(page), seen)] + [
        lambda found=found: found.image for found in within]


def _save_images(page: Any, number: int, out_dir: Path, seen: set[int]) -> tuple[list[str], list[str]]:
    """The file names of the pictures first drawn on this page, saved as PNG in out_dir, and a warning for each one
    that could not be decoded. pypdf and Pillow raise many kinds of error for an image they cannot decode, so any one
    is caught and reported, and the rest of the file is kept."""
    try:
        readers = _picture_readers(page, seen)
    except Exception as exc:  # noqa: BLE001
        return [], ["the images on page %d could not be read (%s)" % (number, type(exc).__name__)]
    names, warnings = [], []
    for k, read in enumerate(readers, 1):
        name = "p%d-img%d.png" % (number, k)
        try:
            image = read()
            (image if image.mode in PNG_MODES else image.convert("RGBA")).save(out_dir / name, "PNG")
        except Exception as exc:  # noqa: BLE001
            warnings.append("image %d on page %d could not be read (%s)" % (k, number, type(exc).__name__))
            continue
        names.append(name)
    return names, warnings


def read_pdf(path: Path, out_dir: Path, leave: Callable[[dict], None] | None = None) -> dict:
    """{"text", "pages", "images", "tool", "warnings"} for the PDF at path: the text of every page joined with
    newlines, the page count, and the file names of the pictures drawn on its pages, saved as PNG in out_dir, each
    once, under the first page that draws it. A page that cannot be read costs only itself and gets a warning. Text
    is quick to read and pictures are slow, so leave is called with the text and the warning that the pictures were
    left out before the first picture is decoded. A PDF that is password protected, or encrypted or compressed in a
    way that needs a package the bundle leaves out, gives text None, no images and the LOCKED warning."""
    pypdf = load_pypdf()
    tool = "pypdf " + pypdf.__version__
    locked = (pypdf.errors.DependencyError, pypdf.errors.FileNotDecryptedError)
    try:
        pages = list(pypdf.PdfReader(str(path)).pages)
        texts, warnings = _read_texts(pages, locked)
    except locked:
        return {"text": None, "pages": None, "images": [], "tool": tool, "warnings": [LOCKED]}
    found = {"text": "\n".join(texts), "pages": len(pages), "images": [], "tool": tool, "warnings": warnings}
    if leave is not None:
        leave(dict(found, warnings=warnings + [PICTURES_CUT]))
    seen = set()  # the object numbers of the pictures and forms drawn so far
    saved = [_save_images(page, number, out_dir, seen) for number, page in enumerate(pages, 1)]
    return dict(found, images=[name for names, _ in saved for name in names],
                warnings=warnings + [problem for _, problems in saved for problem in problems])
