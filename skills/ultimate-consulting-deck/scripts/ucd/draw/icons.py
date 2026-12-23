"""Bundled icon masks, tinted with a theme role colour and cached in the deck cache folder."""
import difflib
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image

ICON_DIR = Path(__file__).resolve().parents[3] / "assets" / "icons"
MAX_SUGGESTIONS = 3


@lru_cache(maxsize=None)
def _mask_names(folder: Path) -> frozenset:
    """Names (file stems) of the masks shipped in one folder, listed once per process."""
    return frozenset(p.stem for p in folder.glob("*.png"))


def _mask_path(key: str, big: bool) -> Path:
    # Membership is an exact match against the shipped names, never a file system lookup, so a
    # long, wrong-case or path-like key is a KeyError on every platform.
    folder = ICON_DIR / "big" if big else ICON_DIR
    known = _mask_names(folder)
    if not isinstance(key, str) or key not in known:
        close = difflib.get_close_matches(str(key), sorted(known), n=MAX_SUGGESTIONS)
        hint = "; did you mean " + ", ".join(close) if close else ""
        raise KeyError("no %sicon %r%s" % ("big " if big else "", key, hint))
    return folder / (key + ".png")


def tinted(deck, key: str, role: str, big: bool = False) -> Path:
    """Path of the icon painted in the theme role's colour; re-made on every call under <cache>/icons/."""
    mask_path = _mask_path(key, big)
    rgb = deck.theme.rgb(role)
    out_dir = deck.cache_dir / "icons"
    out = out_dir / ("%s-%s-%s%s.png" % (deck.theme.name, role, key, "-big" if big else ""))
    out_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(mask_path) as mask:
        alpha = mask.convert("RGBA").getchannel("A")
    solid = Image.new("RGBA", alpha.size, (rgb[0], rgb[1], rgb[2], 255))
    solid.putalpha(alpha)
    # Re-tinted on every call (cheap) so the icon follows the theme role; written to a temp
    # file and swapped in, so an interrupted or concurrent build never leaves a truncated PNG.
    tmp = out.with_name("%s.%d.tmp" % (out.name, os.getpid()))
    try:
        solid.save(tmp, format="PNG")
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
    return out
