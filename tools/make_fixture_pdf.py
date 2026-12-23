"""Build the extract test fixtures: a PDF from a .txt or .html source, or a small .pptx.

    python tools/make_fixture_pdf.py <source.txt|source.html> <out.pdf>
    python tools/make_fixture_pdf.py --pptx <out.pptx>

The PDF comes from LibreOffice, found with tools/soffice.py and run as soffice --headless --convert-to pdf --outdir
into a temporary folder, then copied to <out.pdf>. The local pictures an .html source names in <img src> are written
into a temporary copy of it first, and that copy is converted. The .pptx is built with python-pptx: 2 slides of made-up
Harbour Line figures in named text boxes. Exit 0 on success, 1 when a picture is missing or the conversion fails, 2 on
a usage error, 3 when soffice is not installed."""
import argparse
import base64
import mimetypes
import shutil
import subprocess
import sys
import tempfile
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from soffice import find_soffice  # noqa: E402

SOURCE_SUFFIXES = (".txt", ".html")
TIMEOUT = 180  # seconds for one conversion
# each slide: (text box name, text) pairs; a newline in the text starts a new paragraph
SLIDES = (
    (("Title", "Harbour Line in 2025"),
     ("Revenue", "Revenue was $48.5 million and operating cost was $44.1 million."),
     ("Traffic", "3.2 million passengers\n6 ferries on 4 routes")),
    (("Title", "Fleet options"),
     ("Lease", "Leasing two diesel ferries costs $3.2 million per year."),
     ("Buy", "Two electric ferries cost $41.0 million and cut fuel cost by 35 percent.")),
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="make_fixture_pdf.py", description=__doc__.splitlines()[0])
    parser.add_argument("source", nargs="?", help="a .txt or .html file to convert")
    parser.add_argument("out", nargs="?", help="the PDF to write")
    parser.add_argument("--pptx", metavar="OUT", help="write the 2-slide fixture deck here instead")
    return parser


class _Pictures(HTMLParser):
    """Collects the <img> tags of a page that name a file: each tag as it is written, and its attributes."""

    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        named = dict(attrs)
        if tag == "img" and named.get("src") and not named["src"].startswith("data:"):
            self.tags.append((self.get_starttag_text(), named))


def _with_pictures(source: Path) -> str:
    """The page at source with each picture file it names in an <img src> written into the tag as a data: URI, because
    LibreOffice leaves a linked picture out of the PDF and says nothing. A <base> keeps its other links, such as a
    style sheet, pointing at the source's folder. Raises OSError when a picture cannot be read."""
    page = source.read_text(encoding="utf-8", errors="surrogateescape")
    finder = _Pictures()
    finder.feed(page)
    for tag, attrs in finder.tags:
        picture = source.parent / unquote(attrs["src"].removeprefix("file://"))
        kind = mimetypes.guess_type(picture.name)[0] or "image/png"
        data = "data:%s;base64,%s" % (kind, base64.b64encode(picture.read_bytes()).decode("ascii"))
        written = "".join(' %s="%s"' % (name, escape(value or "")) for name, value in dict(attrs, src=data).items())
        page = page.replace(tag, "<img%s>" % written)
    return '<base href="%s/">%s' % (source.resolve().parent.as_uri(), page)


def make_pdf(source: Path, out: Path) -> int:
    soffice = find_soffice()
    if soffice is None:
        print("make_fixture_pdf.py: soffice not found; install LibreOffice or set SOFFICE", file=sys.stderr)
        return 3
    with tempfile.TemporaryDirectory() as folder:
        if source.suffix.lower() == ".html":
            try:
                page = _with_pictures(source)
            except OSError as exc:
                print("make_fixture_pdf.py: cannot read %s: %s" % (exc.filename, exc.strerror), file=sys.stderr)
                return 1
            source = Path(folder) / source.name
            source.write_text(page, encoding="utf-8", errors="surrogateescape")
        command = [soffice, "--headless", "--convert-to", "pdf", "--outdir", folder, str(source)]
        try:
            run = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            print("make_fixture_pdf.py: soffice took longer than %d s" % TIMEOUT, file=sys.stderr)
            return 1
        made = Path(folder) / (source.stem + ".pdf")
        if run.returncode != 0 or not made.is_file():
            print("make_fixture_pdf.py: soffice made no PDF (exit %d)\n%s%s" % (run.returncode, run.stdout, run.stderr),
                  file=sys.stderr)
            return 1
        shutil.copyfile(made, out)
    print("wrote %s" % out)
    return 0


def make_pptx(out: Path) -> int:
    from pptx import Presentation
    from pptx.util import Inches

    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    blank = deck.slide_layouts[6]
    for boxes in SLIDES:
        slide = deck.slides.add_slide(blank)
        for row, (name, text) in enumerate(boxes):
            box = slide.shapes.add_textbox(Inches(0.61), Inches(0.5 + 1.6 * row), Inches(12.11), Inches(1.2))
            box.name = name
            box.text_frame.text = text
    deck.save(str(out))
    print("wrote %s" % out)
    return 0


def main(argv: list[str]) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.pptx is not None:
        if args.source or args.out:
            parser.error("--pptx takes no source or out.pdf")
        return make_pptx(Path(args.pptx))
    if not (args.source and args.out):
        parser.error("give a source and an out.pdf, or --pptx OUT")
    source = Path(args.source)
    if source.suffix.lower() not in SOURCE_SUFFIXES or not source.is_file():
        parser.error("the source must be an existing .txt or .html file: %s" % source)
    return make_pdf(source, Path(args.out))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
