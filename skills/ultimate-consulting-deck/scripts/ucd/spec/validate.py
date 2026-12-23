"""A stdlib validator for the JSON Schema subset the spec schema uses, and the schema assembler."""
import copy
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

SCHEMA_DIR = Path(__file__).resolve().parent / "schema"
SUPPORTED = frozenset({
    "type", "properties", "required", "additionalProperties", "items", "enum", "const", "pattern",
    "minLength", "maxLength", "minItems", "maxItems", "minimum", "maximum", "oneOf", "anyOf", "allOf",
    "$ref", "$defs",
})
NO_FORM = "matches none of the allowed forms, needs exactly one"
MANY_FORMS = "matches more than one of the allowed forms, needs exactly one"
SLOTS_FORM = {
    "type": "object",
    "required": ["slots"],
    "additionalProperties": False,
    "properties": {"slots": {"type": "object", "additionalProperties": {"$ref": "#/$defs/component_body"}}},
}


@dataclass(frozen=True)
class SchemaError:
    pointer: str
    message: str


def _escape(key: str) -> str:
    return key.replace("~", "~0").replace("/", "~1")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_integer(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) or isinstance(value, float) and value.is_integer()


TYPE_TESTS = {
    "object": lambda v: isinstance(v, (dict, Mapping)),
    "array": lambda v: isinstance(v, (list, tuple)),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "number": _is_number,
    "integer": _is_integer,
    "null": lambda v: v is None,
}


def _same(a: Any, b: Any) -> bool:
    """Equality that does not treat True as 1 or False as 0."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, (dict, Mapping)) and isinstance(b, (dict, Mapping)):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    return a == b


def _resolve(root: Mapping, ref: str) -> Mapping:
    if not ref.startswith("#/"):
        raise ValueError("only local references are supported, got %r" % ref)
    node: Any = root
    for part in ref[2:].split("/"):
        node = node[part.replace("~1", "/").replace("~0", "~")]
    return node


class _Validator:
    def __init__(self, root: Mapping):
        self.root = root

    def errors(self, instance: Any, schema: Any, pointer: str) -> list:
        if schema is True:
            return []
        if schema is False:
            return [SchemaError(pointer, "no value is allowed here")]
        found: list = []
        for keyword, value in schema.items():
            if keyword not in SUPPORTED:
                raise ValueError("unsupported schema keyword %r" % keyword)
            if keyword == "additionalProperties":
                found.extend(self._additionalProperties(instance, value, pointer, schema.get("properties", {})))
                continue
            check = getattr(self, "_" + keyword.lstrip("$"), None)
            if check:
                found.extend(check(instance, value, pointer))
        return found

    def _type(self, instance, value, pointer):
        names = value if isinstance(value, list) else [value]
        if any(TYPE_TESTS[name](instance) for name in names):
            return []
        return [SchemaError(pointer, "must be of type %s" % " or ".join(names))]

    def _enum(self, instance, value, pointer):
        if any(_same(instance, option) for option in value):
            return []
        return [SchemaError(pointer, "must be one of %s" % ", ".join(json.dumps(o) for o in value))]

    def _const(self, instance, value, pointer):
        return [] if _same(instance, value) else [SchemaError(pointer, "must be %s" % json.dumps(value))]

    def _pattern(self, instance, value, pointer):
        if isinstance(instance, str) and not re.search(value, instance):
            return [SchemaError(pointer, "must match %s" % value)]
        return []

    def _minLength(self, instance, value, pointer):
        if isinstance(instance, str) and len(instance) < value:
            return [SchemaError(pointer, "must have at least %d characters" % value)]
        return []

    def _maxLength(self, instance, value, pointer):
        if isinstance(instance, str) and len(instance) > value:
            return [SchemaError(pointer, "must have at most %d characters" % value)]
        return []

    def _minItems(self, instance, value, pointer):
        if TYPE_TESTS["array"](instance) and len(instance) < value:
            return [SchemaError(pointer, "must have at least %d items" % value)]
        return []

    def _maxItems(self, instance, value, pointer):
        if TYPE_TESTS["array"](instance) and len(instance) > value:
            return [SchemaError(pointer, "must have at most %d items" % value)]
        return []

    def _minimum(self, instance, value, pointer):
        if _is_number(instance) and instance < value:
            return [SchemaError(pointer, "must be at least %s" % value)]
        return []

    def _maximum(self, instance, value, pointer):
        if _is_number(instance) and instance > value:
            return [SchemaError(pointer, "must be at most %s" % value)]
        return []

    def _required(self, instance, value, pointer):
        if not TYPE_TESTS["object"](instance):
            return []
        missing = [name for name in value if name not in instance]
        return [SchemaError(pointer, "missing required: %s" % ", ".join(missing))] if missing else []

    def _properties(self, instance, value, pointer):
        if not TYPE_TESTS["object"](instance):
            return []
        found: list = []
        for name, sub in value.items():
            if name in instance:
                found.extend(self.errors(instance[name], sub, "%s/%s" % (pointer, _escape(name))))
        return found

    def _additionalProperties(self, instance, value, pointer, listed):
        if not TYPE_TESTS["object"](instance):
            return []
        extras = [name for name in instance if name not in listed]
        if value is False:
            return [SchemaError(pointer, "unexpected key: %s" % ", ".join(extras))] if extras else []
        found: list = []
        for name in extras:
            found.extend(self.errors(instance[name], value, "%s/%s" % (pointer, _escape(name))))
        return found

    def _items(self, instance, value, pointer):
        if not TYPE_TESTS["array"](instance):
            return []
        found: list = []
        for index, item in enumerate(instance):
            found.extend(self.errors(item, value, "%s/%d" % (pointer, index)))
        return found

    def _ref(self, instance, value, pointer):
        return self.errors(instance, _resolve(self.root, value), pointer)

    def _allOf(self, instance, value, pointer):
        found: list = []
        for sub in value:
            found.extend(self.errors(instance, sub, pointer))
        return found

    def _anyOf(self, instance, value, pointer):
        if any(not self.errors(instance, sub, pointer) for sub in value):
            return []
        return [SchemaError(pointer, "does not match any allowed form")]

    def _oneOf(self, instance, value, pointer):
        matches = sum(1 for sub in value if not self.errors(instance, sub, pointer))
        if matches == 1:
            return []
        return [SchemaError(pointer, MANY_FORMS if matches else NO_FORM)]

    def _defs(self, instance, value, pointer):
        return []


class _Explainer(_Validator):
    """A validator that, where a value matches no form of a oneOf, gives the errors of the form the value means: the
    one that takes its kind, or the one it breaks in the fewest places."""

    def _oneOf(self, instance, value, pointer):
        if [e.message for e in super()._oneOf(instance, value, pointer)] != [NO_FORM]:
            return []
        forms = [form for sub in value for form in self._forms(sub)]
        kinds = {kind: form for form in forms for kind in self._kinds(form)}
        if isinstance(instance, str) and any("data_ref" in form.get("properties", {}) for form in forms):
            return [SchemaError(pointer, "needs a point object, as in %s, not the text %s" % (
                json.dumps({"data_ref": instance.strip("{}") or "rev_25"}), json.dumps(instance, ensure_ascii=False)))]
        if TYPE_TESTS["object"](instance) and kinds and not any(
                self._named(instance, form) for form in forms if not self._kinds(form)):
            if "kind" not in instance:
                return [SchemaError(pointer, "missing required: kind")]
            named = instance["kind"] if isinstance(instance["kind"], str) else None
            if named not in kinds:
                return [SchemaError(pointer + "/kind", "must be one of %s" % ", ".join(map(json.dumps, kinds)))]
            return self.errors(instance, kinds[named], pointer)
        named = [form for form in forms if self._named(instance, form)]
        # a body with slots is that form, whatever its kind, but an empty key beside a whole body is the slip itself
        slots = [form for form in named if not self._kinds(form) and instance[form["required"][0]]]
        return min((self.errors(instance, form, pointer) for form in slots or named or forms), key=len)

    def _forms(self, schema: Mapping) -> list:
        """The forms a oneOf entry stands for, with each $ref and each oneOf inside it followed."""
        while "$ref" in schema:
            schema = _resolve(self.root, schema["$ref"])
        return [form for sub in schema["oneOf"] for form in self._forms(sub)] if "oneOf" in schema else [schema]

    @staticmethod
    def _kinds(form: Mapping) -> list:
        kind = form.get("properties", {}).get("kind", {})
        return [kind["const"]] if "const" in kind else list(kind.get("enum", ()))

    @staticmethod
    def _named(instance: Any, form: Mapping) -> bool:
        """Whether the value has the first key the form requires, which no other form of its oneOf has."""
        return TYPE_TESTS["object"](instance) and form.get("required", [""])[0] in instance


def validate(instance: Any, schema: Mapping) -> list:
    """Every place where instance breaks schema, as SchemaError(pointer, message).

    A failed oneOf or anyOf is one error at the value's own pointer; a missing required key or an
    unexpected key is one error at the object's pointer."""
    return _Validator(schema).errors(instance, schema, "")


def explain(instance: Any, schema: Mapping) -> list:
    """validate, with the errors inside each value that matches no form in place of the one error at the value."""
    return _Explainer(schema).errors(instance, schema, "")


def load_fragments() -> dict:
    """Body schema fragments by kind, read from schema/body/<kind>.json."""
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((SCHEMA_DIR / "body").glob("*.json"))}


def assemble_schema(fragments: Mapping[str, dict]) -> dict:
    """The core schema plus one $defs/body_<kind> per fragment, $defs/component_body and $defs/body."""
    schema = copy.deepcopy(json.loads((SCHEMA_DIR / "core.schema.json").read_text(encoding="utf-8")))
    defs = schema.setdefault("$defs", {})
    kinds = sorted(fragments)
    for kind in kinds:
        defs["body_" + kind] = copy.deepcopy(fragments[kind])
    defs["component_body"] = {"oneOf": [{"$ref": "#/$defs/body_" + kind} for kind in kinds]}
    defs["body"] = {"oneOf": [{"$ref": "#/$defs/component_body"}, copy.deepcopy(SLOTS_FORM)]}
    return schema
