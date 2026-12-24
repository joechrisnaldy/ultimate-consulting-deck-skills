"""Change one field of a spec file, then check the slide it is on.

    python -I scripts/spec_edit.py <file> <json-pointer> <json-value>
    python -I scripts/spec_edit.py harbour/slides/03.json /title '"Leasing keeps the choice open until the rules settle"'

file is the deck.json, the data.json or a file in slides/ of a spec folder. The pointer names a field that exists, a
new key of an object that exists, or, with - as its last part, a new item at the end of a list, as in /footnotes/-.
The value is JSON, so a string keeps its double quotes. The file is replaced in one step: it holds either the old
document or the whole new one, never a part. Edits made at the same time wait for each other, and a file that writes one
key twice is refused, because only the last of the two would be kept. The field is changed even when the checks then
find problems.

What follows is check.py's own output for the slide (check.py --slide), or for the whole deck when the field is not on
one slide, or is a whole slide or its role, section, status or tests, or the body of a slide with an issue_tree, which
rules on the whole deck read: the findings on stderr and the one-line JSON summary as the last stdout line. Exit codes:
0 changed and no fail-level finding there; 1 changed, with fail-level findings; 2 a usage or input error, which leaves
the file as it was, or a change after which check.py cannot load the spec, in which case stderr says the field was
changed."""
import argparse
import contextlib
import json
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NoReturn

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check  # noqa: E402
from ucd.places import in_skill_folder, is_file  # noqa: E402

_PLAIN_DASHES = {0x2013: "-", 0x2014: "-"}  # stderr echoes the arguments, and the skill never writes a dash
LIST_INDEX = re.compile(r"0|[1-9][0-9]{0,8}")
LIST_END = "-"
DECK_FIELDS = ("role", "section", "status", "tests")  # fields of a slide that rules on the whole deck read: U-C1, U-D2
VALUE_ADVICE = "a string needs its double quotes, inside single quotes in the shell, as in '\"New title\"'"


class EditError(Exception):
    """An edit that cannot be made; nothing was written."""


class _UsageError(Exception):
    """A command-line mistake argparse found, returned to main so it too ends with the JSON summary line."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="spec_edit.py", description=__doc__.splitlines()[0])
    parser.add_argument("file", help="the deck.json, the data.json or a file in slides/ of a spec folder")
    parser.add_argument("pointer", help="the field to change, as a JSON pointer such as /title or /body/items/0/text")
    parser.add_argument("value", help="the new value as JSON, such as '\"New title\"', 12.5 or true")
    return parser


def _say(message: str) -> None:
    print(message.translate(_PLAIN_DASHES), file=sys.stderr)


def _input_error(message: str) -> int:
    _say(message)
    print(json.dumps({"ok": False, "error": message}))
    return 2


def _spec_root(path: Path) -> Path:
    """The spec folder that path is a file of."""
    if not is_file(path):
        raise EditError("no such file: %s" % path)
    root = None
    if path.name in ("deck.json", "data.json"):
        root = path.parent
    elif path.parent.name == "slides" and path.suffix == ".json":
        root = path.parent.parent
    if root is None or not is_file(root / "deck.json"):
        raise EditError("%s is not part of a spec folder; give its deck.json, its data.json or a file in its slides/"
                        % path)
    return root


def _value(text: str) -> Any:
    try:
        value = json.loads(text)
        json.dumps(value, allow_nan=False)  # json.loads takes NaN and Infinity, and reads 1e999 as infinity
    except (ValueError, RecursionError) as exc:
        raise EditError("%r is not a JSON value: %s; %s" % (text, exc, VALUE_ADVICE)) from exc
    return value


def _document(path: Path, data: bytes) -> Any:
    def once(pairs: list[tuple[str, Any]]) -> dict:
        keys = [key for key, _ in pairs]
        twice = next((key for key in keys if keys.count(key) > 1), None)
        if twice is not None:
            raise EditError("%s holds the key %r twice in one object, and an edit would drop the first of the two; "
                            "take one of them out by hand" % (path, twice))
        return dict(pairs)

    try:
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=once)
    except (ValueError, RecursionError) as exc:
        raise EditError("%s does not hold JSON that can be read: %s; run check.py on the spec, which shows the line"
                        % (path, exc)) from exc


def _keys(pointer: str) -> list[str]:
    if not pointer.startswith("/"):
        raise EditError("the pointer must start with a slash and name a field, such as /title, not %r" % pointer)
    return [key.replace("~1", "/").replace("~0", "~") for key in pointer[1:].split("/")]


def _index(items: list, key: str, last: bool, where: str) -> int:
    """The position key names in items; the end of the list, for a new item, when it is the pointer's last part."""
    if last and key == LIST_END:
        return len(items)
    if not LIST_INDEX.fullmatch(key) or int(key) >= len(items):
        raise EditError("there is nothing at %s: the list has %d items, counted from 0%s"
                        % (where, len(items), "; use - to add one at its end" if last else ""))
    return int(key)


def _changed(node: Any, keys: list[str], value: Any, base: str = "") -> Any:
    """A copy of node with value at keys; the pointer base names node in the document."""
    key, rest = keys[0], keys[1:]
    where = "%s/%s" % (base, key.replace("~", "~0").replace("/", "~1"))
    if isinstance(node, list):
        k = _index(node, key, not rest, where)
        return node[:k] + [_changed(node[k], rest, value, where) if rest else value] + node[k + 1:]
    if not isinstance(node, dict):
        raise EditError("%s is a single value, so nothing is below it" % (base or "the document"))
    if rest and key not in node:
        raise EditError("there is nothing at %s; add it first" % where)
    return {**node, key: _changed(node[key], rest, value, where) if rest else value}


def _slide_field(root: Path, path: Path, document: Any, keys: list[str]) -> tuple[dict, str]:
    """The slide the field at keys is on and the slide's own field that holds it; an empty slide for a field on none."""
    slide, field = {}, keys[0]
    if path.parent != root:
        slide = document
    elif path.name == "deck.json" and keys[0] == "slides" and len(keys) > 2 and isinstance(document["slides"], list):
        slide, field = document["slides"][int(keys[1])], keys[2]
    return (slide if isinstance(slide, dict) else {}), field


def _slide_id(root: Path, path: Path, documents: tuple[Any, Any], keys: list[str]) -> str | None:
    """The id of the slide to check, given the document before and after the change: the one the changed field is on.
    None, for the whole deck, when the field is on no slide, is a whole slide or is one of DECK_FIELDS, when it is in
    the body of a slide that draws the issue tree before or after, or when the slide has no id."""
    (before, _), (after, field) = (_slide_field(root, path, document, keys) for document in documents)
    drawn = json.dumps([before.get("body"), after.get("body")]) if field == "body" else ""
    slide_id = None if field in DECK_FIELDS or '"issue_tree"' in drawn else after.get("id")
    return slide_id if isinstance(slide_id, str) and slide_id else None


@contextlib.contextmanager
def _lock(folder: Path) -> Iterator[None]:
    """Make edits of the files in folder wait for each other, with a lock on the folder, which leaves no file behind.
    Where that cannot be had, as on Windows, nothing is held, and _replace refuses a file that changed meanwhile."""
    handle = None
    try:
        if fcntl is not None:
            handle = os.open(folder, os.O_RDONLY)
            fcntl.flock(handle, fcntl.LOCK_EX)
    except OSError:
        pass  # a file system without such locks
    try:
        yield
    finally:
        if handle is not None:
            os.close(handle)  # which gives the lock back


def _replace(path: Path, old: bytes, data: bytes) -> None:
    """Write data to a temp file beside path, then put it in path's place in one step, with path's permissions, if path
    still holds old. The temp file's name does not end in .json, so a loader never takes it for a slide."""
    handle, name = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=path.parent)
    temp = Path(name)
    try:
        with open(handle, "wb") as out:
            out.write(data)
        shutil.copymode(path, temp)
        if path.read_bytes() != old:
            raise EditError("%s was changed while this edit was being made, and is left as it is; run the edit again"
                            % path)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def edit(file: str, pointer: str, text: str) -> tuple[Path, str | None]:
    """Make the change; the spec folder and the id of the slide the field is on, if it is on one."""
    path = Path(os.path.abspath(file))
    root = _spec_root(path)
    if in_skill_folder(root) or in_skill_folder(path.resolve().parent):
        raise EditError("%s is inside the skill folder; new_spec.py makes a spec of your own to edit" % path)
    keys, value = _keys(pointer), _value(text)
    target = path.resolve()  # so a link to the file stays a link
    with _lock(target.parent):  # from before the read, so that no other edit is lost
        old = target.read_bytes()
        before = _document(path, old)
        document = _changed(before, keys, value)
        try:
            data = (json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
        except (ValueError, RecursionError) as exc:
            raise EditError("%s cannot be written as JSON: %s" % (path, exc)) from exc
        _replace(target, old, data)
    return root, _slide_id(root, path, (before, document), keys)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        print(parser.format_usage(), end="", file=sys.stderr)
        return _input_error("spec_edit.py: %s" % exc)
    try:
        root, slide_id = edit(args.file, args.pointer, args.value)
    except EditError as exc:
        return _input_error("spec_edit.py: %s" % exc)
    except OSError as exc:
        return _input_error("spec_edit.py: cannot change %s: %s" % (args.file, exc.strerror or exc))
    _say("spec_edit.py: changed %s in %s" % (args.pointer, args.file))
    return check.main([str(root)] + (["--slide=" + slide_id] if slide_id else []))


if __name__ == "__main__":
    sys.exit(main())
