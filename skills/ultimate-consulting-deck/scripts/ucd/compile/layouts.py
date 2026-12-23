"""Layout presets: each turns the body box into named slots for the bodies of a slotted slide.

full gives main; split_50, split_55 and split_60 give left and right, the left taking that share of the width;
split_band gives left and right over a band slot along the bottom; panels_2, panels_3 and panels_4 give p1 to pN, side
by side and equally wide.
"""
from collections.abc import Callable, Mapping
from types import MappingProxyType

from ucd.draw.geometry import Box

SPLIT_GAP = 0.3
PANEL_GAP = 0.25
BAND_H = 0.95
BAND_GAP = 0.25


def _full(box: Box) -> Mapping[str, Box]:
    return MappingProxyType({"main": box})


def _split(left_share: int) -> Callable[[Box], Mapping[str, Box]]:
    def slots(box: Box) -> Mapping[str, Box]:
        left, right = box.split_h((left_share, 100 - left_share), gap=SPLIT_GAP)
        return MappingProxyType({"left": left, "right": right})
    return slots


def _split_band(box: Box) -> Mapping[str, Box]:
    top = Box(box.x, box.y, box.w, box.h - BAND_H - BAND_GAP)
    left, right = top.split_h((50, 50), gap=SPLIT_GAP)
    return MappingProxyType({"left": left, "right": right, "band": Box(box.x, box.y + box.h - BAND_H, box.w, BAND_H)})


def _panels(count: int) -> Callable[[Box], Mapping[str, Box]]:
    def slots(box: Box) -> Mapping[str, Box]:
        parts = box.split_h([1] * count, gap=PANEL_GAP)
        return MappingProxyType({"p%d" % (k + 1): part for k, part in enumerate(parts)})
    return slots


LAYOUTS: Mapping[str, Callable[[Box], Mapping[str, Box]]] = MappingProxyType({
    "full": _full,
    "split_50": _split(50),
    "split_55": _split(55),
    "split_60": _split(60),
    "split_band": _split_band,
    "panels_2": _panels(2),
    "panels_3": _panels(3),
    "panels_4": _panels(4),
})
