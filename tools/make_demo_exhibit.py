"""Draw the demo case's Exhibit 3, a bar chart whose figures are in the picture and nowhere in the case text.

    python tools/make_demo_exhibit.py <out.png>

The figures are made up and held in ROUTES below; they add up to the fleet's fuel cost in Exhibit 1 of the case. The
chart is drawn with Pillow in the skill's own Liberation Sans, so it comes out the same on every machine. Exit 0 when
the picture is written, 1 when it cannot be."""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

FONTS = Path(__file__).resolve().parent.parent / "skills" / "ultimate-consulting-deck" / "assets" / "fonts"
TITLE = "Fuel cost by route, 2025 ($ million)"
ROUTES = (("Island", 4.3), ("Airport", 2.6), ("North Shore", 1.5), ("Old Town", 1.2))
SIZE = (1400, 760)
DPI = 200
BASE_Y, TOP_Y, LEFT_X, RIGHT_X = 640, 170, 110, 1290  # the plot area, in pixels
BAR_SHARE = 0.55  # of a route's slot
INK, GREY, BAR, PAPER = "#222222", "#8A8A8A", "#5B7083", "#FFFFFF"


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def draw() -> Image.Image:
    image = Image.new("RGB", SIZE, PAPER)
    pen = ImageDraw.Draw(image)
    bold, plain = _font("LiberationSans-Bold.ttf", 40), _font("LiberationSans-Regular.ttf", 36)
    pen.text((LEFT_X, 60), TITLE, font=bold, fill=INK, anchor="ls")
    slot = (RIGHT_X - LEFT_X) / len(ROUTES)
    tallest = max(cost for _, cost in ROUTES)
    for place, (route, cost) in enumerate(ROUTES):
        middle = LEFT_X + slot * (place + 0.5)
        half, top = slot * BAR_SHARE / 2, BASE_Y - (BASE_Y - TOP_Y) * cost / tallest
        pen.rectangle((middle - half, top, middle + half, BASE_Y), fill=BAR)
        pen.text((middle, top - 14), "%.1f" % cost, font=bold, fill=INK, anchor="ms")
        pen.text((middle, BASE_Y + 48), route, font=plain, fill=INK, anchor="ms")
    pen.line((LEFT_X, BASE_Y, RIGHT_X, BASE_Y), fill=GREY, width=3)
    return image


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="make_demo_exhibit.py", description=__doc__.splitlines()[0])
    parser.add_argument("out", help="the PNG to write")
    out = Path(parser.parse_args(argv).out)
    try:
        draw().save(out, "PNG", dpi=(DPI, DPI))
    except OSError as exc:
        print("make_demo_exhibit.py: cannot write %s: %s" % (out, exc.strerror or exc), file=sys.stderr)
        return 1
    print("wrote %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
