"""Extract the text and pictures of each input into a work folder, each file read in its own time-limited process.

    python -I scripts/extract.py <file>... --work <dir> [--timeout 120]

Writes <work>/inputs/in-N.txt, <work>/media/in-N-*.png and <work>/inventory.json. PDF, PPTX, TXT, MD and CSV files
are read. Any other kind, a locked PDF, or a file whose reading runs past the timeout gets a warning in the inventory
instead of text. A work folder whose inventory.json this script did not write is refused, and so is one inside the
skill folder. Diagnostics go to stderr; the last stdout line is a one-line JSON summary. Exit codes: 0 done (warnings
alone exit 0), 2 usage or input error, 143 when a SIGTERM stopped the run, 129 when a SIGHUP did."""
import argparse
import json
import os
import signal
import sys
from pathlib import Path
from typing import NoReturn

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ucd.extract.run import PLAIN_DASHES, run_all  # noqa: E402
from ucd.places import exists, in_skill_folder, is_dir, is_file  # noqa: E402

DEFAULT_TIMEOUT = 120  # seconds for each file
MAX_TIMEOUT = 86400  # a day, well inside what subprocess can wait: poll takes a C int of ms, about 24.8 days
OWN_FOLDERS = ("inputs", "media")  # what a run rewrites inside --work
INVENTORY = "inventory.json"  # and the list of what it read
# what ends a run from outside; Windows has no SIGHUP
STOP_SIGNALS = tuple(getattr(signal, name) for name in ("SIGTERM", "SIGHUP") if hasattr(signal, name))


class _UsageError(Exception):
    """A command-line mistake argparse found, returned to main so it too ends with the JSON summary line."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="extract.py", description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="+", metavar="file", help="an input: PDF, PPTX, TXT, MD or CSV")
    parser.add_argument("--work", required=True, help="the folder to write inputs/, media/ and inventory.json in")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                        help="seconds allowed for each file, above 0 and at most %d (default %d)"
                        % (MAX_TIMEOUT, DEFAULT_TIMEOUT))
    return parser


def _say(message: str) -> None:
    print(message.translate(PLAIN_DASHES), file=sys.stderr)


def _failed(message: str) -> None:
    print(json.dumps({"ok": False, "inputs": 0, "with_text": 0, "warnings": 0, "inventory": None, "error": message}))


def _input_error(message: str) -> int:
    _say(message)
    _failed(message)
    return 2


def _inside(path: Path, folder: Path) -> bool:
    """Whether path, or the file it links to, is somewhere inside folder. Folders are compared by identity, so a link or
    another letter case does not hide one."""
    parents = {*(path.parent.resolve() / path.name).parents, *path.resolve().parents}
    return is_dir(folder) and any(parent.samefile(folder) for parent in parents)


def _is_inventory(path: Path) -> bool:
    """Whether the file holds what a run of this script writes: {"inputs": [...]}."""
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(found, dict) and isinstance(found.get("inputs"), list)


def _inventory_problem(files: list[str], inventory: Path) -> str | None:
    if not os.path.lexists(inventory):
        return None
    if not _is_inventory(inventory):
        return "%s is not one this script wrote, and a run would replace it; give another --work folder" % inventory
    if any(Path(name).samefile(inventory) for name in files):
        return "%s is the work folder's own list, which this run rewrites; it is no input" % inventory
    return None


def _path_problem(files: list[str], work: Path) -> str | None:
    missing = [name for name in files if not is_file(Path(name))]
    if missing:
        return "no such file: %s" % ", ".join(missing)
    if exists(work) and not is_dir(work):
        return "--work must be a folder: %s" % work
    if in_skill_folder(work):
        return "%s is inside the skill folder; give another --work folder" % work
    for folder in OWN_FOLDERS:
        ours = [name for name in files if _inside(Path(name), work / folder)]
        if ours:
            return ("%s: inside the work folder's own %s/, which this run rewrites; copy it to another place and "
                    "extract the copy" % (", ".join(ours), folder))
    return _inventory_problem(files, work / INVENTORY)


def _problem(args: argparse.Namespace) -> str | None:
    if not 0 < args.timeout <= MAX_TIMEOUT:  # also false for nan and inf
        return "--timeout must be a number of seconds above 0 and at most %d" % MAX_TIMEOUT
    if not args.work.strip():
        return "--work needs a folder path"
    try:
        return _path_problem(args.files, Path(args.work))
    except OSError as exc:  # a folder that may not be searched, or a name that is too long
        return "cannot examine %s: %s" % (exc.filename, exc.strerror)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        _say(parser.format_usage().rstrip())
        return _input_error("extract.py: %s" % exc)
    problem = _problem(args)
    if problem:
        return _input_error("extract.py: %s" % problem)
    work = Path(args.work)
    try:
        inventory = run_all(args.files, work, args.timeout)
    except OSError as exc:
        return _input_error("extract.py: cannot write in the work folder %s: %s" % (work, exc.strerror or exc))
    entries = inventory["inputs"]
    for entry in entries:
        for warning in entry["warnings"]:
            _say("WARN %s %s: %s" % (entry["id"], entry["file"], warning))
    print(json.dumps({"ok": True, "inputs": len(entries), "with_text": sum(1 for e in entries if e["text_path"]),
                      "warnings": sum(len(e["warnings"]) for e in entries),
                      "inventory": str(work / INVENTORY)}))
    return 0


def _stop(signum: int, frame: object) -> NoReturn:
    """End on a stop signal, as from a tool's time limit, like any error: the reader is stopped, its staging folder
    removed and the summary line printed."""
    for other in STOP_SIGNALS:  # a second signal must not cut the clean-up short
        signal.signal(other, signal.SIG_IGN)
    try:
        _failed("extract.py was stopped before it finished")
        sys.stdout.flush()
    except OSError:  # a closed terminal takes no more output
        sys.stdout = None
    sys.exit(128 + signum)


if __name__ == "__main__":
    for number in STOP_SIGNALS:
        if signal.getsignal(number) == signal.SIG_DFL:  # one set to be ignored, as nohup does, stays ignored
            signal.signal(number, _stop)
    sys.exit(main())
