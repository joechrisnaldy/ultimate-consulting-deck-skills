"""Build a deck that shows the case components on base-case, to look at.

    python tools/make_case_components_deck.py <out.pptx>

Reads tests/fixtures/base-case, sets the bodies of the content slides in the risk question's section to the shipped
examples of risk_table, mitigation_levers and residual_table, in that order, and the body of the decision section's
first content slide to the what_changed example, each on layout full. The result is written as deck.json in a
temporary folder beside a copy of base-case's inputs, loaded, and compiled as a final deck with the jc theme, without
the checks. Fit warnings go to stderr. Exit 0 when the deck is written, 1 when base-case lacks the slides to set.
"""
import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "ultimate-consulting-deck" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from ucd.compile.compiler import compile_deck, describe  # noqa: E402
from ucd.draw.theme import load_theme  # noqa: E402
from ucd.spec.load import load_spec, read_document  # noqa: E402

BASE = ROOT / "tests" / "fixtures" / "base-case"
EXAMPLES = SCRIPTS / "ucd" / "components" / "examples"
RISK_KINDS = ("risk_table", "mitigation_levers", "residual_table")
DECISION_KIND = "what_changed"


def _example(kind: str) -> dict:
    return json.loads((EXAMPLES / (kind + ".json")).read_text(encoding="utf-8"))


def _content_slides(document: dict, question_kind: str) -> list[dict]:
    """The content slides, in spec order, of the section that answers the storyline's first question of this kind."""
    sections = [question.get("section") for question in document["storyline"]["questions"]
                if question.get("kind") == question_kind]
    if not sections:
        raise SystemExit("base-case has no %s question" % question_kind)
    return [slide for slide in document["slides"]
            if slide.get("role") == "content" and slide.get("section") == sections[0]]


def _with_components(document: dict) -> dict:
    """document with the four case components set as the bodies of its risk slides and its first decision slide."""
    risk = _content_slides(document, "risk")
    decision = _content_slides(document, "decision")
    if len(risk) < len(RISK_KINDS) or not decision:
        raise SystemExit("base-case needs %d content slides in its risk section and one in its decision section"
                         % len(RISK_KINDS))
    bodies = {id(slide): _example(kind) for slide, kind in zip(risk, RISK_KINDS)}
    bodies[id(decision[0])] = _example(DECISION_KIND)
    slides = [dict(slide, body=bodies[id(slide)], layout="full") if id(slide) in bodies else slide
              for slide in document["slides"]]
    return dict(document, slides=slides)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="make_case_components_deck.py", description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path, help="the .pptx to write")
    out = parser.parse_args(argv).out
    document = _with_components(read_document(BASE))
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "deck.json").write_text(json.dumps(document, indent=2), encoding="utf-8")
        shutil.copytree(BASE / "inputs", folder / "inputs")
        spec = load_spec(folder / "deck.json")
        result = compile_deck(spec, load_theme("jc"), out, folder / ".ucd-cache", draft=False)
    for w in result.report.warnings:
        if w.kind == "fit":
            cut = ": cut about %d%%" % w.cut_pct if w.cut_pct is not None else ""
            print("FIT %s %s %s%s" % (describe(spec, w.slide_no), w.label, w.text, cut), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
