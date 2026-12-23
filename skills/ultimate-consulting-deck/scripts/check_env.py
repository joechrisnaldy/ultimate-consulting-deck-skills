"""Report what this machine offers the skill as one JSON line. It never installs anything.

    python -I scripts/check_env.py

The line holds python, the running version; packages, the version of each of pptx, PIL, xlsxwriter and lxml that
imports, or null for one that does not; vendored_pypdf, the version of the bundled pypdf that
ucd.extract.pdf.load_pypdf loads, or null when it does not load; soffice and pdftoppm, the path of each tool found as
qa_render.py finds it, or null (both are optional: without them the deck is not visually checked); output_dir, the
OUTPUT_DIR the outputs go to, or null when it is not set and they go to the current folder; and skill_dir_writable,
whether the skill folder could be written, which the skill itself never does. ok is true when the Python is 3.10 or
newer, every package imports and the bundled pypdf loads. Exit codes: 0 ok, 1 not ok, 2 usage error.

It also runs on Python 3.7 to 3.9, to report that they are too old rather than fail on them. So its annotations, and
those of qa_render.py, which it imports, stay unevaluated: there `str | None` is an error when a function is defined."""
from __future__ import annotations

import argparse
import importlib
import json
import os
import platform
import sys
from pathlib import Path
from typing import NoReturn

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from qa_render import find_pdftoppm, find_soffice  # noqa: E402

# each package, by the module of it that the skill uses: the top name alone also imports from a folder an uninstall left
# behind, and from an lxml or a Pillow whose compiled part is broken
PACKAGES = {"pptx": "pptx.presentation", "PIL": "PIL.Image", "xlsxwriter": "xlsxwriter.workbook", "lxml": "lxml.etree"}
MIN_PYTHON = (3, 10)
NEWEST_PYTHON = "3.14"  # the newest one that every pinned package installs on
SKILL_DIR = Path(__file__).resolve().parents[1]
UNKNOWN = "unknown"  # a package that imports but gives no version
_PLAIN_DASHES = {0x2013: "-", 0x2014: "-"}  # an import error can quote a path, and the skill never writes a dash


class _UsageError(Exception):
    """A command-line mistake argparse found, returned to main so it too ends with the JSON summary line."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


def _version(name: str) -> str | None:
    """The version of the package that imports under name, or None, with the reason on stderr, when it does not."""
    try:
        importlib.import_module(PACKAGES[name])
    except Exception as exc:  # noqa: BLE001 - a broken install can fail its import with any error
        reason = " ".join(str(exc).translate(_PLAIN_DASHES).split())
        print("check_env.py: the package %s does not import (%s: %s)" % (name, type(exc).__name__, reason),
              file=sys.stderr)
        return None
    return str(getattr(sys.modules[name], "__version__", UNKNOWN))


def _vendored_pypdf() -> str | None:
    """The version of the bundled pypdf, or None when load_pypdf raises."""
    try:
        from ucd.extract.pdf import load_pypdf
        return str(load_pypdf().__version__)
    except Exception:  # noqa: BLE001 - a missing or replaced copy can fail with any error
        return None


def environment() -> dict:
    packages = {name: _version(name) for name in PACKAGES}
    pypdf = _vendored_pypdf()
    ok = sys.version_info[:2] >= MIN_PYTHON and None not in packages.values() and pypdf is not None
    return {"python": platform.python_version(), "ok": ok, "packages": packages, "vendored_pypdf": pypdf,
            "soffice": find_soffice(), "pdftoppm": find_pdftoppm(), "output_dir": os.environ.get("OUTPUT_DIR") or None,
            "skill_dir_writable": os.access(SKILL_DIR, os.W_OK)}


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog="check_env.py", description=__doc__.splitlines()[0])
    try:
        parser.parse_args(argv)
    except _UsageError as exc:
        print(parser.format_usage().rstrip(), file=sys.stderr)
        print(json.dumps({"ok": False, "error": "check_env.py: %s" % exc}))
        return 2
    if sys.version_info[:2] < MIN_PYTHON:
        print("check_env.py: the skill needs Python %d.%d to %s, and this is Python %s"
              % (*MIN_PYTHON, NEWEST_PYTHON, platform.python_version()), file=sys.stderr)
    found = environment()
    if found["vendored_pypdf"] is None:
        print("check_env.py: the bundled pypdf in scripts/_vendor does not load", file=sys.stderr)
    print(json.dumps(found))
    return 0 if found["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
