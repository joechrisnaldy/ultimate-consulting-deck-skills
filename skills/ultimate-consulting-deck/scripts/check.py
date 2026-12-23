"""Check a deck spec against the schema and the registered rules.

Findings go to stderr; the last stdout line is a one-line JSON summary. Exit codes: 0 when no finding is
fail-level (warn and info findings still exit 0), 1 when at least one is, 2 for an unreadable spec or bad input."""
import argparse
import dataclasses
import json
import sys
from pathlib import Path
from typing import NoReturn

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ucd.checks.core import REGISTRY, CheckContext, CheckResult, run_checks  # noqa: E402
from ucd.extract.text import ExtractIndex  # noqa: E402
from ucd.places import in_skill_folder  # noqa: E402
from ucd.spec.load import SpecError, load_spec  # noqa: E402

_PLAIN_DASHES = {0x2013: "-", 0x2014: "-"}

DESCRIPTION = "Check a deck spec against the schema and the registered rules."


class _UsageError(Exception):
    """A command-line mistake argparse found, returned to main so it too ends with the JSON summary line."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="check.py", description=DESCRIPTION)
    parser.add_argument("spec", nargs="?", help="a spec folder, or a deck.json standing alone in its folder")
    parser.add_argument("--slide", metavar="ID", help="report the findings on this slide id only")
    parser.add_argument("--report", metavar="PATH", help="also write every reported finding to this JSON file")
    parser.add_argument("--list-rules", action="store_true", help="print the registered rules and stop")
    return parser


def _input_error(message: str, counts: dict | None = None) -> int:
    """Exit 2 with the JSON summary line. counts keeps the real numbers of a run that finished before the error.
    stderr writes an en or em dash that the message echoes from the user's input as a hyphen, one character for one,
    so a caret under a quoted line stays in place."""
    print(message.translate(_PLAIN_DASHES), file=sys.stderr)
    summary = dict({"ok": False, "fails": 0, "warns": 0, "rules_run": 0, "rules_skipped": 0, "crashed": []},
                   **(counts or {}))
    print(json.dumps(dict(summary, ok=False, report=None, error=message)))
    return 2


def _list_rules() -> int:
    for rule_id in sorted(REGISTRY):
        info = REGISTRY[rule_id]
        print("%s\t%s\t%s\t%s" % (info.id, info.level, info.family, ",".join(info.modes)))
    print(json.dumps({"ok": True, "rules": len(REGISTRY)}))
    return 0


def _counts(result: CheckResult) -> dict:
    levels = [f.level for f in result.findings]
    return {"ok": result.ok, "fails": levels.count("fail"), "warns": levels.count("warn"),
            "rules_run": result.rules_run, "rules_skipped": result.rules_skipped, "crashed": list(result.crashed)}


def _print_findings(result: CheckResult) -> None:
    for f in result.findings:
        print("%s %s %s %s: %s" % (f.level.upper(), f.rule, f.slide or "-", f.pointer or "/", f.message),
              file=sys.stderr)
        print("  fix: %s" % f.fix, file=sys.stderr)


def _usage_error(parser: argparse.ArgumentParser, message: str) -> int:
    print(parser.format_usage(), end="", file=sys.stderr)
    return _input_error("check.py: %s" % message)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        return _usage_error(parser, str(exc))
    if args.list_rules:
        return _list_rules()
    if args.spec is None:
        return _usage_error(parser, "give a spec folder or deck.json, or --list-rules")
    if args.report == "":
        return _usage_error(parser, "--report needs a file path")
    if args.report and in_skill_folder(Path(args.report).parent):
        return _input_error("check.py: the report %s is inside the skill folder; give another path" % args.report)
    try:
        spec = load_spec(Path(args.spec))
    except (SpecError, OSError) as exc:  # load_spec turns its own OSErrors into SpecError; this is a second guard
        return _input_error("check.py: cannot load the spec %s\n%s" % (args.spec, exc))
    if args.slide is not None and args.slide not in spec.origin:
        return _input_error("check.py: no slide has the id %r; the ids are %s"
                            % (args.slide, ", ".join(spec.origin) or "none"))
    result = run_checks(spec, CheckContext(extracted=ExtractIndex.for_spec(spec), only_slide=args.slide))
    _print_findings(result)
    summary = dict(_counts(result), report=None)
    if args.report:
        report = Path(args.report)
        content = dict(_counts(result), findings=[dataclasses.asdict(f) for f in result.findings])
        try:
            report.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            return _input_error("check.py: cannot write the report %s: %s" % (report, exc.strerror), _counts(result))
        summary["report"] = str(report)
    print(json.dumps(summary))
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
