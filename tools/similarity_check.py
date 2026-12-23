"""List the runs of 8 or more words that a Word document shares with the prose of a folder.

    python -I tools/similarity_check.py <docx_path> <dir>

The prose is every .md file under <dir>, and the docstrings and comments of every .py file under it; folders named
_vendor or __pycache__ are left out. The document's text comes from its body, notes, headers, footers and comments.
Words are compared in lower case with the punctuation between them ignored, so new line breaks or commas do not hide
a copy. Each shared run is printed with its file and line, and the last line of stdout is the count, such as
"0 shared runs". What was compared, and what was not, goes to stderr. Exit 0 when nothing is shared, 1 when something
is, 2 when the document or the folder cannot be read or holds nothing to compare. Reads local files only and writes
none."""
import argparse
import ast
import io
import re
import sys
import tokenize
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

RUN = 8  # words
LEFT_OUT = {"_vendor", "__pycache__"}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TEXT_PARTS = re.compile(r"word/(document|footnotes|endnotes|comments|header\d*|footer\d*)\.xml")
BREAKS = {W + "p", W + "tab", W + "br", W + "cr", W + "noBreakHyphen"}
WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
CURLY_APOSTROPHE = 0x2019


class Word(NamedTuple):
    text: str
    line: int


class Shared(NamedTuple):
    path: Path
    line: int
    text: str


class InputError(Exception):
    """The document or the folder gives nothing to compare."""


def words(text: str, first_line: int = 1) -> list[Word]:
    """The words of text in lower case, each with its line, counted from first_line."""
    found = []
    for number, line in enumerate(text.split("\n"), start=first_line):
        plain = unicodedata.normalize("NFKC", line).replace(chr(CURLY_APOSTROPHE), "'").lower()
        found += [Word(match.group(), number) for match in WORD.finditer(plain)]
    return found


def docx_text(path: Path) -> str:
    """The text of the document's parts, with a space for each paragraph, tab and line break."""
    pieces = []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if not TEXT_PARTS.fullmatch(name):
                continue
            for element in ET.fromstring(archive.read(name)).iter():
                if element.tag in BREAKS:
                    pieces.append(" ")
                elif element.tag == W + "t":
                    pieces.append(element.text or "")
            pieces.append(" ")
    return "".join(pieces)


def _docstrings(source: str) -> Iterator[tuple[str, int]]:
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            text = ast.get_docstring(node, clean=False)
            if text:
                yield text, node.body[0].lineno


def _comments(source: str) -> Iterator[tuple[str, int]]:
    """Each block of comments on consecutive lines as one text, since a sentence can run over them."""
    block: list[str] = []
    first = 0
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        if block and token.start[0] != first + len(block):
            yield "\n".join(block), first
            block = []
        first = first if block else token.start[0]
        block = block + [token.string]
    if block:
        yield "\n".join(block), first


def prose(path: Path) -> list[list[Word]]:
    """The texts of one file, each as its words."""
    try:
        source = path.read_text(encoding="utf-8")
        if path.suffix == ".md":
            return [words(source)]
        return [words(text, line) for text, line in [*_docstrings(source), *_comments(source)]]
    except (SyntaxError, ValueError) as exc:  # Python's own message does not name the file
        raise InputError("%s: %s" % (path, exc)) from exc


def _grams(found: list[Word]) -> list[tuple[str, ...]]:
    return [tuple(word.text for word in found[i:i + RUN]) for i in range(len(found) - RUN + 1)]


def shared_runs(path: Path, known: set) -> list[Shared]:
    """The runs of path whose every RUN words in a row are in known, overlapping ones joined."""
    runs = []
    for text in prose(path):
        hits = [i for i, gram in enumerate(_grams(text)) if gram in known]
        starts = [i for i in hits if i - 1 not in hits]
        ends = [i + RUN for i in hits if i + 1 not in hits]
        runs += [Shared(path, text[start].line, " ".join(word.text for word in text[start:end]))
                 for start, end in zip(starts, ends)]
    return runs


def shipped(folder: Path) -> list[Path]:
    return [path for path in sorted(folder.rglob("*")) if path.suffix in (".md", ".py") and path.is_file()
            and not LEFT_OUT & set(path.relative_to(folder).parts)]


def compare(document: Path, folder: Path) -> list[Shared]:
    known = set(_grams(words(docx_text(document))))
    if not known:
        raise InputError("%s holds no run of %d words" % (document, RUN))
    paths = shipped(folder)
    if not paths:
        raise InputError("%s holds no .md or .py file" % folder)
    read = sum(len(_grams(text)) for path in paths for text in prose(path))
    if not read:
        raise InputError("%s holds nothing to compare: no run of %d words in a .md file, a docstring or a comment"
                         % (folder, RUN))
    print("compared %d runs of %d words with %d in %d .md and %d .py files; "
          "not compared: .json files and strings in .py"
          % (len(known), RUN, read, sum(p.suffix == ".md" for p in paths), sum(p.suffix == ".py" for p in paths)),
          file=sys.stderr)
    return [run for path in paths for run in shared_runs(path, known)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="similarity_check.py", description=__doc__.splitlines()[0])
    parser.add_argument("docx_path", type=Path, help="the Word document to compare with; it stays where it is")
    parser.add_argument("dir", type=Path, help="the folder whose .md and .py files are checked")
    args = parser.parse_args(argv)
    try:
        runs = compare(args.docx_path, args.dir)
    except (InputError, OSError, zipfile.BadZipFile, ET.ParseError, SyntaxError, UnicodeDecodeError) as exc:
        print("similarity_check.py: %s" % exc, file=sys.stderr)
        return 2
    for run in runs:
        print("%s:%d: %s" % run)
    print("%d shared runs" % len(runs))
    return 1 if runs else 0


if __name__ == "__main__":
    sys.exit(main())
