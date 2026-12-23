"""Slide geometry in inches: the canvas, the content margins and a small box type."""
import math
from collections.abc import Sequence
from dataclasses import dataclass

SLIDE_W = 13.333
SLIDE_H = 7.5
XL = 0.61
XR = 12.72
CW = 12.11


def _shares(total: float, ratios: Sequence[float], gap: float) -> list:
    """Sizes that follow the ratios and leave gap between neighbours."""
    if not (math.isfinite(gap) and gap >= 0):
        raise ValueError("gap must be a finite number of inches, at least 0, got %r" % (gap,))
    if not ratios or not all(math.isfinite(r) and r >= 0 for r in ratios) or sum(ratios) <= 0:
        raise ValueError("ratios must be non-negative and sum to more than zero, got %r" % (tuple(ratios),))
    usable = total - gap * (len(ratios) - 1)
    if usable < 0:
        raise ValueError("gaps of %.2f in do not fit in %.2f in" % (gap, total))
    return [usable * r / sum(ratios) for r in ratios]


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    def split_h(self, ratios: Sequence[float], gap: float = 0.3) -> tuple["Box", ...]:
        """Side-by-side boxes with widths in the given ratios."""
        boxes, x = [], self.x
        for width in _shares(self.w, ratios, gap):
            boxes.append(Box(x, self.y, width, self.h))
            x += width + gap
        return tuple(boxes)

    def split_v(self, ratios: Sequence[float], gap: float = 0.3) -> tuple["Box", ...]:
        """Stacked boxes with heights in the given ratios."""
        boxes, y = [], self.y
        for height in _shares(self.h, ratios, gap):
            boxes.append(Box(self.x, y, self.w, height))
            y += height + gap
        return tuple(boxes)

    def inset(self, d: float) -> "Box":
        """The box shrunk by d on every side; d may not exceed half the width or height."""
        if not (math.isfinite(d) and 2 * d <= min(self.w, self.h)):
            raise ValueError("an inset of %r in does not fit in a %.2f x %.2f in box" % (d, self.w, self.h))
        return Box(self.x + d, self.y + d, self.w - 2 * d, self.h - 2 * d)


BODY = Box(0.61, 1.55, 12.11, 5.20)
