"""A small JSON patch for test fixtures (tests only): add, replace and remove on a copy of a document."""
import copy
import json
from pathlib import Path


def _tokens(pointer: str) -> list:
    if pointer == "":
        return []
    if not pointer.startswith("/"):
        raise ValueError("pointer must be empty or start with a slash: %r" % pointer)
    return [t.replace("~1", "/").replace("~0", "~") for t in pointer[1:].split("/")]


def _index(container: list, token: str, allow_end: bool) -> int:
    if allow_end and token == "-":
        return len(container)
    if not token.isdigit():
        raise ValueError("list index must be a number, got %r" % token)
    index = int(token)
    limit = len(container) + (1 if allow_end else 0)
    if index >= limit:
        raise ValueError("list index %d is out of range" % index)
    return index


def _parent(document, tokens: list):
    node = document
    for token in tokens[:-1]:
        node = node[_index(node, token, False)] if isinstance(node, list) else node[token]
    return node


def _apply_one(document, op: dict):
    kind, tokens = op["op"], _tokens(op["path"])
    if not tokens:
        if kind == "remove":
            raise ValueError("cannot remove the whole document")
        return copy.deepcopy(op["value"])
    parent, last = _parent(document, tokens), tokens[-1]
    if isinstance(parent, list):
        position = _index(parent, last, kind == "add")
        if kind == "add":
            parent.insert(position, copy.deepcopy(op["value"]))
        elif kind == "replace":
            parent[position] = copy.deepcopy(op["value"])
        else:
            del parent[position]
    else:
        if kind != "add" and last not in parent:
            raise KeyError("%s: no key %r at %s" % (kind, last, op["path"]))
        if kind == "remove":
            del parent[last]
        else:
            parent[last] = copy.deepcopy(op["value"])
    return document


def apply_patch(document, ops: list):
    """Return a patched copy of document; the argument is left as it was."""
    result = copy.deepcopy(document)
    for op in ops:
        if op.get("op") not in ("add", "replace", "remove"):
            raise ValueError("unsupported op: %r" % (op.get("op"),))
        result = _apply_one(result, op)
    return result


def load_patch(path: Path) -> list:
    return json.loads(Path(path).read_text(encoding="utf-8"))
