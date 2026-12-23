"""Write references/components.md, the guide to every body kind, from the component registry.

    python -I tools/docs_components.py

Each kind in ucd.components.REGISTRY gets a section, in the registry's order: its purpose (the first paragraph of its
module's docstring, on one line), the fields of its schema, and its filled test fixture as an example. The icon names,
which several kinds take, are listed once at the top. Edit the docstring, the schema or the fixture and run this again;
never edit components.md by hand. Exit 0 when the file is written."""
import argparse
import json
import sys
from collections.abc import Iterator, Mapping
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "ultimate-consulting-deck"
sys.path.insert(0, str(SKILL / "scripts"))

from ucd.components import REGISTRY  # noqa: E402
from ucd.components.base import Component  # noqa: E402
from ucd.spec.validate import load_fragments  # noqa: E402

OUT = SKILL / "references" / "components.md"
FIXTURES = ROOT / "tests" / "fixtures" / "components"
EXAMPLE_WIDTH = 110  # an object or a list that fits stays on one line of the example
POINT_REF = "#/$defs/point"
# the keywords _value and _fields word; any other one stops the run, so no limit is left out of the guide
WORDED = {"type", "properties", "required", "additionalProperties", "items", "enum", "const", "pattern", "minLength",
          "minItems", "maxItems", "oneOf", "$ref"}
INTRO = """# Components

Written by `tools/docs_components.py`; do not edit by hand.

A slide's `body` is one of the kinds below, or `{"slots": {...}}` holding several of them. A field marked "required"
must be there, and a field that is not listed is refused. `scripts/spec_help.py --kind KIND` prints the same schema as
JSON.

- **Point**: `{"data_ref": "<data point id>"}`, or `{"placeholder": true, "label": "<text>"}` while the number is
  missing.
- **Icon name**: %s.
- The ids in the examples, such as `{lease_cost}` and `opt-a`, belong to one sample deck. Use your own.
"""


def _purpose(component: Component) -> str:
    doc = sys.modules[component.render.__module__].__doc__
    if not doc:
        raise ValueError("the module that draws %s has no docstring" % component.kind)
    return " ".join(doc.strip().split("\n\n")[0].split())


def _count(schema: Mapping) -> str:
    """The number of entries a list takes, as words; nothing when any number will do."""
    low, high = schema.get("minItems"), schema.get("maxItems")
    if high is None:
        return "" if low is None else ", %d or more" % low
    if low == high:
        return ", exactly %d" % low
    return ", up to %d" % high if low is None else ", %d to %d" % (low, high)


def _choices(values: list, icons: list) -> str:
    return "an icon name" if values == icons else "one of " + ", ".join("`%s`" % json.dumps(v) for v in values)


def _value(schema: Mapping, icons: list) -> str:
    """What a field holds, in words. A list of objects, or an object, is spelled out below it by _fields."""
    unknown = set(schema) - WORDED
    if unknown:
        raise ValueError("no words for the schema keywords %s" % ", ".join(sorted(unknown)))
    if "$ref" in schema:
        if schema["$ref"] != POINT_REF:
            raise ValueError("no words for the reference %s" % schema["$ref"])
        return "a point"
    if "const" in schema:
        return "`%s`" % json.dumps(schema["const"])
    if "enum" in schema:
        return _choices(schema["enum"], icons)
    if "oneOf" in schema:
        return "an object of one of these forms"
    if schema["type"] == "array":
        return "a list%s; each entry is %s" % (_count(schema), _value(schema["items"], icons))
    if schema["type"] == "object":
        return "an object"
    if schema["type"] != "string":
        raise ValueError("no words for the type %s" % schema["type"])
    return "text, not empty" if schema.get("minLength") or "pattern" in schema else "text"


def _fields(schema: Mapping, icons: list, depth: int = 0) -> Iterator[str]:
    """One bullet per field of an object, the fields of an object inside it one step deeper."""
    pad = "  " * depth
    for name, field in schema.get("properties", {}).items():
        required = " (required)" if name in schema.get("required", ()) else ""
        yield "%s- `%s`%s: %s" % (pad, name, required, _value(field, icons))
        inner = field
        while "items" in inner:
            inner = inner["items"]
        yield from _fields(inner, icons, depth + 1)
        for form in inner.get("oneOf", ()):
            yield "%s  - a form with:" % pad
            yield from _fields(form, icons, depth + 2)


def _json(value: object, indent: int = 0) -> str:
    """value as JSON, an object or a list on one line where it fits EXAMPLE_WIDTH."""
    line = json.dumps(value, ensure_ascii=False)
    if not isinstance(value, (dict, list)) or indent + len(line) <= EXAMPLE_WIDTH:
        return line
    inner = " " * (indent + 2)
    if isinstance(value, dict):
        parts = ["%s: %s" % (json.dumps(key), _json(item, indent + 2)) for key, item in value.items()]
    else:
        parts = [_json(item, indent + 2) for item in value]
    opening, closing = "{}" if isinstance(value, dict) else "[]"
    return "%s\n%s%s\n%s%s" % (opening, inner, (",\n" + inner).join(parts), " " * indent, closing)


def _icon_names(fragments: Mapping) -> list:
    """The icon names the band kind takes; every kind with an icon takes the same list."""
    return fragments["band"]["properties"]["icon"]["enum"]


def _section(component: Component, fragment: Mapping, icons: list) -> str:
    example = json.loads((FIXTURES / component.kind / "filled" / "body.json").read_text(encoding="utf-8"))
    return "## `%s`\n\n%s\n\n%s\n\n```json\n%s\n```\n" % (
        component.kind, _purpose(component), "\n".join(_fields(fragment, icons)), _json(example))


def document() -> str:
    """The text of components.md."""
    fragments = load_fragments()
    icons = _icon_names(fragments)
    intro = INTRO % ", ".join("`%s`" % name for name in icons)
    return "\n".join([intro] + [_section(component, fragments[component.kind], icons) for component in REGISTRY])


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(prog="docs_components.py", description=__doc__.splitlines()[0]).parse_args(argv)
    text = document()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(text.encode("utf-8"))
    print("%s: %d kinds" % (OUT.relative_to(ROOT), len(REGISTRY)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
