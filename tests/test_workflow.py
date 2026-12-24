"""The GitHub workflow that runs the tests: it may only read, its actions and Python packages are pinned, and it is not
green when a test failed, when more than one was skipped or when most of them did not run."""
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKFLOWS = REPO / ".github" / "workflows"
TEXT = (WORKFLOWS / "tests.yml").read_text(encoding="utf-8") if (WORKFLOWS / "tests.yml").is_file() else ""


def _block(name: str) -> list[str]:
    """The lines indented under a top-level key of the workflow, and the comments among them."""
    found = re.search(r"^%s:\n((?:[ #].*\n|\n)+)" % name, TEXT, re.M)
    assert found, "tests.yml has no %s block" % name
    return [line for line in found.group(1).splitlines() if line.strip()]


def test_a_stranger_gets_no_rights():
    assert [path.name for path in WORKFLOWS.iterdir()] == ["tests.yml"]
    assert _block("permissions") == ["  contents: read"] and TEXT.count("permissions") == 1
    assert _block("on") == ["  pull_request:", "  push:", "    branches: [main]"]
    assert "secrets" not in TEXT and "persist-credentials: false" in TEXT
    assert re.findall(r"runs-on.*", TEXT) == ["runs-on: ubuntu-24.04"]  # never a computer of ours
    # text from a pull request, such as its title, must never become part of a command
    assert set(re.findall(r"\$\{\{\s*(.*?)\s*\}\}", TEXT)) == {"matrix.python"}


def test_its_actions_and_python_packages_are_pinned():
    used = re.findall(r"uses:\s*(\S+)(.*)", TEXT)
    assert len(used) == 2 == TEXT.count("uses")
    for action, comment in used:
        assert re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", action) and re.fullmatch(r"  # v\d+\.\d+\.\d+", comment)
    installs = re.findall(r"pip install (.*)", TEXT)
    assert len(installs) == 2 == len(re.findall(r"\bpip", TEXT))
    assert all("--require-hashes --only-binary=:all: -r " in line for line in installs)


def test_it_runs_the_pythons_the_guide_names():
    assert re.search(r'python: \["3\.10", "3\.13", "3\.14"\]', TEXT) and "exclude" not in TEXT
    assert "\n            3.10\n            ${{ matrix.python }}\n" in TEXT  # the last one listed is the one that runs
    assert "Python 3.10 to 3.14" in (REPO / "INSTALL.md").read_text(encoding="utf-8")


def test_a_skipped_test_is_not_a_green_run():
    # bash as named stops at the first command of a pipe that fails; -rfEs ends the log with each test that failed
    assert "\n        shell: bash\n        run: python -I -B -m pytest -q -rfEs | tee tests.log\n" in TEXT
    pattern = re.search(r"\n          tail -n 1 tests\.log \| grep -Eq '([^']+)'\n\Z", TEXT)
    assert pattern, "the last step does not read the last line of the test run"
    assert not re.search(r"continue-on-error|\bif:", TEXT)
    for line, green in (("554 passed, 1 skipped in 90.12s (0:01:30)", True), ("554 passed in 90.12s", True),
                        ("553 passed, 1 skipped, 2 warnings in 9.00s", True),
                        ("1200 passed in 90.12s", True), ("18 passed in 0.39s", False),
                        ("540 passed, 14 skipped in 9.00s", False), ("552 passed, 2 skipped in 9.00s", False),
                        ("552 passed, 1 xfailed in 9.00s", False), ("552 passed, 3 deselected in 9.00s", False),
                        ("552 passed, 1 warning, 1 error in 9.00s", False),
                        ("no tests ran in 0.01s", False), ("1 failed, 553 passed in 9.00s", False), ("", False)):
        run = subprocess.run(["grep", "-Eq", pattern.group(1)], input=line + "\n", text=True, timeout=30)
        assert (run.returncode == 0) is green, line
