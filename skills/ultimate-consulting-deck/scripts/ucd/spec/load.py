"""Load a spec folder or a single deck.json into a read-only Spec, naming the file, line and cause of a slip."""
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from ucd.places import is_dir, is_file
from ucd.spec.freeze import freeze

SLIDE_FILE_NUMBER = re.compile(r"^(\d+)")
DATA_KEYS = ("data_points", "sources")
# a JSON string, skipped whole when searching for a bare token outside strings
JSON_STRING = r'"[^"\\]*(?:\\.[^"\\]*)*"'
# deeper than any spec needs, and shallow enough that freezing and validating never run out of stack
MAX_DEPTH = 64
# deck.json lists whose ids must be unique, with the word a repeat is reported under
ID_LISTS = (
    (("inputs",), "input"),
    (("storyline", "questions"), "question"),
    (("sections",), "section"),
    (("registers", "options"), "option"),
    (("registers", "risks"), "risk"),
    (("registers", "levers"), "lever"),
)


class SpecError(Exception):
    """A spec problem at file:line:col, with the offending line and a caret when the line is known."""

    def __init__(self, file: str, line: int, col: int, message: str, source_line: str = ""):
        super().__init__(message)
        self.file = file
        self.line = line
        self.col = col
        self.message = message
        self.source_line = source_line

    def __str__(self) -> str:
        if not self.line:
            return "%s: %s" % (self.file, self.message)
        head = "%s:%d:%d: %s" % (self.file, self.line, self.col, self.message)
        if not self.source_line:
            return head
        return "%s\n  %s\n  %s^" % (head, self.source_line, " " * max(self.col - 1, 0))


@dataclass(frozen=True)
class Spec:
    """root: the folder holding the spec. deck: everything but slides, data points and sources.
    origin maps a slide id to (file relative to root, JSON pointer of the slide inside that file)."""
    root: Path
    deck: Mapping
    slides: tuple[Mapping, ...]
    points: Mapping[str, Mapping]
    sources: Mapping[str, Mapping]
    origin: Mapping[str, tuple[str, str]]


def _likely_cause(text: str, pos: int, message: str) -> str:
    here = text[pos:pos + 1]
    before = text[:pos].rstrip()
    after = text[pos + 1:].lstrip()[:1]
    if (here and here in "}]" and before.endswith(",")) or (here == "," and after in ("}", "]")) \
            or message.startswith("Illegal trailing comma"):
        return "trailing comma before a closing bracket"
    if here == "'":
        return "single quotes; JSON needs double quotes"
    if message.startswith("Expecting ',' delimiter"):
        return "missing comma between two values"
    if message.startswith("Expecting ':' delimiter"):
        return "missing colon after a key"
    if message.startswith("Expecting property name") and (here.isalpha() or here == "_"):
        return "unquoted key; keys need double quotes"
    return ""


def _error_at(rel: str, text: str, pos: int, message: str) -> SpecError:
    """A SpecError at character pos of text, quoting that line so str() can put a caret under it."""
    line = text.count("\n", 0, pos) + 1
    col = pos - (text.rfind("\n", 0, pos) + 1) + 1
    lines = text.split("\n")  # not splitlines(): it also splits on U+2028 and U+0085, which JSON allows in strings
    source_line = lines[line - 1] if line <= len(lines) else ""
    return SpecError(rel, line, col, message, source_line.rstrip("\r"))


def _syntax_error(rel: str, text: str, exc: json.JSONDecodeError) -> SpecError:
    pos = exc.pos
    cause = _likely_cause(text, pos, exc.msg)
    if cause.startswith("trailing comma") and text[pos:pos + 1] in ("}", "]"):
        pos = len(text[:pos].rstrip()) - 1
    elif pos >= len(text):
        pos = max(len(text.rstrip()), 1)  # an error at EOF: point just after the last real token
    message = "JSON syntax error: %s" % exc.msg
    if cause:
        message += " (likely cause: %s)" % cause
    return _error_at(rel, text, pos, message)


def _token_error(rel: str, text: str, token: str, message: str) -> SpecError:
    """The parser stops at the first bad token, so its first match outside a string is the culprit."""
    pattern = re.compile(r"%s|(?<![\w.+-])%s(?![\w.])" % (JSON_STRING, re.escape(token)))
    pos = next((m.start() for m in pattern.finditer(text) if not m.group().startswith('"')), 0)
    return _error_at(rel, text, pos, message)


def _too_deep(value: Any) -> bool:
    """Whether arrays and objects nest more than MAX_DEPTH levels, walked without recursion."""
    stack = [(value, 1)]
    while stack:
        node, depth = stack.pop()
        children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else ()
        for child in children:
            if isinstance(child, (dict, list)):
                if depth >= MAX_DEPTH:
                    return True
                stack.append((child, depth + 1))
    return False


def _read_json(path: Path, root: Path) -> Any:
    rel = path.relative_to(root).as_posix()
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except OSError as exc:
        raise SpecError(rel, 0, 0, "cannot read the file: %s" % exc.strerror) from exc
    except UnicodeDecodeError as exc:
        raise SpecError(rel, 0, 0, "the file is not UTF-8 text") from exc

    def reject_constant(name: str) -> Any:
        raise _token_error(rel, text, name, "%s is not a JSON value; write a number or null" % name)

    def fits(literal: str) -> None:
        """A number past the float range would break formatting later; float() reads any length safely."""
        if not math.isfinite(float(literal)):
            shown = literal if len(literal) <= 20 else literal[:12] + "... (%d digits)" % len(literal)
            raise _token_error(rel, text, literal, "%s is too large for a number" % shown)

    def as_float(literal: str) -> float:
        fits(literal)
        return float(literal)

    def as_int(literal: str) -> int:
        fits(literal)
        return int(literal)

    try:
        value = json.loads(text, parse_constant=reject_constant, parse_float=as_float, parse_int=as_int)
    except json.JSONDecodeError as exc:
        raise _syntax_error(rel, text, exc) from exc
    except RecursionError as exc:
        raise SpecError(rel, 0, 0, "the JSON is nested too deeply to read") from exc
    if _too_deep(value):
        raise SpecError(rel, 0, 0, "the JSON is nested too deeply to read (more than %d levels)" % MAX_DEPTH)
    return value


def _object(value: Any, rel: str) -> dict:
    if not isinstance(value, dict):
        raise SpecError(rel, 0, 0, "the file must hold one JSON object")
    return value


def _slide_files(slides_dir: Path, root: Path) -> list:
    try:  # listed with iterdir, which raises when the folder cannot be read; glob would return nothing
        paths = sorted(p for p in slides_dir.iterdir() if p.name.endswith(".json"))
    except OSError as exc:
        raise SpecError("slides", 0, 0, "cannot read the folder: %s" % (exc.strerror or exc)) from exc
    numbered = {}
    for path in paths:
        rel = path.relative_to(root).as_posix()
        match = SLIDE_FILE_NUMBER.match(path.stem)
        if not match:
            raise SpecError(rel, 0, 0, "a slide file name must start with its number, such as 03.json")
        number = int(match.group(1))
        if number in numbered:
            raise SpecError(rel, 0, 0, "%s and %s have the same number %d"
                            % (numbered[number].relative_to(root).as_posix(), rel, number))
        numbered[number] = path
    return [numbered[n] for n in sorted(numbered)]


def _read_folder(root: Path) -> tuple:
    """The merged document, each slide's (file, pointer), and the file that held each data key."""
    deck = _object(_read_json(root / "deck.json", root), "deck.json")
    held = {}
    data_path = root / "data.json"
    if is_file(data_path):
        for key, value in _object(_read_json(data_path, root), "data.json").items():
            if key not in DATA_KEYS:
                raise SpecError("data.json", 0, 0, "data.json holds only %s; move %r to deck.json"
                                % (" and ".join(DATA_KEYS), key))
            if key in deck:
                raise SpecError("data.json", 0, 0, "%r is in deck.json and in data.json; keep it in one" % key)
            deck[key] = value
            held[key] = "data.json"
    slides_dir = root / "slides"
    files = _slide_files(slides_dir, root) if is_dir(slides_dir) else []
    slides = []
    where = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        slides.append(_object(_read_json(path, root), rel))
        where.append((rel, ""))
    if slides and "slides" in deck:
        raise SpecError("deck.json", 0, 0, "slides are in deck.json and in slides/; keep them in one place")
    if not slides:
        slides = deck.get("slides", [])
        if not isinstance(slides, list):
            raise SpecError("deck.json", 0, 0, "'slides' must be a list")
        where = [("deck.json", "/slides/%d" % i) for i in range(len(slides))]
    deck["slides"] = slides
    return deck, where, held


def _single_file_root(path: Path) -> Path:
    """The folder of a single-file spec. It must be a deck.json with no slides/ or data.json beside it, so the
    folder alone rebuilds the same document."""
    if path.name != "deck.json":
        raise SpecError(path.name, 0, 0, "a single-file spec must be named deck.json")
    root = path.parent
    if is_dir(root / "slides") or is_file(root / "data.json"):
        raise SpecError("deck.json", 0, 0, "this deck.json sits beside slides/ or data.json, so it is part of a "
                                           "spec folder; pass the folder instead")
    return root


def _read(path: Path) -> tuple:
    """The merged document, each slide's place and each data key's file, then the spec's root folder. A path the
    system refuses to examine is a SpecError naming it and the system's reason, never an OSError."""
    path = Path(path)
    try:
        if is_dir(path):
            return _read_folder(path) + (path,)
        if is_file(path):
            root = _single_file_root(path)
            return _read_folder(root) + (root,)
    except OSError as exc:
        raise SpecError(str(exc.filename or path), 0, 0, "cannot read the spec: %s" % (exc.strerror or exc)) from exc
    raise SpecError(str(path), 0, 0, "no such spec folder or deck.json")


def read_document(path: Path) -> dict:
    """The merged plain document: deck.json, data.json and the slides in number order.

    A single-file spec is accepted only as a deck.json standing alone in its folder, so read_document(spec.root)
    always rebuilds the document load_spec froze; run_checks validates that document."""
    return _read(path)[0]


def _by_id(items: Any, key: str, file: str) -> dict:
    """Index a list of objects by id; a repeated id is an error, never a silent overwrite."""
    result = {}
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            if item["id"] in result:
                raise SpecError(file, 0, 0, "%s id %r is used more than once" % (key, item["id"]))
            result[item["id"]] = item
    return result


def _dig(document: dict, keys: tuple) -> Any:
    """The value under keys, or None when a step on the way is not an object."""
    node: Any = document
    for key in keys:
        node = node.get(key) if isinstance(node, dict) else None
    return node


def _place(place: tuple) -> str:
    """A slide's file, plus its pointer when the file holds every slide."""
    file, pointer = place
    return "%s at %s" % (file, pointer) if pointer else file


def _slide_origins(slides: list, where: list) -> dict:
    origin = {}
    for slide, place in zip(slides, where):
        sid = slide.get("id") if isinstance(slide, dict) else None
        if not isinstance(sid, str) or not sid:
            continue  # the schema reports a missing or non-string id, and it runs first
        if sid in origin:
            raise SpecError(place[0], 0, 0, "slide id %r is used in %s and in %s"
                            % (sid, _place(origin[sid]), _place(place)))
        origin[sid] = place
    return origin


def load_spec(path: Path) -> Spec:
    """Load a spec folder (deck.json, slides/NN*.json, data.json) or a single deck.json."""
    document, where, held, root = _read(path)
    origin = _slide_origins(document["slides"], where)
    for keys, noun in ID_LISTS:
        _by_id(_dig(document, keys), noun, "deck.json")
    deck = {k: v for k, v in document.items() if k != "slides" and k not in DATA_KEYS}
    return Spec(
        root=root,
        deck=freeze(deck),
        slides=freeze(document["slides"]),
        points=freeze(_by_id(document.get("data_points"), "data point", held.get("data_points", "deck.json"))),
        sources=freeze(_by_id(document.get("sources"), "source", held.get("sources", "deck.json"))),
        origin=freeze(origin),
    )
