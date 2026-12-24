"""Both sides of extract.py's child process. run_all() starts one time-limited child per input file; main(), run as
`run.py --one <file> <out_dir>`, is the child: it reads that one file into out_dir. Only the child opens an input, so
a file that hangs a reader costs its own timeout, and the run goes on with the next file.

The parent writes <work>/inputs/in-N.txt, <work>/media/in-N-*.png or .jpg and <work>/inventory.json."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the scripts/ folder

from ucd.extract.pdf import PICTURES_CUT  # noqa: E402
from ucd.places import find_program  # noqa: E402
from ucd.spec.numbers import EM_DASH, EN_DASH, SOFT_HYPHEN, join_grouped, normalise  # noqa: E402

TEXT_KINDS = ("txt", "md", "csv")
RESULT, TEXT = "result.json", "text.txt"  # what the child leaves in its out_dir, besides the images it names
PICTURE_ENDINGS = (".png", ".jpg")
PAGE_DPI = 100  # resolution of the whole-page PNGs pdftoppm draws
SOFT_BREAK = re.compile(SOFT_HYPHEN + r"\s*")
PLAIN_DASHES = str.maketrans({EN_DASH: "-", EM_DASH: "-"})  # file names are echoed, dashes are not
UNSUPPORTED = "extract.py reads PDF, PPTX, TXT, MD and CSV files; export it as PDF, TXT or CSV and run extract again"
NOT_UTF8 = "this file is not UTF-8 text; save it as UTF-8 and run extract again"
NO_TEXT = "no text was found in this file; if its pages are scanned pictures, ask the user for the text"
TIMED_OUT = ("reading it took longer than %g s and was stopped; run extract again with a larger --timeout, or ask the "
             "user for the text")
NO_RESULT = "the reader stopped without a result (exit %d): %s; ask the user for the text or a PDF, TXT or CSV copy"
PICTURES_LOST = ("the reader broke down (exit %d) on a picture in this file, so its pictures were left out; look at "
                 "the pages themselves, or ask the user what the pictures show")
PAGES_TIMED_OUT = "the whole-page pictures took past the time limit and were left out"
PAGES_FAILED = "pdftoppm could not draw the whole pages (exit %d), so they were left out"


def kind_of(path: Path) -> str:
    """The input's kind: its suffix in lower case without the dot, or "unknown" when it has none."""
    return path.suffix.lower().lstrip(".") or "unknown"


def clean_text(text: str) -> str:
    """The text as in-N.txt holds it: every soft hyphen and the whitespace after it removed, so a word split across
    a line break joins, then each line folded by normalise(join_grouped(line)), and the lines joined with newlines.
    So the file keeps its line breaks, a figure grouped with no-break spaces is one number, and no dash is written."""
    return "\n".join(normalise(join_grouped(line)) for line in SOFT_BREAK.sub("", text).splitlines())


# the child side


def _read_text(path: Path) -> dict:
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        text = None
    if text is None or "\0" in text:  # UTF-16 with no byte order mark decodes, with a NUL beside every letter
        return {"text": None, "pages": None, "images": [], "tool": None, "warnings": [NOT_UTF8]}
    return {"text": text, "pages": None, "images": [], "tool": "utf-8", "warnings": []}


def _put(path: Path, text: str) -> None:
    part = path.with_suffix(".part")
    part.write_text(text, encoding="utf-8", errors="replace")
    os.replace(part, path)


def _leave(found: dict, out_dir: Path) -> None:
    """Leave what was read in out_dir, for the parent: the text in text.txt, then the rest in result.json, with
    "has_text" in place of the text. Each file is moved into place whole, because the parent takes what it finds there
    even when it has stopped the child."""
    if found["text"] is not None:
        _put(out_dir / TEXT, found["text"])
    rest = {key: value for key, value in found.items() if key != "text"}
    _put(out_dir / RESULT, json.dumps(rest | {"has_text": found["text"] is not None}))


def read_one(path: Path, out_dir: Path) -> dict:
    """Read the file at path by its kind, its images into out_dir: {"text", "pages", "images", "tool", "warnings"}. The
    text of a PDF or a deck is left in out_dir before its pictures are read."""
    kind = kind_of(path)
    if kind == "pdf":
        from ucd.extract.pdf import read_pdf
        return read_pdf(path, out_dir, lambda so_far: _leave(so_far, out_dir))
    if kind == "pptx":
        from ucd.extract.pptx_in import read_pptx
        return read_pptx(path, out_dir, lambda so_far: _leave(so_far, out_dir))
    if kind in TEXT_KINDS:
        return _read_text(path)
    return {"text": None, "pages": None, "images": [], "tool": None, "warnings": [UNSUPPORTED]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="run.py", description="Read one input for extract.py (its child process).")
    parser.add_argument("--one", nargs=2, required=True, metavar=("FILE", "OUT_DIR"), help="the file and its folder")
    args = parser.parse_args(argv)
    out_dir = Path(args.one[1])
    _leave(read_one(Path(args.one[0]), out_dir), out_dir)
    return 0


# the parent side


def _page_pictures(path: Path, out_dir: Path, deadline: float) -> tuple[list[Path], list[str]]:
    """Whole-page PNGs of the PDF drawn by pdftoppm into out_dir/pages, in page order, when pdftoppm is installed."""
    tool = find_program("pdftoppm")
    if tool is None:
        return [], []
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return [], [PAGES_TIMED_OUT]
    pages = out_dir / "pages"
    pages.mkdir()
    try:
        run = subprocess.run([tool, "-png", "-r", str(PAGE_DPI), str(path), str(pages / "page")],
                             capture_output=True, timeout=remaining)
    except subprocess.TimeoutExpired:
        return [], [PAGES_TIMED_OUT]
    if run.returncode != 0:
        return [], [PAGES_FAILED % run.returncode]
    return sorted(pages.glob("page-*.png")), []  # pdftoppm pads page numbers to one width, so names sort in order


def _last_line(stderr: str) -> str:
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    return lines[-1] if lines else "no message"


def _child(argv: list[str], out_dir: Path, timeout: float) -> tuple[dict | None, str | None]:
    """The child's result, or None and the warning that says why there is none. The result of a PDF or a deck is there
    from the moment its text is read, so a child that ends early after that has only its pictures left out. It warns of
    that as if time ran out, which is changed here for a child that ended by itself."""
    try:
        run = subprocess.run(argv, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
        failure, cut = NO_RESULT % (run.returncode, _last_line(run.stderr)), PICTURES_LOST % run.returncode
    except subprocess.TimeoutExpired:  # subprocess.run kills the child before it raises
        failure, cut = TIMED_OUT % timeout, PICTURES_CUT
    try:
        result = json.loads((out_dir / RESULT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, failure
    return dict(result, warnings=[cut if text == PICTURES_CUT else text for text in result["warnings"]]), None


def _clear(work: Path, input_id: str) -> None:
    """Remove the text and pictures an earlier run wrote for this input, so the folder matches the new inventory."""
    (work / "inputs" / (input_id + ".txt")).unlink(missing_ok=True)
    for old in (work / "media").glob(input_id + "-*"):
        if old.suffix in PICTURE_ENDINGS:
            old.unlink()


def _extract_one(number: int, path: Path, work: Path, timeout: float, child_argv: list[str] | None) -> dict:
    input_id = "in-%d" % number
    entry = {"id": input_id, "file": str(path), "kind": kind_of(path), "pages": None, "text_path": None,
             "images": [], "tool": None, "warnings": []}
    deadline = time.monotonic() + timeout
    with tempfile.TemporaryDirectory(prefix=input_id + "-", dir=work) as staging:
        # both paths are absolute, so neither reads as an option when it starts with "-"; the input's keeps the name
        # the user gave, because the kind is taken from it and a link may point at a name with no suffix
        out_dir = Path(staging).resolve()
        argv = child_argv or [sys.executable, "-I", str(Path(__file__).resolve()), "--one", str(path.absolute()),
                              str(out_dir)]
        result, failure = _child(argv, out_dir, timeout)
        _clear(work, input_id)  # only now that the child has read the input
        if result is None:
            return dict(entry, warnings=[failure])
        pictures = [out_dir / Path(name).name for name in result["images"]]
        warnings, tool = list(result["warnings"]), result["tool"]
        if entry["kind"] == "pdf" and result["pages"]:
            pages, problems = _page_pictures(path, out_dir, deadline)
            pictures, warnings = pictures + pages, warnings + problems
            tool = (tool + ", pdftoppm") if pages else tool
        images = []
        for picture in pictures:
            target = work / "media" / ("%s-%s" % (input_id, picture.name))
            shutil.move(str(picture), str(target))
            images.append(target.relative_to(work).as_posix())
            named = re.compile(r"(?<![\w-])" + re.escape(picture.name))  # a warning names the file as it is saved
            warnings = [named.sub(target.name, warning) for warning in warnings]
        text_path = None
        if result["has_text"]:
            text = clean_text((out_dir / TEXT).read_text(encoding="utf-8"))
            if text.strip():
                text_path = "inputs/%s.txt" % input_id
                (work / text_path).write_text(text, encoding="utf-8")
            else:
                warnings.append(NO_TEXT)
    return dict(entry, pages=result["pages"], text_path=text_path, images=images, tool=tool, warnings=warnings)


def _plain(entry: dict) -> dict:
    """The entry as the inventory holds it: "file" and "kind" are labels that deck.json copies, so they and the warnings
    that may quote the file carry no en or em dash. A kind can hold one because it is the end of the file's name."""
    return dict(entry, file=entry["file"].translate(PLAIN_DASHES), kind=entry["kind"].translate(PLAIN_DASHES),
                warnings=[warning.translate(PLAIN_DASHES) for warning in entry["warnings"]])


def run_all(files: list, work: Path, timeout: float, child_argv: list[str] | None = None) -> dict:
    """Read each file in its own child process, started with a fixed argument list (or child_argv when given) and
    killed after timeout seconds, and write the inventory. Returns the inventory: {"inputs": [{"id", "file", "kind",
    "pages", "text_path", "images", "tool", "warnings"}]}, with paths relative to work."""
    work = Path(work)
    (work / "inputs").mkdir(parents=True, exist_ok=True)
    (work / "media").mkdir(parents=True, exist_ok=True)
    inventory = {"inputs": [_plain(_extract_one(number, Path(path), work, timeout, child_argv))
                            for number, path in enumerate(files, 1)]}
    (work / "inventory.json").write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
    return inventory


if __name__ == "__main__":
    sys.exit(main())
