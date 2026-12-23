"""Icons: bundled masks exist for every key and are tinted by theme role into the deck cache only."""
import json
from pathlib import Path

import pytest
from PIL import Image

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "ultimate-consulting-deck"
ICON_DIR = SKILL / "assets" / "icons"
ICON_MAP = json.loads((REPO / "tools" / "icons.json").read_text(encoding="utf-8"))
KEYS = tuple(ICON_MAP["small"])
BIG_KEYS = tuple(ICON_MAP["big"])
MASK_PX = 256
BIG_PX = 1024


@pytest.fixture
def make_deck(tmp_path):
    def build():
        from ucd.draw.deck import Deck
        from ucd.draw.report import Report
        from ucd.draw.theme import load_theme
        cache = tmp_path / "cache"
        return Deck(load_theme("jc"), "Harbour Line", cache, Report()), cache
    return build


@pytest.fixture
def icons():
    def load():
        from ucd.draw import icons as module
        return module
    return load


def _files(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts)


def _check_mask(path, px):
    with Image.open(path) as im:
        assert im.size == (px, px), path
        assert im.mode == "RGBA", path
        colours = im.getcolors(px * px)
    assert max(a for _, (*_rgb, a) in colours) == 255, path
    assert {tuple(rgb) for _, (*rgb, a) in colours if a} == {(255, 255, 255)}, path


def _alpha(path):
    with Image.open(path) as im:
        return im.size, im.mode, im.convert("RGBA").getchannel("A").tobytes()


def _suggested(err):
    text = str(err.value)
    return text.split("did you mean ", 1)[1].rstrip("\"'").split(", ") if "did you mean " in text else []


def test_every_icon_key_has_a_mask():
    assert len(KEYS) == 48
    # the shipped masks are exactly the mapped keys: no stray or stale file in either folder
    assert sorted(p.stem for p in ICON_DIR.glob("*.png")) == sorted(KEYS)
    assert sorted(p.stem for p in (ICON_DIR / "big").glob("*.png")) == sorted(BIG_KEYS)
    for key in KEYS:
        _check_mask(ICON_DIR / (key + ".png"), MASK_PX)
    for key in BIG_KEYS:
        _check_mask(ICON_DIR / "big" / (key + ".png"), BIG_PX)
    # the masks travel with their notice, and the public credits carry the same text
    licence = (ICON_DIR / "LICENSE").read_text(encoding="utf-8")
    assert licence.startswith("ISC License")
    credits = (REPO / "CREDITS.md").read_text(encoding="utf-8")
    heading = "## Lucide icons (ISC)"
    assert heading in credits
    assert licence in credits.split(heading, 1)[1]


def test_tinted_icon_uses_role_colour(make_deck, icons):
    deck, _ = make_deck()
    for role in ("inverse", "structure"):
        path = icons().tinted(deck, "check", role)
        with Image.open(path) as im:
            opaque = [(n, rgb) for n, (*rgb, a) in im.convert("RGBA").getcolors(MASK_PX * MASK_PX) if a == 255]
        assert opaque
        commonest = max(opaque)[1]
        expected = deck.theme.hex(role).lstrip("#")
        assert "".join("%02X" % c for c in commonest) == expected.upper(), role
    assert deck.theme.hex("structure") != deck.theme.hex("inverse")
    # a retuned role colour and a damaged cached file must not survive: the icon follows the theme
    from dataclasses import replace
    retuned = replace(deck.theme, roles={**deck.theme.roles, "structure": "#112233"})
    deck.theme = retuned
    path = icons().tinted(deck, "check", "structure")
    with Image.open(path) as im:
        opaque = [(n, rgb) for n, (*rgb, a) in im.convert("RGBA").getcolors(MASK_PX * MASK_PX) if a == 255]
    assert tuple(max(opaque)[1]) == (0x11, 0x22, 0x33)
    path.write_bytes(b"truncated")
    with Image.open(icons().tinted(deck, "check", "structure")) as im:
        assert im.size == (MASK_PX, MASK_PX)


def test_tint_writes_only_in_cache_dir(make_deck, icons):
    deck, cache = make_deck()
    before = _files(SKILL)
    small = icons().tinted(deck, "check", "inverse")
    big = icons().tinted(deck, "handshake", "structure", big=True)
    small_twin = icons().tinted(deck, "handshake", "structure")
    assert _files(SKILL) == before
    assert small == cache / "icons" / "jc-inverse-check.png"
    assert big == cache / "icons" / "jc-structure-handshake-big.png"
    assert small_twin == cache / "icons" / "jc-structure-handshake.png"
    assert small.is_file() and big.is_file()
    # big=True paints the 1024 px big mask as drawn; the plain call paints the 256 px small mask
    assert _alpha(big) == _alpha(ICON_DIR / "big" / "handshake.png")
    assert _alpha(big)[:2] == ((BIG_PX, BIG_PX), "RGBA")
    assert _alpha(small_twin) == _alpha(ICON_DIR / "handshake.png")
    assert _alpha(small_twin)[:2] == ((MASK_PX, MASK_PX), "RGBA")
    assert _alpha(small) == _alpha(ICON_DIR / "check.png")


def test_unknown_icon_suggests_names(make_deck, icons):
    deck, _ = make_deck()
    with pytest.raises(KeyError) as caught:
        icons().tinted(deck, "handshak", "inverse")
    assert "handshake" in str(caught.value)
    with pytest.raises(KeyError) as many:
        icons().tinted(deck, "hart", "inverse")  # five near matches exist; at most 3 are offered
    suggested = str(many.value).split("did you mean ", 1)[1].rstrip("\"'").split(", ")
    assert 1 <= len(suggested) <= 3
    assert "heart" in suggested
    # membership is the exact shipped mask name: no length, case or path trick reaches the file system
    for key, big in (("a" * 300, False), ("CHECK", False), ("Handshake", False), ("Handshake", True),
                     ("big/handshake", False), ("../icons/check", False), ("check", True), (["check"], False)):
        with pytest.raises(KeyError) as missing:
            icons().tinted(deck, key, "inverse", big=big)
        assert str(missing.value).strip("\"'").startswith("no %sicon " % ("big " if big else "")), key
        assert len(_suggested(missing)) <= 3, key
