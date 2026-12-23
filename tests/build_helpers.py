"""What test_build.py builds and reads decks with (tests only; never shipped): base-case and patches of it, build.py
run as a process of its own or inside the test process, and readers of a saved deck's slides, texts and boxes."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from pptx import Presentation
from pptx.util import Emu

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "ultimate-consulting-deck"
BUILD_PY = SKILL / "scripts" / "build.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
BASE = FIXTURES / "base-case"
PAGE_BOX = (12.37, 7.11)  # left and top of the page number chrome draws, in inches
TITLE_BOX = (0.61, 0.39)  # left and top of a content slide's title
TRACKER_BOX = (8.34, 0.11)  # left and top of the tracker
SOURCE_BOX = (0.61, 7.11)  # left and top of the source line
FOOTNOTE_BOX = (0.61, 7.01)  # left and bottom edge of the footnote line, which grows upward from there
BODY_BOTTOM = 6.75  # the body box's bottom edge, which a footnote line of two lines reaches
NEAR = 0.01
DRAFT_STICKER = "DRAFT: CHECK FAILED"
DATA_STICKER = "ILLUSTRATIVE: DATA NEEDED"
OUTSIDE_LABEL = "Outside the case"
TEAM_CALCULATION = "Team calculation"
LOWER_CONFIDENCE = "Lower confidence"
NOT_DRAWN = "This slide could not be drawn"
EN_DASH = chr(0x2013)
EM_DASH = chr(0x2014)
LONG_TEXT = ("Shore charging removes berth idling on every short crossing and lets the crew plan each turnaround "
             "around the tide, the timetable, the weather, the cargo and the passengers who board at the last "
             "minute from the town quay")  # 40 words, no numerals
OWN_NOTE = ("Cash kept is the refit spend less the lease payments over the first year, before financing and tax, and "
            "it assumes the leased ferries need no work before they sail on the short crossings")  # one line alone
SUMMARY_KEYS = {"ok", "draft", "pptx", "slides", "fails", "warns", "fit_blocking", "error"}
WEB = [  # an approved web source and the one point it gives, {limit_cut}, shown as 20%
    {"op": "add", "path": "/sources/-", "value": {
        "id": "src-web", "kind": "web", "name": "Harbour authority emission notice", "tier": "T1",
        "url": "https://example.org/harbour-emission-notice"}},
    {"op": "add", "path": "/meta/outside_case_approvals", "value": [{"source_id": "src-web"}]},
    {"op": "add", "path": "/data_points/-", "value": {
        "id": "limit_cut", "label": "Cut in the emission limit", "value": 20, "unit": "%", "decimals": 0,
        "period": "2030", "source_id": "src-web", "excerpt": "cut the emission limit by 20 percent from 2030",
        "locator": "notice, paragraph 2"}}]
CALC = [  # a derived source and the one point it gives, {lease_saving}, shown as $8.8M
    {"op": "add", "path": "/sources/-", "value": {"id": "src-calc", "kind": "derived", "name": "Calculations"}},
    {"op": "add", "path": "/data_points/-", "value": {
        "id": "lease_saving", "label": "Cash kept by leasing in the first year", "value": 8.8, "unit": "$M",
        "decimals": 1, "period": "first year", "source_id": "src-calc", "calc": "refit_cost - lease_cost",
        "derived_from": ["refit_cost", "lease_cost"]}}]
GAP = {**CALC[1]["value"], "id": "lease_gap", "label": " ", "value": 37.8, "calc": "elec_cost - lease_cost",
       "derived_from": ["elec_cost", "lease_cost"]}  # a second derived point, whose label is blank


def _build(*args: object, env: dict | None = None, cwd: Path | None = None,
           script: Path = BUILD_PY) -> subprocess.CompletedProcess:
    """Run build.py as the skill runs it, with OUTPUT_DIR unset unless env sets it."""
    run_env = {key: value for key, value in os.environ.items() if key != "OUTPUT_DIR"}
    run_env.update(env or {})
    return subprocess.run([sys.executable, "-I", str(script), *map(str, args)], cwd=cwd or REPO, env=run_env,
                          capture_output=True, text=True, timeout=300)


def _summary(run: subprocess.CompletedProcess) -> dict:
    lines = run.stdout.splitlines()
    assert lines, "no stdout; stderr: %s" % run.stderr
    summary = json.loads(lines[-1])
    assert set(summary) >= SUMMARY_KEYS, summary
    return summary


def _base_copy(folder: Path) -> Path:
    shutil.copytree(BASE, folder, ignore=shutil.ignore_patterns(".ucd-cache"))
    return folder


def _patched(folder: Path, ops: list) -> Path:
    """base-case with the JSON patch ops applied, written as a deck.json alone in folder beside base-case's inputs."""
    import jsonpatch
    from ucd.spec.load import read_document
    folder.mkdir(parents=True)
    (folder / "deck.json").write_text(json.dumps(jsonpatch.apply_patch(read_document(BASE), ops)), encoding="utf-8")
    shutil.copytree(BASE / "inputs", folder / "inputs")
    return folder


def _slide_texts(path: Path) -> list:
    """The text of every slide, each shape's text on its own line."""
    return ["\n".join(shape.text_frame.text for shape in slide.shapes if shape.has_text_frame)
            for slide in Presentation(str(path)).slides]


def _at(slide: Any, box: tuple) -> list:
    """Texts of the text shapes whose top left corner sits at box."""
    return [shape.text_frame.text for shape in slide.shapes if shape.has_text_frame
            and abs(Emu(shape.left).inches - box[0]) <= NEAR and abs(Emu(shape.top).inches - box[1]) <= NEAR]


def _ending_at(slide: Any, box: tuple) -> list:
    """The text shapes whose left edge sits at box[0] and whose bottom edge sits at box[1]."""
    return [shape for shape in slide.shapes if shape.has_text_frame and abs(Emu(shape.left).inches - box[0]) <= NEAR
            and abs(Emu(shape.top + shape.height).inches - box[1]) <= NEAR]


def _holding(path: Path, text: str) -> list:
    """1-based positions of the slides whose text holds text."""
    return [k for k, found in enumerate(_slide_texts(path), start=1) if text in found]


def _titled(path: Path, title: str) -> list:
    """1-based positions of the slides whose title is title."""
    return [k for k, slide in enumerate(Presentation(str(path)).slides, start=1) if title in _at(slide, TITLE_BOX)]


def _shown_title(slide_index: int) -> str:
    from ucd.spec.load import load_spec
    from ucd.spec.numbers import render_text
    spec = load_spec(BASE)
    return render_text(spec.slides[slide_index]["title"], spec.points)


def _build_module(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """build.py loaded in this process, so a test can give it post_build hooks, with no bytecode written into the skill
    folder; the sys.path entry and the dont_write_bytecode flag it sets are put back after the test."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    loader = importlib.util.spec_from_file_location("build_under_test", BUILD_PY)
    module = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(module)
    return module


def _set(path: str, value: Any) -> dict:
    """The patch op that gives an object's key a value, whether the key is there or not."""
    return {"op": "add", "path": path, "value": value}


def _cut(path: str) -> dict:
    return {"op": "remove", "path": path}


def _inside(build: ModuleType, capsys: pytest.CaptureFixture, folder: Path, ops: list,
            out: Path | None = None) -> SimpleNamespace:
    """base-case with the patch ops applied, built by build.main in this process, which takes a quarter of the time a
    process of its own does: the exit code, the JSON summary, stderr, and the --out and draft paths."""
    out = out or folder / "out" / "harbour.pptx"
    capsys.readouterr()
    code = build.main([str(_patched(folder / "harbour-line", ops)), "--out", str(out)])
    told = capsys.readouterr()
    return SimpleNamespace(code=code, summary=json.loads(told.out.splitlines()[-1]), err=told.err, out=out,
                           draft=out.with_name(out.stem + ".DRAFT.pptx"))


def _contents(folder: Path) -> dict:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def _inside_box(slide: Any, text: str, box: Any) -> bool:
    """Whether the one shape that shows text lies inside box."""
    [shape] = [shape for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text == text]
    left, top, width, height = (Emu(length).inches for length in (shape.left, shape.top, shape.width, shape.height))
    return (box.x - NEAR <= left and left + width <= box.x + box.w + NEAR
            and box.y - NEAR <= top and top + height <= box.y + box.h + NEAR)


def _hook(seen: list, final: Path, fails: int) -> Callable:
    """A post_build hook standing in for the audits and the workbook: it notes the deck it was handed and whether a
    final file existed yet, writes a workbook beside that deck, and reports fails audit failures."""
    def hook(result: Any, spec: Any) -> dict:
        seen.append((result.pptx.name, result.pptx.is_file(), final.exists()))
        result.pptx.with_name(result.pptx.stem + "-sources.xlsx").write_bytes(b"workbook")
        return {"audit_fails": fails}
    return hook
