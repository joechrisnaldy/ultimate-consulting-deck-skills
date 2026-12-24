"""Render a deck as slide images for the visual check: one PNG per slide and a contact sheet, with LibreOffice.

    python -I scripts/qa_render.py <pptx> [--out DIR] [--timeout 180]

soffice converts a copy of the deck to PDF in a temporary folder with a profile of its own; the PDF must have one page
per slide, so the copy shows the slides the deck hides, and the deck itself is not changed. pdftoppm then draws each
page at 80 dpi, and Pillow lays the pages out 4 to a row. Only when every step has worked are <out>/qa/s-NN.png and
<out>/contact_sheet.png written; s-NN.png files an earlier run left in <out>/qa go first. <out> defaults to the deck's
folder. Without soffice nothing is converted; without pdftoppm the deck is still converted and its page count checked,
and no image is written. Every tool runs with a fixed argument list, in a process group of its own, and all of them
share the --timeout, after which the one running is stopped together with every process it started (soffice on Linux and
Windows is a launcher whose child does the work). The summary line is printed after the temporary folder is removed, so
it is always the one last line. SIGTERM and SIGHUP stop the tool and remove the folder in the same way, then end the run
with exit 128 plus the signal's number and no summary line.

Diagnostics go to stderr; the last stdout line is a one-line JSON summary whose visual_check is drawn, not yet looked
at, or skipped: no LibreOffice, or skipped: no pdftoppm, or failed: and the reason. Drawing the pages checks nothing on
them; that takes a look at each one. Exit codes: 0 rendered, 1 failed, 2 usage or input error, 3 soffice or pdftoppm
missing."""
from __future__ import annotations  # check_env.py imports this file on a Python too old to evaluate `str | None`

import argparse
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from types import FrameType
from typing import NoReturn

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ucd.places import exists, find_program, in_skill_folder, is_dir, is_file  # noqa: E402

DEFAULT_TIMEOUT = 180  # seconds for the whole run
MAX_TIMEOUT = 86400  # a day, well inside what subprocess can wait
STOP_WAIT = 10  # seconds a stopped tool, and each step of stopping it, may take to end
STOP_POLL = 0.05  # seconds between looks for a process of a stopped tool's group still running
WINDOWS = os.name == "nt"
# what ends a run from outside; Windows has no SIGHUP
STOP_SIGNALS = tuple(getattr(signal, name) for name in ("SIGTERM", "SIGHUP") if hasattr(signal, name))
DPI = 80
COLUMNS = 4  # pages per row of the contact sheet
THUMB_SCALE = 0.5  # a contact sheet page is half the size of its s-NN.png
GAP = 12  # pixels between the pages of the contact sheet and around them
SHEET_FILL = "lightgray"  # shows where a white slide ends
QA_DIR = "qa"
SLIDE_PART = re.compile(r"ppt/slides/[^/]+\.xml")
# the mark of a hidden slide, on the first tag of its part
HIDDEN = re.compile(rb"(<(?:\w+:)?sld\b[^>]*?)\s+show\s*=\s*([\"'])(?:0|false)\2")
PAGE_NAME = re.compile(r"s-[0-9]{2,}\.png")  # the names this script gives its pages
CONTACT_SHEET = "contact_sheet.png"
# the same search order as tools/soffice.py, which shipped code cannot import: PATH, $SOFFICE, then these
KNOWN_SOFFICE = (
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    r"C:\Program Files\LibreOffice\program\soffice.exe",
)
DRAWN = "drawn, not yet looked at"
NO_SOFFICE = "skipped: no LibreOffice"
NO_PDFTOPPM = "skipped: no pdftoppm"
FAILED = "failed: %s"
_PLAIN_DASHES = {0x2013: "-", 0x2014: "-"}  # stderr echoes file names, and the skill never writes a dash


class _UsageError(Exception):
    """A command-line mistake argparse found, returned to main so it too ends with the JSON summary line."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


class _Failed(Exception):
    """A step that did not work, with the reason the summary gives."""


def _runnable(candidate: str | None) -> str | None:
    # os.path.isfile, because Path.is_file raises when the system refuses to look at the path
    if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
        return candidate
    return None


def find_soffice() -> str | None:
    """The first runnable soffice from PATH, $SOFFICE, then the macOS and Windows install paths."""
    for candidate in (find_program("soffice"), os.environ.get("SOFFICE"), *KNOWN_SOFFICE):
        found = _runnable(candidate)
        if found:
            return found
    return None


def find_pdftoppm() -> str | None:
    """pdftoppm from PATH, or None."""
    return _runnable(find_program("pdftoppm"))


def thumbnail_size(size: tuple[int, int]) -> tuple[int, int]:
    """The size of a page of size pixels on the contact sheet."""
    return max(1, round(size[0] * THUMB_SCALE)), max(1, round(size[1] * THUMB_SCALE))


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="qa_render.py", description=__doc__.splitlines()[0])
    parser.add_argument("pptx", help="the deck to render")
    parser.add_argument("--out", metavar="DIR", help="the folder for qa/ and contact_sheet.png; default the deck's")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                        help="seconds allowed for the whole run, above 0 and at most %d (default %d)"
                        % (MAX_TIMEOUT, DEFAULT_TIMEOUT))
    return parser


def _say(message: str) -> None:
    print(message.translate(_PLAIN_DASHES), file=sys.stderr)


def _report(code: int, visual_check: str, slides: int | None = None, pages: int | None = None,
            images: list[str] | None = None, contact_sheet: str | None = None, error: str | None = None) -> int:
    print(json.dumps({"ok": code == 0, "visual_check": visual_check.translate(_PLAIN_DASHES), "slides": slides,
                      "pages": pages, "images": images or [], "contact_sheet": contact_sheet,
                      "error": error.translate(_PLAIN_DASHES) if error else None}))
    return code


def _input_error(message: str) -> int:
    _say("qa_render.py: " + message)
    return _report(2, FAILED % message, error=message)


def _problem(args: argparse.Namespace) -> str | None:
    if not 0 < args.timeout <= MAX_TIMEOUT:  # also false for nan and inf
        return "--timeout must be a number of seconds above 0 and at most %d" % MAX_TIMEOUT
    if not is_file(Path(args.pptx)):
        return "no such file: %s" % args.pptx
    if args.out and exists(Path(args.out)) and not is_dir(Path(args.out)):
        return "--out must be a folder: %s" % args.out
    out = Path(args.out) if args.out else Path(args.pptx).parent
    if in_skill_folder(out):
        return "%s is inside the skill folder; name another folder with --out" % out
    return None


def _slide_count(pptx: Path) -> int:
    from pptx import Presentation
    return len(Presentation(str(pptx)).slides)


def _start(argv: list[str]) -> subprocess.Popen:
    """The tool started in a process group of its own, so that stopping it can stop every process it starts too."""
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
    return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            encoding="utf-8", errors="replace", **group)


def _kill_windows_tree(pid: int, tool: str) -> None:
    """Stop the process pid and every process it started, with the taskkill Windows ships."""
    taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
    try:
        done = subprocess.run([taskkill, "/F", "/T", "/PID", str(pid)], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=STOP_WAIT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        _say("qa_render.py: the processes %s started could not be stopped (%s)" % (tool, type(exc).__name__))
        return
    if done.returncode != 0:
        _say("qa_render.py: taskkill stopped with exit %d while stopping %s" % (done.returncode, tool))


def _wait_for_group(group: int, tool: str) -> None:
    """Wait, at most STOP_WAIT seconds, until no process of the group is left."""
    end = time.monotonic() + STOP_WAIT
    while time.monotonic() < end:
        try:
            os.killpg(group, 0)
        except ProcessLookupError:
            return
        except PermissionError:
            pass  # macOS: every process left has ended but is not yet reaped, so the group is still ending
        time.sleep(STOP_POLL)
    _say("qa_render.py: a process %s started was still running %d s after it was stopped" % (tool, STOP_WAIT))


def _stop(proc: subprocess.Popen, tool: str) -> None:
    """Stop the tool and every process it started, and wait for them to end, so that none is left running or still
    writing into the temporary folder when that is removed."""
    if WINDOWS:
        _kill_windows_tree(proc.pid, tool)
        proc.kill()
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # the group start_new_session made, named by the tool's pid
        except ProcessLookupError:
            pass  # every process of the group has ended already
        except PermissionError:
            pass  # macOS: every process of the group has ended but is not yet reaped; _wait_for_group waits for that
    try:
        proc.communicate(timeout=STOP_WAIT)
    except subprocess.TimeoutExpired:
        _say("qa_render.py: %s did not end within %d s of being stopped" % (tool, STOP_WAIT))
        return
    if not WINDOWS:
        _wait_for_group(proc.pid, tool)


def _run(argv: list[str], tool: str, deadline: float, timeout: float) -> None:
    """Run a tool with what is left of the run's time; when that runs out, the tool and all it started are stopped."""
    remaining = deadline - time.monotonic()
    timed_out = _Failed("%s timed out: the run took longer than %g s and was stopped; run qa_render again with a "
                        "larger --timeout" % (tool, timeout))
    if remaining <= 0:
        raise timed_out
    with _start(argv) as proc:
        try:
            _, stderr = proc.communicate(timeout=remaining)
        except subprocess.TimeoutExpired:
            _stop(proc, tool)
            raise timed_out from None
        except BaseException:  # an interrupted run stops the tool too, as subprocess.run does
            _stop(proc, tool)
            raise
    if proc.returncode != 0:
        lines = [line.strip() for line in stderr.splitlines() if line.strip()]
        raise _Failed("%s stopped with exit %d: %s" % (tool, proc.returncode, lines[-1] if lines else "no message"))


def _copy_with_every_slide(pptx: Path, target: Path) -> None:
    """A copy of the deck that shows the slides the deck hides, which soffice would leave out of the PDF."""
    with zipfile.ZipFile(pptx) as deck:
        shown = {name: HIDDEN.sub(rb"\1", deck.read(name), count=1) for name in deck.namelist()
                 if SLIDE_PART.fullmatch(name) and HIDDEN.search(deck.read(name))}
        if not shown:
            shutil.copyfile(pptx, target)
            return
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as copy:
            for part in deck.infolist():
                copy.writestr(part, shown.get(part.filename) or deck.read(part.filename))


def _to_pdf(soffice: str, pptx: Path, work: Path, deadline: float, timeout: float) -> Path:
    """The deck converted to PDF in work, by soffice running headless with a new profile in work. soffice names the PDF
    after the file it is given, so it gets a copy under a fixed name: a link or a very long name cannot mislead it."""
    folder, source = work / "pdf", work / "deck.pptx"
    _copy_with_every_slide(pptx, source)
    argv = [soffice, "--headless", "-env:UserInstallation=" + (work / "profile").as_uri(), "--convert-to", "pdf",
            "--outdir", str(folder), str(source)]
    _run(argv, "LibreOffice", deadline, timeout)
    pdf = folder / "deck.pdf"
    if not pdf.is_file():
        raise _Failed("LibreOffice wrote no PDF")
    return pdf


def _page_count(pdf: Path) -> int:
    from ucd.extract.pdf import load_pypdf
    try:
        return len(load_pypdf().PdfReader(str(pdf)).pages)
    except Exception as exc:  # noqa: BLE001 - pypdf raises many kinds of error for a PDF it cannot read
        raise _Failed("the PDF LibreOffice wrote cannot be read (%s)" % type(exc).__name__) from None


def _rasterise(pdftoppm: str, pdf: Path, work: Path, deadline: float, timeout: float) -> list[Path]:
    """Each page of the PDF as a PNG at DPI, in page order."""
    folder = work / "png"
    folder.mkdir()
    _run([pdftoppm, "-png", "-r", str(DPI), str(pdf), str(folder / "page")], "pdftoppm", deadline, timeout)
    # pdftoppm names the pages page-N.png, padding N to one width only on longer documents
    return sorted(folder.glob("page-*.png"), key=lambda path: int(path.stem.rsplit("-", 1)[1]))


def _contact_sheet(pages: list[Path], target: Path) -> None:
    """The pages at THUMB_SCALE, COLUMNS to a row with GAP pixels between and around them, saved to target."""
    from PIL import Image
    with Image.open(pages[0]) as first:
        cell = thumbnail_size(first.size)
    rows = math.ceil(len(pages) / COLUMNS)
    sheet = Image.new("RGB", (COLUMNS * cell[0] + (COLUMNS + 1) * GAP, rows * cell[1] + (rows + 1) * GAP), SHEET_FILL)
    for k, path in enumerate(pages):
        with Image.open(path) as page:
            thumb = page.convert("RGB").resize(cell, Image.Resampling.LANCZOS)
        sheet.paste(thumb, (GAP + (k % COLUMNS) * (cell[0] + GAP), GAP + (k // COLUMNS) * (cell[1] + GAP)))
    sheet.save(target, "PNG")


def _publish(pages: list[Path], sheet: Path, out: Path) -> list[str]:
    """Put the sheet into out, then the pages into out/qa as s-NN.png in place of those an earlier run left. The sheet
    is copied beside its place and then takes it in one step: an old sheet that cannot be written, or that links to
    another file, is replaced and not written into, and a folder of its name is an error."""
    qa = out / QA_DIR
    qa.mkdir(parents=True, exist_ok=True)
    part = out / (".%s.%d.part" % (CONTACT_SHEET, os.getpid()))
    try:
        shutil.copyfile(sheet, part)
        os.replace(part, out / CONTACT_SHEET)
    finally:
        part.unlink(missing_ok=True)
    for old in qa.iterdir():
        if PAGE_NAME.fullmatch(old.name):
            old.unlink()
    images = []
    for number, page in enumerate(pages, start=1):
        target = qa / ("s-%02d.png" % number)
        shutil.move(str(page), str(target))
        images.append(str(target))
    return images


def _steps(soffice: str, pptx: Path, work: Path, out: Path, slides: int, timeout: float) -> dict:
    """Convert, count, draw and lay out the pages in work, and move the images into out; returns the arguments of the
    summary line."""
    deadline = time.monotonic() + timeout
    pages = None
    try:
        pdf = _to_pdf(soffice, pptx, work, deadline, timeout)
        pages = _page_count(pdf)
        if pages != slides:
            raise _Failed("the PDF has %d pages for the deck's %d slides" % (pages, slides))
        pdftoppm = find_pdftoppm()
        if pdftoppm is None:
            _say("qa_render.py: pdftoppm was not found, so no slide images were drawn")
            return {"code": 3, "visual_check": NO_PDFTOPPM, "slides": slides, "pages": pages}
        drawn = _rasterise(pdftoppm, pdf, work, deadline, timeout)
        if len(drawn) != slides:
            raise _Failed("pdftoppm drew %d pages for the deck's %d slides" % (len(drawn), slides))
        sheet = work / CONTACT_SHEET
        try:
            _contact_sheet(drawn, sheet)
        except (OSError, ValueError) as exc:
            raise _Failed("the contact sheet could not be made (%s)" % exc) from None
        images = _publish(drawn, sheet, out)
    except _Failed as exc:
        _say("qa_render.py: %s" % exc)
        return {"code": 1, "visual_check": FAILED % exc, "slides": slides, "pages": pages, "error": str(exc)}
    return {"code": 0, "visual_check": DRAWN, "slides": slides, "pages": pages, "images": images,
            "contact_sheet": str(out / CONTACT_SHEET)}


def _render(soffice: str, pptx: Path, out: Path, slides: int, timeout: float) -> int:
    """Run the steps in a temporary folder and print the summary only once that folder is removed, so the summary
    stays the last stdout line; a folder that cannot be removed is said on stderr."""
    temporary = tempfile.TemporaryDirectory(prefix="qa-render-", ignore_cleanup_errors=True)
    try:
        outcome = _steps(soffice, pptx, Path(temporary.name), out, slides, timeout)
    finally:
        temporary.cleanup()
        if Path(temporary.name).exists():
            _say("qa_render.py: the temporary folder %s could not be removed" % temporary.name)
    return _report(**outcome)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        _say(parser.format_usage().rstrip())
        return _input_error(str(exc))
    try:
        problem = _problem(args)
    except OSError as exc:  # the system refuses to look at a path: a locked folder, or a name too long
        problem = "cannot look at %s: %s" % (exc.filename, exc.strerror or exc)
    if problem:
        return _input_error(problem)
    soffice = find_soffice()
    if soffice is None:
        _say("qa_render.py: LibreOffice (soffice) was not found, so the deck was not rendered")
        return _report(3, NO_SOFFICE)
    pptx = Path(args.pptx)
    try:
        slides = _slide_count(pptx)
    except ImportError as exc:  # not the deck's fault
        return _input_error("the package %s does not import; run check_env.py" % (exc.name or exc))
    except Exception as exc:  # noqa: BLE001 - python-pptx raises many kinds of error for a file it cannot open
        return _input_error("cannot open the deck %s (%s)" % (pptx, type(exc).__name__))
    if not slides:
        return _input_error("the deck %s has no slides" % pptx)
    out = Path(args.out) if args.out else pptx.parent
    try:
        return _render(soffice, pptx, out, slides, args.timeout)
    except OSError as exc:
        reason = "cannot write the images: %s: %s" % (exc.filename2 or exc.filename or out, exc.strerror or exc)
        _say("qa_render.py: %s" % reason)
        return _report(1, FAILED % reason, slides, error=reason)


def _end(number: int, frame: FrameType | None) -> NoReturn:
    for other in STOP_SIGNALS:  # a second signal must not cut the clean-up short
        signal.signal(other, signal.SIG_IGN)
    sys.exit(128 + number)


def _catch_stop_signals() -> None:
    """Turn a stop signal into an exit, so that _run stops the tool, whose own group the signal does not reach, and
    _render removes the temporary folder. One the caller has set to be ignored, as nohup does, stays ignored."""
    for number in STOP_SIGNALS:
        if signal.getsignal(number) == signal.SIG_DFL:
            signal.signal(number, _end)


if __name__ == "__main__":
    _catch_stop_signals()
    sys.exit(main())
