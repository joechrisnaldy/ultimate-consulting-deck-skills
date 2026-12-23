"""The stdlib validator: the core schema accepts the base case, rejects planted errors, and agrees with jsonschema."""
import json
from pathlib import Path

from test_rule_fixtures import MODE_OF, as_mode

FIXTURES = Path(__file__).resolve().parent / "fixtures"
BASE = FIXTURES / "base-case"
ICONS_FILE = Path(__file__).resolve().parent.parent / "tools" / "icons.json"
SCHEMA_CASES = {"missing_id", "bad_enum", "extra_key", "kit_body", "bad_point", "missing_value", "bad_tier",
                "bad_decimals", "bad_icon", "bad_pill", "theme_newline", "oneof_two_match", "bool_as_integer",
                "fraction_as_integer"}
SCHEMA_KEYS_WITH_SCHEMA_MAPS = ("properties", "$defs")
SCHEMA_KEYS_WITH_SCHEMA_LISTS = ("oneOf", "anyOf", "allOf")


def _schema():
    from ucd.spec.validate import assemble_schema, load_fragments
    return assemble_schema(load_fragments())


def _base_document() -> dict:
    from ucd.spec.load import read_document
    return read_document(BASE)


def _pointer(path) -> str:
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in path)


def _reference_pointers(document, schema) -> set:
    import jsonschema
    validator = jsonschema.Draft202012Validator(schema)
    return {_pointer(e.absolute_path) for e in validator.iter_errors(document)}


def _own_pointers(document, schema) -> set:
    from ucd.spec.validate import validate
    return {e.pointer for e in validate(document, schema)}


def _documents() -> list:
    import jsonpatch
    base = _base_document()
    patches = sorted(FIXTURES.glob("rules/*/patch.json")) + sorted(FIXTURES.glob("schema/*/patch.json"))
    in_mode = {name: as_mode(base, mode) for name, mode in MODE_OF.items()}
    return [("base-case", base)] + [
        (p.parent.name, jsonpatch.apply_patch(in_mode.get(p.parent.name, base), jsonpatch.load_patch(p)))
        for p in patches]


def _walk_keywords(node, found: set) -> None:
    """Collect every keyword used where a schema is expected; property and $defs names are not keywords."""
    if not isinstance(node, dict):
        return
    for key, value in node.items():
        found.add(key)
        if key in SCHEMA_KEYS_WITH_SCHEMA_MAPS:
            for sub in value.values():
                _walk_keywords(sub, found)
        elif key in SCHEMA_KEYS_WITH_SCHEMA_LISTS:
            for sub in value:
                _walk_keywords(sub, found)
        elif key in ("items", "additionalProperties"):
            _walk_keywords(value, found)


def _pill_words(table_fragment: dict) -> list:
    """The text enum of the table fragment's one pill cell form, which must require its text."""
    forms = table_fragment["properties"]["rows"]["items"]["items"]["oneOf"]
    pills = [form for form in forms if form["properties"]["kind"] == {"const": "pill"}]
    assert len(pills) == 1 and "text" in pills[0]["required"]
    return pills[0]["properties"]["text"]["enum"]


def test_base_case_fixture_is_valid():
    from ucd.draw.blocks import RATINGS
    from ucd.spec.validate import load_fragments, validate
    assert validate(_base_document(), _schema()) == []
    fragments = load_fragments()
    icons = json.loads(ICONS_FILE.read_text(encoding="utf-8"))["small"]
    assert fragments["band"]["properties"]["icon"] == {"enum": sorted(icons)}
    assert _pill_words(fragments["table"]) == sorted(RATINGS)
    core = _schema()["properties"]
    assert core["data_points"]["items"]["required"] == ["id", "label", "value", "unit", "source_id"]
    assert core["sources"]["items"]["required"] == ["id", "kind", "name"]
    assert core["sources"]["items"]["properties"]["tier"] == {"enum": ["T1", "T2", "T3", "T4"]}
    names = core["meta"]["properties"]["names"]
    # a missing why is for U-N3 to report, which says what to write
    assert validate(["Switch 2", {"text": "3M", "why": "A company"}, {"text": "3M"}], names) == []
    assert [e.pointer for e in validate(["", {"why": "A company"}, {"text": "", "why": "A company"}, 3], names)] == [
        "/0", "/1", "/2", "/3"]
    dated = _base_document()["sources"][0]
    for right in ("2026-12-22", "2026-10-31", "2026-01-01"):
        assert validate(dict(dated, accessed=right), core["sources"]["items"]) == [], right
    for wrong in ("22 December 2026", "2026-12-22\n", "2026-1-2", "2026-13-01", "2026-00-10", "2026-12-32",
                  "2026-12-00"):
        assert [e.pointer for e in validate(dict(dated, accessed=wrong), core["sources"]["items"])] == ["/accessed"]
    assert core["meta"]["properties"]["theme"]["pattern"] == r"^[a-z0-9][a-z0-9_-]*(?![\s\S])"


def test_validator_agrees_with_jsonschema_on_all_fixtures():
    schema = _schema()
    documents = _documents()
    schema_cases = {name: doc for name, doc in documents if (FIXTURES / "schema" / name).is_dir()}
    assert set(schema_cases) == SCHEMA_CASES
    for name, document in documents:
        reference = _reference_pointers(document, schema)
        own = _own_pointers(document, schema)
        assert own == reference, name
        if name in schema_cases:
            assert own, name


def test_schema_uses_only_supported_keywords():
    from ucd.spec.validate import SUPPORTED
    found: set = set()
    _walk_keywords(_schema(), found)
    assert found, "no keyword was found in the schema"
    assert found <= SUPPORTED, sorted(found - SUPPORTED)


def test_kit_body_rejected_in_plan_1():
    from ucd.spec.validate import validate
    import jsonpatch
    document = jsonpatch.apply_patch(_base_document(), [{"op": "replace", "path": "/slides/0/body", "value": {"kind": "kit"}}])
    errors = validate(document, _schema())
    assert [e.pointer for e in errors] == ["/slides/0/body"]
