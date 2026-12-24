"""Check a theme against contrast floors and a highlight-distance floor.

    python -I tools/theme_check.py THEME.json [...]

Prints each file's problems, or ok. Exit 0 when every file is ok, 1 when one is not."""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "ultimate-consulting-deck" / "scripts"))

from ucd.draw.theme import contrast, theme_problems  # noqa: E402

HIGHLIGHT_MIN_DE = 20.0
PAGE = "#FFFFFF"  # the background of every slide, which is no role of a theme
CONTRAST_FLOORS = (  # each pair of colours that a slide uses for text; muted is for small notes such as the source
    ("inverse", "structure", 7.0),
    ("structure", "highlight", 4.5),
    ("inverse", "secondary", 4.5),
    ("structure", "ghost", 7.0),
    ("text", "wash_good", 7.0),
    ("text", "wash_caution", 7.0),
    ("text", "wash_bad", 7.0),
    ("text", "wash_worst", 7.0),
    ("structure", "caution", 4.5),
    ("text", "page", 7.0),
    ("structure", "page", 7.0),
    ("secondary", "page", 4.5),
    ("bad", "page", 4.5),
    ("muted", "page", 4.0),
    ("text", "inverse", 7.0),
    ("text", "panel", 7.0),
    ("structure", "panel", 7.0),
    ("structure", "wash_good", 4.5),
    ("structure", "wash_caution", 4.5),
    ("structure", "wash_bad", 4.5),
    ("structure", "wash_worst", 4.5),
)


def _hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _lin(v):
    v /= 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def lab(h):
    r, g, b = map(_lin, _hex2rgb(h))
    x = (r * .4124 + g * .3576 + b * .1805) / .95047
    y = r * .2126 + g * .7152 + b * .0722
    z = (r * .0193 + g * .1192 + b * .9505) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def de2000(h1, h2):
    L1, a1, b1 = lab(h1)
    L2, a2, b2 = lab(h2)
    C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2)
    Cb = (C1 + C2) / 2
    G = .5 * (1 - math.sqrt(Cb ** 7 / (Cb ** 7 + 25 ** 7)))
    a1p, a2p = a1 * (1 + G), a2 * (1 + G)
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360
    h2p = math.degrees(math.atan2(b2, a2p)) % 360
    dL, dC = L2 - L1, C2p - C1p
    if C1p * C2p == 0:
        dh = 0
    elif abs(h2p - h1p) <= 180:
        dh = h2p - h1p
    elif h2p > h1p:
        dh = h2p - h1p - 360
    else:
        dh = h2p - h1p + 360
    dH = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dh / 2))
    Lb, Cbp = (L1 + L2) / 2, (C1p + C2p) / 2
    if C1p * C2p == 0:
        hb = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hb = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hb = (h1p + h2p + 360) / 2
    else:
        hb = (h1p + h2p - 360) / 2
    T = (1 - .17 * math.cos(math.radians(hb - 30)) + .24 * math.cos(math.radians(2 * hb))
         + .32 * math.cos(math.radians(3 * hb + 6)) - .2 * math.cos(math.radians(4 * hb - 63)))
    SL = 1 + .015 * (Lb - 50) ** 2 / math.sqrt(20 + (Lb - 50) ** 2)
    SC = 1 + .045 * Cbp
    SH = 1 + .015 * Cbp * T
    RT = -2 * math.sqrt(Cbp ** 7 / (Cbp ** 7 + 25 ** 7)) * math.sin(math.radians(60 * math.exp(-((hb - 275) / 25) ** 2)))
    return math.sqrt((dL / SL) ** 2 + (dC / SC) ** 2 + (dH / SH) ** 2 + RT * (dC / SC) * (dH / SH))


def _down(value: float) -> float:
    """Round down, so a value below a floor never prints as the floor."""
    return math.floor(value * 1000) / 1000


def check_theme(theme_dict: object) -> list[str]:
    """Return a list of problems; an empty list means the theme passes."""
    problems = theme_problems(theme_dict)
    if problems:
        return problems
    roles = theme_dict["roles"]
    colours = {**roles, "page": PAGE}
    for fg, bg, floor in CONTRAST_FLOORS:
        ratio = contrast(colours[fg], colours[bg])
        if ratio < floor:
            problems.append("%s on %s contrast %.3f is below %s" % (fg, bg, _down(ratio), floor))
    for other in ("good", "bad", "caution"):
        d = de2000(roles["highlight"], roles[other])
        if d < HIGHLIGHT_MIN_DE:
            problems.append("highlight is only dE %.3f from %s, need %s" % (_down(d), other, HIGHLIGHT_MIN_DE))
    return problems


def check_file(path: Path) -> list[str]:
    """The problems of a theme file, one of them being a name that is not the file's, which build.py refuses."""
    try:
        theme_dict = json.loads(path.read_text(encoding="utf-8"))
        problems = check_theme(theme_dict)
    except (OSError, ValueError, RecursionError) as error:
        return ["cannot be read: %s" % error]
    if not problems and theme_dict["name"] != path.stem:
        return ["name is %r but the file is %s" % (theme_dict["name"], path.name)]
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check theme files: every role is there, and text stays readable in "
                                                 "each pair of colours that the slides use for it.")
    parser.add_argument("themes", metavar="THEME.json", nargs="+", type=Path)
    failed = False
    for path in parser.parse_args(argv).themes:
        problems = check_file(path)
        failed = failed or bool(problems)
        print("\n".join("%s: %s" % (path, problem) for problem in problems or ["ok"]))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
