"""Print the numbers README.md states, each counted from the repo itself, or write them into the README.

    python -I tools/readme_numbers.py [--write README.md]

Without --write the numbers come out as JSON. With it, the table between the two numbers markers of that file is written
again and the rest of the file stays as it is. Exit 0 when that is done, 2 when the file cannot be read or does not hold
each marker once."""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "ultimate-consulting-deck"
EXAMPLES = ROOT / "examples"
sys.path.insert(0, str(SKILL / "scripts"))

from pptx import Presentation  # noqa: E402

import ucd.checks  # noqa: E402, F401  (importing it registers every rule)
from ucd.checks.core import REGISTRY as RULES  # noqa: E402
from ucd.components import REGISTRY as COMPONENTS  # noqa: E402

START, END = "<!-- numbers:start -->", "<!-- numbers:end -->"
HEAD = "| What | How many |\n|---|---|\n"


def _slides(deck: Path) -> int:
    return len(Presentation(str(deck)).slides)


def _data_points(spec: Path) -> int:
    return len(json.loads((spec / "data.json").read_text(encoding="utf-8"))["data_points"])


def numbers() -> dict[str, int]:
    """Each row of the table: what is counted, and how many the repo holds."""
    shown, demo = EXAMPLES / "nintendo-switch", EXAMPLES / "demo-harbour-line"
    return {
        "Check rules": len(RULES),
        "Slide components": len(COMPONENTS),
        "Icons": len(list((SKILL / "assets" / "icons").glob("*.png"))),
        "Themes": len(list((SKILL / "assets" / "themes").glob("*.json"))),
        "Slides in the Nintendo Switch example": _slides(shown / "out" / "nintendo-switch.pptx"),
        "Numbers recorded with their source or formula in that example": _data_points(shown / "spec"),
        "Slides in the Nintendo strategy example": _slides(
            EXAMPLES / "nintendo-strategy" / "out" / "nintendo-strategy.pptx"),
        "Slides in the Nintendo deep example": _slides(EXAMPLES / "nintendo-deep" / "out" / "nintendo-deep.pptx"),
        "Slides in the restyled example": _slides(EXAMPLES / "nintendo-restyle" / "out" / "nintendo-restyle.pptx"),
        "Slides in the Harbour Line demo": _slides(demo / "out" / "harbour-line.pptx"),
    }


def with_numbers(text: str, counted: dict[str, int]) -> str:
    """The README's text with the table between its markers written again. ValueError unless each marker is there once,
    in order."""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise ValueError("it needs one %s and, after it, one %s" % (START, END))
    before, rest = text.split(START)
    rows = "".join("| %s | %d |\n" % row for row in counted.items())
    return before + START + "\n" + HEAD + rows + END + rest.split(END)[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--write", metavar="README", type=Path, help="write the table into this file")
    args = parser.parse_args()
    if args.write is None:
        print(json.dumps(numbers(), indent=2))
        return 0
    try:
        text = args.write.read_text(encoding="utf-8")
        args.write.write_text(with_numbers(text, numbers()), encoding="utf-8")
    except (OSError, ValueError) as err:
        print("%s: %s" % (args.write, err), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
