"""The skill folder as an agent loads it: SKILL.md's frontmatter and size, the references it links, the generated
components.md, --help on every entry point, and the credits of the files derived from hire-your-mck."""
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "ultimate-consulting-deck"
SKILL_MD = SKILL / "SKILL.md"
REFERENCES = SKILL / "references"
SCRIPTS = SKILL / "scripts"
PORTABLE_KEYS = {"name", "description", "license"}
MAX_DESCRIPTION = 200
MAX_LINES = 500
# a path under references/ as SKILL.md writes it; it ends on a letter, a digit or an underscore, so a full stop after
# it is left out
REFERENCE_PATH = re.compile(r"references/[A-Za-z0-9_./-]*[A-Za-z0-9_]")
MD_PATH = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.md\b")
DERIVED_HEADER = "# Derived from hire-your-mck, (c) 2026 Brian Lee, MIT licence (see LICENSE)."
DERIVED_HEADING = "## Files derived from hire-your-mck"
WRITTEN = {"storyline.md", "answers.md"}  # the .md files a build writes, which the references name
AGENT_SYNTAX = ("${CLAUDE_", "$ARGUMENTS", "!`", "```!", "AskUserQuestion", "request_user_input", "ask_user")


def _frontmatter() -> dict:
    """The keys of SKILL.md's frontmatter with their values as written, one line per key."""
    lines = SKILL_MD.read_text(encoding="utf-8").split("\n")
    assert lines[0] == "---", "SKILL.md must start with its frontmatter"
    block = lines[1:lines.index("---", 1)]
    pairs = [re.fullmatch(r"([A-Za-z][A-Za-z_-]*): (\S.*)", line) for line in block]
    assert block and all(pairs), "a frontmatter line is not one 'key: value': %r" % block
    keys = [pair.group(1) for pair in pairs]
    assert len(set(keys)) == len(keys), "a frontmatter key is written twice: %r" % keys
    return {pair.group(1): pair.group(2) for pair in pairs}


def _references() -> dict:
    """The text of every file under references/, by its path relative to that folder. A dot file, such as the .DS_Store
    Finder leaves behind, is not one of them."""
    return {path.relative_to(REFERENCES).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted(REFERENCES.rglob("*")) if path.is_file() and not path.name.startswith(".")}


def test_frontmatter_keys_are_portable():
    keys = set(_frontmatter())
    assert keys <= PORTABLE_KEYS, keys - PORTABLE_KEYS
    assert {"name", "description"} <= keys, keys


def test_name_matches_folder():
    name = _frontmatter()["name"]
    assert name == SKILL.name == "ultimate-consulting-deck"


def test_description_one_line_at_most_200_chars_no_angle_brackets():
    written = _frontmatter()["description"]
    assert written.startswith('"') and written.endswith('"'), written
    description = json.loads(written)  # a JSON string is a YAML double-quoted scalar, so no stray quote ends it early
    assert description.strip() == description and description, written
    assert "\n" not in description and len(description) <= MAX_DESCRIPTION, len(description)
    assert "<" not in description and ">" not in description, description


def test_skill_md_under_500_lines():
    lines = SKILL_MD.read_text(encoding="utf-8").splitlines()
    assert 0 < len(lines) < MAX_LINES, len(lines)


def test_references_are_one_level_deep_and_linked():
    named = {path[len("references/"):] for path in REFERENCE_PATH.findall(SKILL_MD.read_text(encoding="utf-8"))}
    found = _references()
    assert named, "SKILL.md names no reference"
    assert named == set(found), "named and missing, or there and not named: %r" % (named ^ set(found))
    folders = {name.split("/")[0] for name in found if "/" in name}
    assert folders and all(name.count("/") <= 1 for name in found), sorted(found)
    known = {name.split("/")[-1] for name in found} | {SKILL_MD.name} | WRITTEN
    for name, text in found.items():
        for path in MD_PATH.findall(text):
            assert path.split("/")[-1] in known, "%s names %s, and there is no such file" % (name, path)
            parts = [part for part in path.split("/") if part not in (".", "..", "references")]
            assert not (len(parts) > 1 and parts[0] in folders), "%s links to %s" % (name, path)


def test_components_md_is_current():
    import docs_components
    written = (REFERENCES / "components.md").read_bytes()
    assert written == docs_components.document().encode("utf-8"), "run python -I tools/docs_components.py"
    kinds = sorted(path.stem for path in (SCRIPTS / "ucd" / "spec" / "schema" / "body").glob("*.json"))
    headings = re.findall(r"^## `([a-z_]+)`$", written.decode("utf-8"), re.MULTILINE)
    assert kinds and headings == kinds, headings


def test_every_entry_point_has_help():
    # the skill is run from the user's folder, so every command it gives keeps Python from loading a file found there
    options = [option for text in (SKILL_MD.read_text(encoding="utf-8"), *_references().values())
               for option in re.findall(r"\bpython[0-9.]*\s+([^\s`]+)", text)
               if option.startswith("-") or ".py" in option]
    assert options and set(options) == {"-I"}, set(options)
    entry_points = sorted(SCRIPTS.glob("*.py"))
    assert entry_points, "no entry point was run"
    for path in entry_points:
        run = subprocess.run([sys.executable, "-I", str(path), "--help"], cwd=REPO, capture_output=True, text=True,
                             timeout=120)
        assert run.returncode == 0, (path.name, run.returncode, run.stderr)
        assert any(line.startswith("usage:") for line in run.stdout.splitlines()), (path.name, run.stdout)


def test_derived_files_match_credits(tmp_path, capsys):
    import similarity_check
    from repo_scan import shipped_python
    derived = {path.relative_to(REPO).as_posix() for path in shipped_python()
               if path.read_text(encoding="utf-8").split("\n", 1)[0] == DERIVED_HEADER}
    assert derived, "no shipped file carries the derived header"
    _, heading, rest = (REPO / "CREDITS.md").read_text(encoding="utf-8").partition("\n%s\n" % DERIVED_HEADING)
    assert heading, "CREDITS.md has no section headed %r" % DERIVED_HEADING
    section = re.split(r"^## ", rest, maxsplit=1, flags=re.MULTILINE)[0]
    credited = re.findall(r"^- `([^`]+\.py)`", section, re.MULTILINE)
    assert len(credited) == len(set(credited)), credited
    assert set(credited) == derived, "in one and not the other: %r" % (set(credited) ^ derived)
    # the release check for text copied from elsewhere reads every shipped file, and names one it cannot read
    for name, data in (("bytes.md", b"\xff"), ("slip.py", b"def f(:\n"), ("null.py", b"x = 1\0\n")):
        (tmp_path / name).write_bytes(data)
        with pytest.raises(similarity_check.InputError, match=re.escape(name)):
            similarity_check.prose(tmp_path / name)
    # it counts what it read of the folder too, and a folder with nothing to compare is an error, never "0 shared runs"
    said = "one two three four five six seven eight nine"
    document = tmp_path / "source.docx"
    with zipfile.ZipFile(document, "w") as archive:
        archive.writestr("word/document.xml", '<w:document xmlns:w="%s"><w:p><w:t>%s</w:t></w:p></w:document>'
                         % (similarity_check.W[1:-1], said))
    for name, text, expected in (("empty.md", "", 2), ("code.py", "x = 1\n", 2), ("other.md", said[4:], 1),
                                 ("free.md", "nothing here was ever copied from that document", 0)):
        folder = tmp_path / name.replace(".", "-")
        folder.mkdir()
        (folder / name).write_text(text, encoding="utf-8")
        capsys.readouterr()
        assert similarity_check.main([str(document), str(folder)]) == expected, name
        said_err = capsys.readouterr().err
        assert ("nothing to compare" if expected == 2 else "with 1 in 1 .md and 0 .py files") in said_err, said_err
        assert expected == 2 or "not compared: .json files and strings in .py" in said_err, said_err


def test_skill_md_has_no_agent_specific_syntax():
    texts = {SKILL_MD.name: SKILL_MD.read_text(encoding="utf-8"), **_references()}
    assert len(texts) >= 2, "only %d files were scanned" % len(texts)
    assert [(name, syntax) for name, text in texts.items() for syntax in AGENT_SYNTAX if syntax in text] == []
