"""Spec loading: a folder or a single file gives the same frozen spec, and hand-edit slips are named."""
import dataclasses
import json
import os
import re
import shutil
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parent / "fixtures" / "base-case"
SCHEMA_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "schema"
SLIDE_NAMES = ["%02d.json" % n for n in range(1, 10)]
ID_LISTS = (("inputs",), ("storyline", "questions"), ("sections",), ("registers", "options"), ("registers", "risks"),
            ("registers", "levers"))


def _loader():
    from ucd.spec import load
    return load


def _copy_base(tmp_path: Path) -> Path:
    target = tmp_path / "case"
    shutil.copytree(BASE, target)
    return target


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _slide_ids(spec) -> list:
    return [s["id"] for s in spec.slides]


def _write_single(folder: Path, document) -> Path:
    """Write document as folder/deck.json, alone in a new folder, and return the file."""
    folder.mkdir(parents=True)
    target = folder / "deck.json"
    target.write_text(json.dumps(document), encoding="utf-8")
    return target


def _malformed_inputs(tmp_path: Path, document: dict) -> list:
    """Each malformed input written under tmp_path, as (path to load, file the SpecError names, words in its
    message, line it names or 0)."""
    cases = [(_write_single(tmp_path / "slides-text", dict(document, slides="abc")), "deck.json",
              "'slides' must be a list", 0)]
    for label, value in (("null", None), ("number", 5), ("object", {})):
        folder = tmp_path / ("slides-" + label)
        _write_single(folder, dict(document, slides=value))
        cases.append((folder, "deck.json", "'slides' must be a list", 0))
    case = _copy_base(tmp_path / "slide-list")
    (case / "slides" / "03.json").write_text("[]", encoding="utf-8")
    cases.append((case, "slides/03.json", "one JSON object", 0))
    case = _copy_base(tmp_path / "deck-list")
    (case / "deck.json").write_text("[]", encoding="utf-8")
    cases.append((case, "deck.json", "one JSON object", 0))
    case = _copy_base(tmp_path / "cp1252")
    slide = _json(case / "slides" / "03.json")
    slide["notes"] = "The lease costs €3 million a year."
    (case / "slides" / "03.json").write_bytes(json.dumps(slide, ensure_ascii=False).encode("cp1252"))
    cases.append((case, "slides/03.json", "not UTF-8", 0))
    cases.append((tmp_path / "nope", str(tmp_path / "nope"), "no such spec folder", 0))
    # a path the system refuses to examine, here a name past the 255-byte limit, is a SpecError, not an OSError
    too_long = tmp_path / ("a" * 300)
    cases.append((too_long, str(too_long), "cannot read the spec", 0))
    case = _copy_base(tmp_path / "both")
    deck = _json(case / "deck.json")
    deck["slides"] = [_json(case / "slides" / "01.json")]
    (case / "deck.json").write_text(json.dumps(deck), encoding="utf-8")
    cases.append((case, "deck.json", "slides are in deck.json and in slides/", 0))
    other = tmp_path / "other"
    other.mkdir()
    (other / "other.json").write_text(json.dumps(document), encoding="utf-8")
    cases.append((other / "other.json", "other.json", "must be named deck.json", 0))
    case = _copy_base(tmp_path / "inner")
    cases.append((case / "deck.json", "deck.json", "pass the folder", 0))
    # a deck.json beside either one alone is still part of a folder
    case = _copy_base(tmp_path / "beside-data")
    shutil.rmtree(case / "slides")
    deck = _json(case / "deck.json")
    deck["slides"] = document["slides"]
    (case / "deck.json").write_text(json.dumps(deck), encoding="utf-8")
    cases.append((case / "deck.json", "deck.json", "pass the folder", 0))
    case = _copy_base(tmp_path / "beside-slides")
    (case / "data.json").unlink()
    (case / "deck.json").write_text(json.dumps({k: v for k, v in document.items() if k != "slides"}),
                                    encoding="utf-8")
    cases.append((case / "deck.json", "deck.json", "pass the folder", 0))
    case = _copy_base(tmp_path / "data-extra")
    data = _json(case / "data.json")
    data["notes"] = "kept in the wrong file"
    (case / "data.json").write_text(json.dumps(data), encoding="utf-8")
    cases.append((case, "data.json", "'notes'", 0))
    # a list kept in both files is never settled by taking one of them
    for key in ("data_points", "sources"):
        case = _copy_base(tmp_path / ("both-" + key))
        deck = _json(case / "deck.json")
        (case / "deck.json").write_text(json.dumps({**deck, key: document[key]}), encoding="utf-8")
        cases.append((case, "data.json", "is in deck.json and in data.json", 0))
    twice = dict(document, sources=document["sources"] + document["sources"][:1])
    cases.append((_write_single(tmp_path / "source-twice", twice), "deck.json", repr(document["sources"][0]["id"]), 0))
    twice = dict(document, data_points=document["data_points"] + document["data_points"][-1:])
    point = repr(document["data_points"][-1]["id"])
    cases.append((_write_single(tmp_path / "point-twice", twice), "deck.json", point, 0))
    # each bare constant is named at its own line, even when an earlier string holds the same word
    for name, value in (("NaN", float("nan")), ("Infinity", float("inf")), ("-Infinity", float("-inf"))):
        case = _copy_base(tmp_path / ("constant" + name))
        data = _json(case / "data.json")
        data["data_points"][0]["label"] = 'Not "NaN", -Infinity or Infinity'
        data["data_points"][1]["value"] = value
        text = json.dumps(data, indent=2)
        (case / "data.json").write_text(text, encoding="utf-8")
        at = text.index('"value": ' + name)
        cases.append((case, "data.json", name + " is not a JSON value", text.count("\n", 0, at) + 1))
    case = _copy_base(tmp_path / "overflow")
    text = (case / "data.json").read_text(encoding="utf-8").replace("48.5", "1e999", 1)
    (case / "data.json").write_text(text, encoding="utf-8")
    cases.append((case, "data.json", "1e999 is too large", text.count("\n", 0, text.index("1e999")) + 1))
    case = _copy_base(tmp_path / "deep")
    (case / "slides" / "03.json").write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
    cases.append((case, "slides/03.json", "nested too deeply", 0))
    for depth in (600, 3000):  # past MAX_DEPTH: freezing or validating would run out of stack, maybe parsing too
        case = _copy_base(tmp_path / ("deep-%d" % depth))
        (case / "slides" / "03.json").write_text('{"id": "deep", "notes": %s}' % ("[" * depth + "]" * depth),
                                                 encoding="utf-8")
        cases.append((case, "slides/03.json", "nested too deeply", 0))
    # an integer too large for a float would break formatting later, whatever Python's digit limit
    for digits in (400, 5000):
        case = _copy_base(tmp_path / ("digits-%d" % digits))
        (case / "slides" / "03.json").write_text('{"id": "long",\n "count_word": 1%s}' % ("0" * digits),
                                                 encoding="utf-8")
        cases.append((case, "slides/03.json", "is too large for a number", 2))
    return cases


def test_folder_and_single_file_load_equal(tmp_path):
    load = _loader()
    data = _json(BASE / "data.json")
    document = _json(BASE / "deck.json")
    document.update(data)
    document["slides"] = [_json(BASE / "slides" / name) for name in SLIDE_NAMES]
    single = tmp_path / "single"
    single.mkdir()
    (single / "deck.json").write_text(json.dumps(document), encoding="utf-8")
    from_folder = load.load_spec(BASE)
    from_file = load.load_spec(single / "deck.json")
    assert len(from_folder.slides) == 9
    assert from_folder.deck == from_file.deck
    assert from_folder.slides == from_file.slides
    assert from_folder.points == from_file.points
    assert from_folder.sources == from_file.sources
    assert set(from_folder.points) == {p["id"] for p in data["data_points"]}
    assert from_folder.points["rev_25"]["value"] == 48.5
    assert set(from_folder.sources) == {s["id"] for s in data["sources"]}
    for key in ("slides", "data_points", "sources"):
        assert key not in from_folder.deck and key not in from_file.deck
    assert from_folder.root == BASE and from_file.root == single
    assert load.read_document(from_folder.root) == document
    assert load.read_document(from_file.root) == document
    assert load.read_document(BASE) == load.read_document(single / "deck.json")
    for path, file_name, words, line in _malformed_inputs(tmp_path / "bad", document):
        with pytest.raises(load.SpecError) as caught:
            load.load_spec(path)
        assert caught.value.file == file_name, str(caught.value)
        assert words in str(caught.value), str(caught.value)
        assert not line or caught.value.line == line, str(caught.value)
    bare = _write_single(tmp_path / "no-slides", {k: v for k, v in document.items() if k != "slides"})
    assert load.load_spec(bare).slides == ()
    case = _copy_base(tmp_path / "notes")
    (case / "slides" / "notes.txt").write_text("not a slide", encoding="utf-8")
    assert _slide_ids(load.load_spec(case)) == _slide_ids(from_folder)
    # an unreadable slides/ folder is a SpecError naming it, not a deck with no slides (root ignores the mode)
    geteuid = getattr(os, "geteuid", None)  # Windows has none, and its chmod cannot lock a folder
    if geteuid is not None and geteuid() != 0:
        locked = _copy_base(tmp_path / "locked")
        (locked / "slides").chmod(0)
        try:
            with pytest.raises(load.SpecError) as caught:
                load.load_spec(locked)
        finally:
            (locked / "slides").chmod(0o755)
        assert caught.value.file == "slides" and "cannot read" in str(caught.value), str(caught.value)
        # a data.json or a slides/ that links into a locked folder does not count as one that is not there
        for name in ("data.json", "slides"):
            linked, vault = _copy_base(tmp_path / ("linked-" + name)), tmp_path / ("vault-" + name)
            vault.mkdir()
            (linked / name).rename(vault / name)
            (linked / name).symlink_to(vault / name)
            vault.chmod(0)
            try:
                with pytest.raises(load.SpecError) as caught:
                    load.load_spec(linked)
            finally:
                vault.chmod(0o755)
            assert "cannot read the spec" in str(caught.value) and name in str(caught.value), str(caught.value)


def test_json_syntax_error_reports_file_line_caret(tmp_path):
    load = _loader()
    case = _copy_base(tmp_path)
    target = case / "slides" / "03.json"
    text = target.read_text(encoding="utf-8").rstrip()
    assert text.endswith("}")
    target.write_text(text[:-1].rstrip() + ",\n}\n", encoding="utf-8")
    with pytest.raises(load.SpecError) as caught:
        load.load_spec(case)
    message = str(caught.value)
    assert re.search(r"slides/03\.json:\d+", message), message
    assert "trailing comma" in message
    assert "^" in message
    assert caught.value.file.endswith("slides/03.json")
    assert caught.value.line > 1 and caught.value.col >= 1
    # the caret sits under the comma itself: line 14, column 18 of the edited file
    assert (caught.value.line, caught.value.col) == (14, 18)
    assert message.split("\n")[-2:] == ['    "footnotes": [],', "  " + " " * 17 + "^"]
    for broken, cause in (("{'id': 's3'}", "single quotes"), ('{"id": "s3"\n "title": "t"}', "missing comma"),
                          ('{id: "s3"}', "unquoted key")):
        target.write_text(broken + "\n", encoding="utf-8")
        with pytest.raises(load.SpecError) as slip:
            load.load_spec(case)
        assert slip.value.file == "slides/03.json"
        assert "likely cause: " + cause in str(slip.value), str(slip.value)
    # A missing closing brace at the very end of a newline-terminated file is a SpecError, not an IndexError.
    target.write_text(text[:-1] + "\n", encoding="utf-8")
    with pytest.raises(load.SpecError) as eof:
        load.load_spec(case)
    assert eof.value.file.endswith("slides/03.json")
    assert eof.value.line >= 1 and eof.value.col >= 1
    assert eof.value.source_line.strip() != ""
    assert "^" in str(eof.value)
    # U+2028 inside an earlier string must not shift the quoted source line.
    target.write_text('{"id": "s3",\n"t": "a\u2028b",\n}\n', encoding="utf-8")
    with pytest.raises(load.SpecError) as sep:
        load.load_spec(case)
    assert sep.value.line == 2
    assert sep.value.source_line == '"t": "a\u2028b",'



def test_bom_and_crlf_accepted(tmp_path):
    load = _loader()
    case = _copy_base(tmp_path)
    for path in case.rglob("*.json"):
        raw = path.read_bytes().replace(b"\n", b"\r\n")
        path.write_bytes(b"\xef\xbb\xbf" + raw)
    assert load.load_spec(case).slides == load.load_spec(BASE).slides
    assert load.read_document(case) == load.read_document(BASE)


def test_slide_number_gap_loads_in_order(tmp_path):
    load = _loader()
    case = _copy_base(tmp_path)
    (case / "slides" / "03.json").unlink()
    (case / "slides" / "07.json").rename(case / "slides" / "9.json")
    (case / "slides" / "08.json").rename(case / "slides" / "10.json")
    (case / "slides" / "09.json").rename(case / "slides" / "12-last.json")
    # name order is 10, 12-last, 9; number order is 9, 10, 12
    assert sorted(p.name for p in (case / "slides").glob("*.json"))[-3:] == ["10.json", "12-last.json", "9.json"]
    expected = _slide_ids(load.load_spec(BASE))
    expected = expected[:2] + expected[3:]
    assert _slide_ids(load.load_spec(case)) == expected


def test_duplicate_slide_number_names_both_files(tmp_path):
    load = _loader()
    case = _copy_base(tmp_path)
    copy = _json(case / "slides" / "02.json")
    copy["id"] += "-copy"
    (case / "slides" / "02-copy.json").write_text(json.dumps(copy), encoding="utf-8")
    with pytest.raises(load.SpecError) as caught:
        load.load_spec(case)
    message = str(caught.value)
    assert "same number" in message
    assert "slides/02.json" in message and "slides/02-copy.json" in message
    assert caught.value.message == "slides/02-copy.json and slides/02.json have the same number 2"
    unpadded = _copy_base(tmp_path / "unpadded")
    extra = _json(unpadded / "slides" / "01.json")
    extra["id"] = "choice-extra"
    (unpadded / "slides" / "1-extra.json").write_text(json.dumps(extra), encoding="utf-8")
    with pytest.raises(load.SpecError) as second:
        load.load_spec(unpadded)
    message = str(second.value)
    assert "same number" in message
    assert "slides/01.json" in message and "slides/1-extra.json" in message


def test_duplicate_slide_id_rejected(tmp_path):
    load = _loader()
    case = _copy_base(tmp_path)
    first = _json(case / "slides" / "02.json")
    fourth = _json(case / "slides" / "04.json")
    fourth["id"] = first["id"]
    (case / "slides" / "04.json").write_text(json.dumps(fourth), encoding="utf-8")
    with pytest.raises(load.SpecError) as caught:
        load.load_spec(case)
    message = str(caught.value)
    assert first["id"] in message
    assert "slides/02.json" in message and "slides/04.json" in message
    # the same rule holds for the number ledger: a repeated data point or source id is named, not overwritten
    for key, file_name in (("data_points", "data.json"), ("sources", "data.json")):
        dup_case = _copy_base(tmp_path / key)
        data = _json(dup_case / "data.json")
        data[key] = data[key] + [dict(data[key][0])]
        (dup_case / "data.json").write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(load.SpecError) as dup:
            load.load_spec(dup_case)
        assert file_name in str(dup.value) and data[key][0]["id"] in str(dup.value)
    # inside one deck.json the two slides are told apart by their pointers
    document = load.read_document(BASE)
    document["slides"][3]["id"] = document["slides"][1]["id"]
    with pytest.raises(load.SpecError) as one_file:
        load.load_spec(_write_single(tmp_path / "single", document))
    assert one_file.value.file == "deck.json"
    assert first["id"] in str(one_file.value)
    assert "/slides/1" in str(one_file.value) and "/slides/3" in str(one_file.value)
    # repeated ids in the other id lists of deck.json are named too
    for keys in ID_LISTS:
        dup_case = _copy_base(tmp_path / "-".join(keys))
        deck = _json(dup_case / "deck.json")
        items = deck
        for key in keys:
            items = items[key]
        items.append(dict(items[0]))
        (dup_case / "deck.json").write_text(json.dumps(deck), encoding="utf-8")
        with pytest.raises(load.SpecError) as dup:
            load.load_spec(dup_case)
        assert dup.value.file == "deck.json", keys
        assert repr(items[0]["id"]) in str(dup.value), (keys, str(dup.value))


def test_spec_is_immutable():
    load = _loader()
    spec = load.load_spec(BASE)
    with pytest.raises(dataclasses.FrozenInstanceError):
        spec.deck = {}
    with pytest.raises(TypeError):
        spec.deck["meta"] = {}
    with pytest.raises(TypeError):
        spec.slides[0]["id"] = "changed"
    assert "rev_25" in spec.points
    with pytest.raises(TypeError):
        spec.points["rev_25"] = {}
    assert isinstance(spec.slides, tuple)
    assert isinstance(spec.slides[0]["footnotes"], tuple)


def test_origin_maps_slide_to_file(tmp_path):
    load = _loader()
    spec = load.load_spec(BASE)
    assert len(spec.origin) == 9
    for name, slide in zip(SLIDE_NAMES, spec.slides):
        assert spec.origin[slide["id"]] == ("slides/" + name, "")
    document = load.read_document(BASE)
    single = tmp_path / "single"
    single.mkdir()
    (single / "deck.json").write_text(json.dumps(document), encoding="utf-8")
    from_file = load.load_spec(single / "deck.json")
    for index, slide in enumerate(from_file.slides):
        assert from_file.origin[slide["id"]] == ("deck.json", "/slides/%d" % index)
    # a slide with no id, or an empty one, loads without an origin entry so the schema can report it
    import jsonpatch
    patched = jsonpatch.apply_patch(document, jsonpatch.load_patch(SCHEMA_FIXTURES / "missing_id" / "patch.json"))
    no_id = load.load_spec(_write_single(tmp_path / "no-id", patched))
    assert len(no_id.slides) == 9 and len(no_id.origin) == 8
    patched["slides"][0]["id"] = ""
    empty_id = load.load_spec(_write_single(tmp_path / "empty-id", patched))
    assert len(empty_id.slides) == 9 and len(empty_id.origin) == 8
    assert "" not in empty_id.origin
