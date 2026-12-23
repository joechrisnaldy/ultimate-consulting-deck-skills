"""Print what a slide body of one kind may hold: its schema fragment and an example that passes it.

    python -I scripts/spec_help.py --kind KIND
    python -I scripts/spec_help.py --list

--kind prints Schema: and the kind's fragment, then what to write where the fragment says $ref #/$defs/point, then
Example: and the example the skill ships for the kind. --list prints every kind, one per line. The last stdout line is a
one-line JSON summary. Exit codes: 0 ok, 2 usage error."""
import argparse
import json
import sys
from pathlib import Path
from typing import NoReturn

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ucd.spec.validate import load_fragments  # noqa: E402

# read as files, so the script runs without python-pptx, which importing ucd.components needs
EXAMPLES = Path(__file__).resolve().parent / "ucd" / "components" / "examples"
POINT_REF = "#/$defs/point"
POINT_NOTE = ('Where the schema says "$ref": "%s", write {"data_ref": "<data point id>"}, or {"placeholder": true, '
              '"label": "<text>"} while the number is missing.' % POINT_REF)
_PLAIN_DASHES = {0x2013: "-", 0x2014: "-"}  # stderr echoes the arguments, and the skill never writes a dash


class _UsageError(Exception):
    """A command-line mistake argparse found, returned to main so it too ends with the JSON summary line."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="spec_help.py", description=__doc__.splitlines()[0])
    wanted = parser.add_mutually_exclusive_group(required=True)
    wanted.add_argument("--kind", help="the body kind to print the schema and an example of")
    wanted.add_argument("--list", action="store_true", help="print every body kind and stop")
    return parser


def _input_error(message: str) -> int:
    print(message.translate(_PLAIN_DASHES), file=sys.stderr)
    print(json.dumps({"ok": False, "error": message}))
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        print(parser.format_usage(), end="", file=sys.stderr)
        return _input_error("spec_help.py: %s" % exc)
    fragments = load_fragments()
    if args.list:
        print("\n".join(sorted(fragments)))
        print(json.dumps({"ok": True, "kinds": len(fragments)}))
        return 0
    if args.kind not in fragments:
        return _input_error("spec_help.py: no body kind is called %r; the kinds are %s"
                            % (args.kind, ", ".join(sorted(fragments))))
    example = json.loads((EXAMPLES / (args.kind + ".json")).read_text(encoding="utf-8"))
    schema = json.dumps(fragments[args.kind], indent=2)
    note = "\n%s\n" % POINT_NOTE if POINT_REF in schema else ""
    print("Schema:\n%s\n%s\nExample:\n%s" % (schema, note, json.dumps(example, indent=2)))
    print(json.dumps({"ok": True, "kind": args.kind}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
