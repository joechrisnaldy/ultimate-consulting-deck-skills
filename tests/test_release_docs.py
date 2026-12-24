"""The release documents: the README's numbers are the ones the repo gives, every other numeral in it is a version or a
year, the links of README.md, INSTALL.md and CONTRIBUTING.md lead somewhere, and the changelog starts at the version the
scripts carry."""
import re
import subprocess
import sys

from build_helpers import REPO

README = REPO / "README.md"
TOOL = REPO / "tools" / "readme_numbers.py"
START, END = "<!-- numbers:start -->", "<!-- numbers:end -->"
VERSION = "0.4.0"
LINKING = ("README.md", "INSTALL.md", "CONTRIBUTING.md")
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
CODE = re.compile(r"`[^`\n]+`")
STEP = re.compile(r"^\d\. ", re.MULTILINE)  # the marker of a numbered step, which states nothing
NUMERAL = re.compile(r"(?<!\w)\d+(?:[.,]\d+)*")  # digits inside a word, as in a GitHub name, are no numeral
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)|(?:src|href)=\"([^\"]+)\"")
YEARS = range(1900, 2101)


def _parts(text: str) -> tuple[str, str]:
    """The numbers block of a README and the text around it. Each marker stands in it once."""
    assert text.count(START) == text.count(END) == 1, "the README has no numbers block"
    before, rest = text.split(START)
    block, after = rest.split(END)
    return block, before + after


def _rows(block: str) -> list[str]:
    """The table's own rows, without its heading and the line under that."""
    return [line for line in block.splitlines() if line.startswith("|")][2:]


def _links(text: str) -> list[str]:
    """Where the links and pictures outside code lead, without the web addresses and the places on the same page."""
    found = (one or other for one, other in LINK.findall(CODE.sub("", FENCE.sub("", text))))
    return [target.split("#")[0] for target in found if not re.match(r"[a-z]+:|#", target)]


def test_readme_numbers_block_is_current(tmp_path):
    text = README.read_text(encoding="utf-8")
    assert _rows(_parts(text)[0]), "the numbers block holds no row"
    copy = tmp_path / "README.md"
    copy.write_text(text, encoding="utf-8")
    run = subprocess.run([sys.executable, "-I", str(TOOL), "--write", str(copy)], capture_output=True, text=True,
                         timeout=60)
    assert run.returncode == 0, run.stderr
    assert copy.read_text(encoding="utf-8") == text, "run tools/readme_numbers.py --write README.md"


def test_readme_has_no_untraced_numerals():
    around = STEP.sub("", CODE.sub("", FENCE.sub("", _parts(README.read_text(encoding="utf-8"))[1])))
    typed = [found.group() for found in NUMERAL.finditer(around.replace(VERSION, ""))]
    assert [n for n in typed if not (n.isdigit() and int(n) in YEARS)] == []


def test_docs_links_resolve():
    links = {name: _links((REPO / name).read_text(encoding="utf-8")) for name in LINKING}
    assert {"INSTALL.md", "CONTRIBUTING.md"} <= set(links["README.md"])
    assert any(target.startswith("docs/images/") for target in links["README.md"])
    assert [(name, target) for name, targets in links.items() for target in targets
            if not (REPO / target).exists()] == []


def test_changelog_matches_version():
    import ucd
    text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    assert headings[0] == "## " + ucd.__version__ and ucd.__version__ == VERSION


def test_the_docs_name_the_modes_that_work(monkeypatch):
    skill = REPO / "skills" / "ultimate-consulting-deck"
    monkeypatch.syspath_prepend(str(skill / "scripts"))
    import new_spec
    text = README.read_text(encoding="utf-8")
    table = text.split("| Mode | You bring | Status |\n")[1].split("\n\n")[0]
    status = {row.split("|")[1].strip(): row.split("|")[3].strip() for row in table.splitlines()[1:]}
    assert set(status) == set(new_spec.MODES)
    assert {mode for mode, said in status.items() if said.startswith("Ready")} == set(new_spec.OWN_OPTIONS)
    about = next(line for line in (skill / "SKILL.md").read_text(encoding="utf-8").splitlines()
                 if line.startswith("description:"))
    assert all(kind in about for kind in ("business case", "strategy decks", "hard open questions", "old decks restyled",
                                      "one to five slides"))


def test_the_contribution_guide_names_what_is_there():
    """Every path and script the two recipes name is there, with icon_rows as the KIND and jc as the new theme, and each
    step a component needs is one that its own files show."""
    text = (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")
    recipes = text.split("## Add a component")[1]
    scripts = "skills/ultimate-consulting-deck/scripts/"
    asked = recipes.replace("KIND", "icon_rows").replace("forest", "jc")
    named = {re.sub(r"^ucd/", scripts + "ucd/", code[1:-1]) for code in CODE.findall(FENCE.sub("", asked))}
    paths = {name for name in named if "/" in name}
    assert len(paths) >= 9 and [name for name in sorted(paths) if not (REPO / name).exists()] == []
    commands = [line.strip() for fence in FENCE.findall(re.sub(r"^ {3}", "", asked, flags=re.M))
                for line in fence.splitlines() if "/bin/python -I " in line]
    ran = [re.search(r"python -I (\S+\.py)", command).group(1) for command in commands]
    assert len(ran) == 7 and [name for name in ran if not (REPO / name).is_file()] == []
    options = {flag for command in commands for flag in re.findall(r"--[a-z]+", command)}
    shown = "".join(subprocess.run([sys.executable, "-I", "-B", str(REPO / name), "--help"], capture_output=True,
                                   text=True, timeout=60).stdout for name in sorted(set(ran)))
    assert options == {"--write", "--out", "--theme"} and all(flag in shown for flag in options)
    assert "icon_rows" in (REPO / "tests/test_components.py").read_text(encoding="utf-8")
    assert "EXHIBIT_KINDS = " in (REPO / scripts / "ucd/checks/rules_storyline.py").read_text(encoding="utf-8")
