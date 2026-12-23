"""Write a new spec folder to fill in: a storyline of [Insert ...] texts and ghost slides that check.py passes.

    python -I scripts/new_spec.py --mode case --slug SLUG --questions N [--slides-per-question M] [--dir PATH]
    python -I scripts/new_spec.py --mode strategy --slug SLUG --storyline TYPE [--dir PATH]
    python -I scripts/new_spec.py --mode quick --slug SLUG [--slides N] [--dir PATH]

Writes <dir>/<slug>/ with deck.json, data.json and slides/01.json onwards, from templates. No data points are written.
An existing folder is never touched, and nothing is written inside the skill folder.

In case mode each question gets a section, an exec row and M ghost slides: facts and verdict, with analysis between
them at 3 (the default) and analysis then implications at 4. Every question is of kind analysis; change it to decision
or risk where the case asks for a choice or its risks. In strategy mode the storyline, a file of templates/strategy,
gives the sections, their exec rows and their ghost slides, and three options where the storyline turns on a choice.
In quick mode the deck is N ghost slides, 1 (the default) to 5, and nothing else.

Diagnostics go to stderr; the last stdout line is a one-line JSON summary. Exit codes: 0 written, 2 usage or input
error."""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any, NoReturn

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ucd.places import exists, in_skill_folder  # noqa: E402

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
CASE = "case"
STRATEGY = "strategy"
QUICK = "quick"
MODES = (CASE, STRATEGY, "deep", "restyle", QUICK)
# the options that belong to one mode, by the mode this version writes; one given with another mode is refused
OWN_OPTIONS = {CASE: ("--questions", "--slides-per-question"), STRATEGY: ("--storyline",),
               QUICK: ("--slides",)}
STORYLINES = tuple(sorted(path.stem for path in (TEMPLATES / STRATEGY).glob("*.json")))
# the slides of one question, by how many there are; U-C1 asks for 2 to 4 per section
SLIDE_PARTS = {2: ("facts", "verdict"), 3: ("facts", "analysis", "verdict"),
               4: ("facts", "analysis", "implications", "verdict")}
DEFAULT_SLIDES = 3
# the most questions a finished deck can hold: with ten, the executive summary's rows pass the line where content stops,
# and the spec has no field that moves them
MAX_QUESTIONS = 9
MAX_QUICK_SLIDES = 5  # as U-S2 allows
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]*")
NUMBER = "{n}"  # in a template, the number of the question; a list item that holds it is written once per question
_PLAIN_DASHES = {0x2013: "-", 0x2014: "-"}  # stderr echoes the arguments, and the skill never writes a dash


class _UsageError(Exception):
    """A command-line mistake argparse found, returned to main so it too ends with the JSON summary line."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="new_spec.py", description=__doc__.splitlines()[0])
    parser.add_argument("--mode", required=True, choices=MODES, help="the kind of deck; this version writes %s" % ", ".join(OWN_OPTIONS))
    parser.add_argument("--slug", required=True, help="the name of the new folder, and so of the deck built from it")
    parser.add_argument("--questions", type=int, metavar="N",
                        help="how many questions the case asks, 1 to %d" % MAX_QUESTIONS)
    parser.add_argument("--slides-per-question", type=int, metavar="M",
                        help="%d to %d (default %d)" % (min(SLIDE_PARTS), max(SLIDE_PARTS), DEFAULT_SLIDES))
    parser.add_argument("--storyline", metavar="TYPE", help="the storyline of a strategy deck: " + ", ".join(STORYLINES))
    parser.add_argument("--slides", type=int, metavar="N",
                        help="how many slides a quick deck has, 1 to %d (default 1)" % MAX_QUICK_SLIDES)
    parser.add_argument("--dir", default=".", metavar="PATH",
                        help="the folder to write the new folder in (default the current folder)")
    return parser


def _input_error(message: str) -> int:
    print(message.translate(_PLAIN_DASHES), file=sys.stderr)
    print(json.dumps({"ok": False, "spec": None, "questions": 0, "slides": 0, "error": message}))
    return 2


def _stray_option(args: argparse.Namespace) -> str | None:
    """What is wrong when an option of one mode is given with another."""
    for mode, options in OWN_OPTIONS.items():
        for option in options:
            if mode != args.mode and getattr(args, option[2:].replace("-", "_")) is not None:
                return "%s is an option of --mode %s, not of --mode %s" % (option, mode, args.mode)
    return None


def _case_problem(args: argparse.Namespace) -> str | None:
    if args.questions is None or args.questions < 1:
        return "--mode %s needs --questions, the number of questions the case asks, at least 1" % CASE
    if args.questions > MAX_QUESTIONS:
        return ("--questions must be at most %d, not %d: the executive summary has no room for more, so the deck could "
                "never be final; merge questions that share an answer, or make two decks"
                % (MAX_QUESTIONS, args.questions))
    if args.slides_per_question not in (None, *SLIDE_PARTS):
        return "--slides-per-question must be %d to %d, not %d" % (min(SLIDE_PARTS), max(SLIDE_PARTS),
                                                                   args.slides_per_question)
    return None


def _strategy_problem(args: argparse.Namespace) -> str | None:
    if args.storyline in STORYLINES:
        return None
    given = "" if args.storyline is None else ", not %r" % args.storyline
    return "--mode %s needs --storyline, one of %s%s" % (STRATEGY, ", ".join(STORYLINES), given)


def _quick_problem(args: argparse.Namespace) -> str | None:
    if args.slides is None or 1 <= args.slides <= MAX_QUICK_SLIDES:
        return None
    return ("--slides must be 1 to %d, not %d; a longer deck needs a storyline, which --mode %s gives"
            % (MAX_QUICK_SLIDES, args.slides, STRATEGY))


def _problem(args: argparse.Namespace) -> str | None:
    if args.mode not in OWN_OPTIONS:
        return "--mode %s arrives in a later version; this version writes %s" % (
            args.mode, ", ".join("--mode " + mode for mode in OWN_OPTIONS))
    if not SLUG.fullmatch(args.slug):
        return ("--slug must be lowercase letters, digits, hyphens and underscores, starting with a letter or digit, "
                "not %r" % args.slug)
    own = {CASE: _case_problem, STRATEGY: _strategy_problem, QUICK: _quick_problem}[args.mode]
    return _stray_option(args) or own(args)


def _template(mode: str, name: str) -> Any:
    return json.loads((TEMPLATES / mode / name).read_text(encoding="utf-8"))


def _numbered(node: Any, number: int) -> Any:
    """A copy of node with every {n} written as number."""
    return json.loads(json.dumps(node).replace(NUMBER, str(number)))


def _repeated(items: list, questions: int) -> list:
    """The items of a template list: one that holds {n} once per question, any other once."""
    return [copy for item in items
            for copy in ([_numbered(item, n) for n in range(1, questions + 1)] if NUMBER in json.dumps(item)
                         else [item])]


def _files(deck: dict, slides: list[dict]) -> dict[str, Any]:
    return {"deck.json": deck, "data.json": _template(CASE, "data.json"),
            **{"slides/%02d.json" % k: slide for k, slide in enumerate(slides, start=1)}}


def case_files(questions: int, slides_per_question: int) -> dict[str, Any]:
    """The JSON document of each file of a case spec, by its path in the spec folder."""
    deck = _template(CASE, "deck.json")
    story = deck["storyline"]
    story = {**story, **{key: _repeated(story[key], questions) for key in ("questions", "exec_rows")}}
    deck = {**deck, "storyline": story, "sections": _repeated(deck["sections"], questions)}
    parts = [_template(CASE, "slide-%s.json" % part) for part in SLIDE_PARTS[slides_per_question]]
    slides = [_numbered(part, n) for n in range(1, questions + 1) for part in parts]
    return _files(deck, slides)


def strategy_files(storyline: str) -> dict[str, Any]:
    """The JSON document of each file of a strategy spec that follows the storyline, by its path in the spec folder."""
    base, story = _template(CASE, "deck.json"), _template(STRATEGY, storyline + ".json")
    options = [{"id": "option-%d" % k, "name": name, **({"winner": True} if k == 1 else {})}
               for k, name in enumerate(story["options"], start=1)]
    rows = [{"label": s["label"], "text": s["text"], "section": s["id"]} for s in story["sections"]]
    deck = {**base, "meta": {**base["meta"], "mode": STRATEGY, "dividers": False},
            "storyline": {"type": storyline, "answer": story["answer"],
                          "exec_rows": [*rows, {"label": "Bottom line", "text": story["bottom_line"]}]},
            "sections": [{"id": s["id"], "title": s["title"]} for s in story["sections"]],
            "registers": {**base["registers"], "options": options}}
    slides = [{"id": slide["id"], "role": "content", "section": s["id"], "status": "ghost", "title": slide["title"],
               "source": "Source: [Insert where this comes from]"} for s in story["sections"] for slide in s["slides"]]
    return _files(deck, slides)


def quick_files(slides: int) -> dict[str, Any]:
    """The JSON document of each file of a quick spec, by its path in the spec folder."""
    base = _template(CASE, "deck.json")
    deck = {**{key: value for key, value in base.items() if key != "sections"},
            "meta": {**base["meta"], "mode": QUICK}, "storyline": {}}
    return _files(deck, [_numbered(_template(QUICK, "slide.json"), n) for n in range(1, slides + 1)])


def _scaffold(args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, Any]]:
    """The files of the new spec, and what the summary line says of it."""
    if args.mode == STRATEGY:
        files = strategy_files(args.storyline)
        told = {"storyline": args.storyline, "sections": len(files["deck.json"]["sections"])}
    elif args.mode == QUICK:
        files, told = quick_files(args.slides or 1), {}
    else:
        files = case_files(args.questions, args.slides_per_question or DEFAULT_SLIDES)
        told = {"questions": args.questions}
    return files, {**told, "slides": sum(1 for name in files if name.startswith("slides/"))}


def _write(root: Path, files: dict[str, Any]) -> None:
    """Write the files into root, a new folder, which must not exist; a write that fails takes the folder away."""
    root.parent.mkdir(parents=True, exist_ok=True)
    root.mkdir()
    try:
        (root / "slides").mkdir()
        for name, document in files.items():
            (root / name).write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError:
        shutil.rmtree(root, ignore_errors=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        print(parser.format_usage(), end="", file=sys.stderr)
        return _input_error("new_spec.py: %s" % exc)
    problem = _problem(args)
    if problem:
        return _input_error("new_spec.py: %s" % problem)
    root = Path(args.dir) / args.slug
    try:
        if in_skill_folder(root):
            return _input_error("new_spec.py: %s is inside the skill folder; give another --dir" % root)
        if exists(root):  # inside the try: it raises when the system refuses to look at the path
            return _input_error("new_spec.py: %s already exists; give another --slug or --dir" % root)
        files, told = _scaffold(args)
        _write(root, files)
    except OSError as exc:
        return _input_error("new_spec.py: cannot write %s: %s" % (exc.filename or root, exc.strerror or exc))
    print(json.dumps({"ok": True, "spec": str(root), **told}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
