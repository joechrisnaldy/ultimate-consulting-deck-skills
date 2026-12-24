"""Write a new spec folder to fill in: a storyline of [Insert ...] texts and ghost slides that check.py passes.

    python -I scripts/new_spec.py --mode case --slug SLUG --questions N [--slides-per-question M] [--dir PATH]
    python -I scripts/new_spec.py --mode strategy --slug SLUG --storyline TYPE [--dir PATH]
    python -I scripts/new_spec.py --mode deep --slug SLUG [--branches N] [--dir PATH]
    python -I scripts/new_spec.py --mode quick --slug SLUG [--slides N] [--dir PATH]
    python -I scripts/new_spec.py --mode restyle --slug SLUG --from OLD.pptx [--timeout S] [--dir PATH]

Writes <dir>/<slug>/ with deck.json, data.json and slides/01.json onwards, from templates. No data points are written.
An existing folder is never touched, and nothing is written inside the skill folder.

In case mode each question gets a section, an exec row and M ghost slides: facts and verdict, with analysis between
them at 3 (the default) and analysis then implications at 4. Every question is of kind analysis; change it to decision
or risk where the case asks for a choice or its risks. In strategy mode the storyline, a file of templates/strategy,
gives the sections, their exec rows and their ghost slides, and three options where the storyline turns on a choice.
In deep mode the issue tree has N branches, 3 (the default) to 5, of two claims each. Each branch gets a section with
one slide per claim, between a section for the question and those for the answer and the next steps.
In quick mode the deck is N ghost slides, 1 (the default) to 5, and nothing else. In restyle mode the old deck is read
into the new folder, as extract.py does, and gives one ghost slide for each of its slides, the map from the old slides
to the new ones, and old-deck.json, which lists the numbers and pictures of each. A WARN line names each old slide that
leads to no new one.

Diagnostics go to stderr; the last stdout line is a one-line JSON summary. Exit codes: 0 written, 2 usage or input
error, 143 when a SIGTERM stopped the run, 129 when a SIGHUP did."""
import argparse
import json
import re
import shutil
import signal
import sys
from pathlib import Path
from typing import Any, NoReturn

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ucd.extract.run import kind_of, run_all  # noqa: E402
from ucd.places import exists, in_skill_folder, is_file  # noqa: E402
from ucd.spec.from_old_deck import LISTING, restyle_files  # noqa: E402

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
CASE = "case"
STRATEGY = "strategy"
DEEP = "deep"
QUICK = "quick"
RESTYLE = "restyle"
# the options that belong to one mode; one given with another mode is refused
OWN_OPTIONS = {CASE: ("--questions", "--slides-per-question"), STRATEGY: ("--storyline",), DEEP: ("--branches",),
               RESTYLE: ("--from", "--timeout"), QUICK: ("--slides",)}
MODES = tuple(OWN_OPTIONS)
STORYLINES = tuple(sorted(path.stem for path in (TEMPLATES / STRATEGY).glob("*.json")))
# the slides of one question, by how many there are; U-C1 asks for 2 to 4 per section
SLIDE_PARTS = {2: ("facts", "verdict"), 3: ("facts", "analysis", "verdict"),
               4: ("facts", "analysis", "implications", "verdict")}
DEFAULT_SLIDES = 3
# the most questions a finished deck can hold: with ten, the executive summary's rows pass the line where content stops,
# and the spec has no field that moves them
MAX_QUESTIONS = 9
MAX_QUICK_SLIDES = 5  # as U-S2 allows
BRANCHES = (3, 5)  # as U-D1 allows; without --branches, the fewest
READ_SECONDS = 120  # for reading the old deck, as extract.py allows a file
MAX_READ_SECONDS = 86400
STOP_SIGNALS = tuple(getattr(signal, name) for name in ("SIGTERM", "SIGHUP") if hasattr(signal, name))
OLD_KIND = "pptx"
MOST_TITLE = 60  # characters of an old title that a warning quotes
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]*")
NUMBER = "{n}"  # in a template, the number of the question; a list item that holds it is written once per question
_PLAIN_DASHES = {0x2013: "-", 0x2014: "-"}  # stderr echoes the arguments, and the skill never writes a dash


class _UsageError(Exception):
    """A command-line mistake argparse found, returned to main so it too ends with the JSON summary line."""


class _OldDeckError(Exception):
    """An old deck that cannot be read."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="new_spec.py", description=__doc__.splitlines()[0])
    parser.add_argument("--mode", required=True, choices=MODES,
                        help="the kind of deck")
    parser.add_argument("--slug", required=True, help="the name of the new folder, and so of the deck built from it")
    parser.add_argument("--questions", type=int, metavar="N",
                        help="how many questions the case asks, 1 to %d" % MAX_QUESTIONS)
    parser.add_argument("--slides-per-question", type=int, metavar="M",
                        help="%d to %d (default %d)" % (min(SLIDE_PARTS), max(SLIDE_PARTS), DEFAULT_SLIDES))
    parser.add_argument("--storyline", metavar="TYPE",
                        help="the storyline of a strategy deck: " + ", ".join(STORYLINES))
    parser.add_argument("--branches", type=int, metavar="N",
                        help="how many branches the issue tree of a deep deck has, %d to %d (default %d)"
                        % (*BRANCHES, BRANCHES[0]))
    parser.add_argument("--slides", type=int, metavar="N",
                        help="how many slides a quick deck has, 1 to %d (default 1)" % MAX_QUICK_SLIDES)
    parser.add_argument("--from", metavar="OLD", help="the old deck a restyle starts from, a .pptx file")
    parser.add_argument("--timeout", type=float, metavar="S",
                        help="how many seconds reading the old deck may take (default %d)" % READ_SECONDS)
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


def _deep_problem(args: argparse.Namespace) -> str | None:
    if args.branches is None or BRANCHES[0] <= args.branches <= BRANCHES[1]:
        return None
    fix = ("add the branch that is missing, or split one that asks two things" if args.branches < BRANCHES[0] else
           "merge branches that ask the same thing, or cut one and say why")
    return "--branches must be %d to %d, not %d; %s" % (*BRANCHES, args.branches, fix)


def _quick_problem(args: argparse.Namespace) -> str | None:
    if args.slides is None or 1 <= args.slides <= MAX_QUICK_SLIDES:
        return None
    return ("--slides must be 1 to %d, not %d; a longer deck needs a storyline, which --mode %s gives"
            % (MAX_QUICK_SLIDES, args.slides, STRATEGY))


def _restyle_problem(args: argparse.Namespace) -> str | None:
    old = getattr(args, "from")
    if not old:
        return "--mode %s needs --from, the old deck as a .pptx file" % RESTYLE
    if kind_of(Path(old)) != OLD_KIND:
        return "--from must be a .pptx file, not %s; save the old deck as .pptx first" % old
    if args.timeout is not None and not 0 < args.timeout <= MAX_READ_SECONDS:  # also false for nan and inf
        return "--timeout must be a number of seconds above 0 and at most %d" % MAX_READ_SECONDS
    return None if is_file(Path(old)) else "no such file: %s" % old


def _problem(args: argparse.Namespace) -> str | None:
    if not SLUG.fullmatch(args.slug):
        return ("--slug must be lowercase letters, digits, hyphens and underscores, starting with a letter or digit, "
                "not %r" % args.slug)
    own = {CASE: _case_problem, STRATEGY: _strategy_problem, DEEP: _deep_problem,
           QUICK: _quick_problem, RESTYLE: _restyle_problem}[args.mode]
    return _stray_option(args) or own(args)


def _template(mode: str, name: str) -> Any:
    return json.loads((TEMPLATES / mode / name).read_text(encoding="utf-8"))


def _numbered(node: Any, number: int) -> Any:
    """A copy of node with every {n} written as number."""
    return json.loads(json.dumps(node).replace(NUMBER, str(number)))


def _repeated(items: list, times: int) -> list:
    """The items of a template list: one that holds {n} once per question or branch, any other once."""
    return [copy for item in items
            for copy in ([_numbered(item, n) for n in range(1, times + 1)] if NUMBER in json.dumps(item)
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


def _story_files(story: dict, meta: dict, told: dict, registers: dict) -> dict[str, Any]:
    """The JSON document of each file of a spec whose sections, exec rows and ghost slides come from a story template.
    meta, told and registers go into the deck's meta, storyline and registers."""
    base = _template(CASE, "deck.json")
    rows = [{"label": s["label"], "text": s["text"], "section": s["id"]} for s in story["sections"]]
    deck = {**base, "meta": {**base["meta"], **meta},
            "storyline": {**told, "answer": story["answer"],
                          "exec_rows": [*rows, {"label": "Bottom line", "text": story["bottom_line"]}]},
            "sections": [{"id": s["id"], "title": s["title"]} for s in story["sections"]],
            "registers": {**base["registers"], **registers}}
    slides = [{"id": slide["id"], "role": "content", "section": s["id"], "status": "ghost", "title": slide["title"],
               **{key: slide[key] for key in ("tests", "body") if key in slide},
               "source": "Source: [Insert where this comes from]"} for s in story["sections"] for slide in s["slides"]]
    return _files(deck, slides)


def strategy_files(storyline: str) -> dict[str, Any]:
    """The JSON document of each file of a strategy spec that follows the storyline, by its path in the spec folder."""
    story = _template(STRATEGY, storyline + ".json")
    options = [{"id": "option-%d" % k, "name": name, **({"winner": True} if k == 1 else {})}
               for k, name in enumerate(story["options"], start=1)]
    return _story_files(story, {"mode": STRATEGY, "dividers": False}, {"type": storyline}, {"options": options})


def deep_files(branches: int) -> dict[str, Any]:
    """The JSON document of each file of a deep spec, by its path in the spec folder."""
    story = _template(DEEP, "deck.json")
    return _story_files({**story, "sections": _repeated(story["sections"], branches)}, {"mode": DEEP}, {},
                        {"branches": _repeated(story["branches"], branches)})


def quick_files(slides: int) -> dict[str, Any]:
    """The JSON document of each file of a quick spec, by its path in the spec folder."""
    base = _template(CASE, "deck.json")
    deck = {**{key: value for key, value in base.items() if key != "sections"},
            "meta": {**base["meta"], "mode": QUICK}, "storyline": {}}
    return _files(deck, [_numbered(_template(QUICK, "slide.json"), n) for n in range(1, slides + 1)])


def _warn(old: Path, message: str) -> None:
    print(("WARN %s: %s" % (old.name, message)).translate(_PLAIN_DASHES), file=sys.stderr)


def _from_old_deck(old: Path, root: Path, seconds: float) -> tuple[dict[str, Any], dict[str, Any]]:
    """The files of a restyle and what the summary line says of it, once the old deck is read into root."""
    [entry] = run_all([old], root, seconds)["inputs"]
    for warning in entry["warnings"]:
        _warn(old, warning)
    if not entry["pages"]:
        raise _OldDeckError("cannot start from %s: %s" % (old, "; ".join(entry["warnings"]) or "it has no slides"))
    text = (root / entry["text_path"]).read_text(encoding="utf-8") if entry["text_path"] else ""
    files = restyle_files(_template(CASE, "deck.json"), old.name.translate(_PLAIN_DASHES), entry,
                          text.translate(_PLAIN_DASHES))
    listed = files[LISTING]["slides"]
    left_out = [gone for gone in files["deck.json"]["restyle"]["slides"] if not gone["to"]]
    for gone in left_out:
        _warn(old, "slide %d (%s) leads to no new slide, as %s; if it says more than that, give it one in the map"
              % (gone["from"], listed[gone["from"] - 1]["title"][:MOST_TITLE], gone["why"]))
    return files, {"old_slides": len(listed), "old_numbers": sum(len(slide["numbers"]) for slide in listed),
                   "pictures": len(entry["images"]), "warnings": len(entry["warnings"]) + len(left_out),
                   "sections": len(files["deck.json"]["sections"])}


def _scaffold(args: argparse.Namespace, root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """The files of the new spec, and what the summary line says of it. root is the new folder, which is there."""
    if args.mode == STRATEGY:
        files = strategy_files(args.storyline)
        told = {"storyline": args.storyline, "sections": len(files["deck.json"]["sections"])}
    elif args.mode == DEEP:
        branches = args.branches or BRANCHES[0]
        files = deep_files(branches)
        told = {"branches": branches, "sections": len(files["deck.json"]["sections"])}
    elif args.mode == QUICK:
        files, told = quick_files(args.slides or 1), {}
    elif args.mode == RESTYLE:
        files, told = _from_old_deck(Path(getattr(args, "from")), root, args.timeout or READ_SECONDS)
    else:
        files = case_files(args.questions, args.slides_per_question or DEFAULT_SLIDES)
        told = {"questions": args.questions}
    return files, {**told, "slides": sum(1 for name in files if name.startswith("slides/"))}


def _written(root: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Make root, a new folder, which must not exist, write the spec into it, and return what the summary line says of
    it; a run that does not get to its end takes the folder away."""
    root.parent.mkdir(parents=True, exist_ok=True)
    root.mkdir()
    try:
        files, told = _scaffold(args, root)
        (root / "slides").mkdir()
        for name, document in files.items():
            (root / name).write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except BaseException:  # a stop from the keyboard too
        shutil.rmtree(root, ignore_errors=True)
        raise
    return told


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
        told = _written(root, args)
    except _OldDeckError as exc:
        return _input_error("new_spec.py: %s" % exc)
    except OSError as exc:
        return _input_error("new_spec.py: cannot write %s: %s" % (exc.filename or root, exc.strerror or exc))
    print(json.dumps({"ok": True, "spec": str(root), **told}))
    return 0


def _stop(signum: int, frame: object) -> NoReturn:
    """End on a stop signal, as from a tool's time limit, like any error: the new folder is taken away again and the
    summary line printed."""
    for other in STOP_SIGNALS:  # a second signal must not cut the clean-up short
        signal.signal(other, signal.SIG_IGN)
    try:
        _input_error("new_spec.py was stopped before it finished")
        sys.stdout.flush()
    except OSError:  # a closed terminal takes no more output
        sys.stdout = None
    sys.exit(128 + signum)


if __name__ == "__main__":
    for number in STOP_SIGNALS:
        if signal.getsignal(number) == signal.SIG_DFL:  # one set to be ignored, as nohup does, stays ignored
            signal.signal(number, _stop)
    sys.exit(main())
