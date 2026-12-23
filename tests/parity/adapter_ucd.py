"""Adapter that runs parity scenes on ucd.draw. Not collected by pytest.

Scene calls name a function of ucd.draw.charts, furniture, nav, blocks or primitives, with the
deck left out (it is added here) and roles passed through as they are. A motif spec becomes a callable here.
"""
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "skills" / "ultimate-consulting-deck" / "scripts"
SLIDE = "<slide>"
SLIDE_MAKERS = frozenset({"content_slide", "new_slide"})


def palette(module_dir=None):
    """Each jc colour ("RRGGBB") mapped to its role name; module_dir is unused."""
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    from ucd.draw.theme import load_theme
    theme = load_theme("jc")
    return {theme.hex(role)[1:].upper(): role for role in theme.roles}


def build(calls, module_dir=None):
    """Run the calls on ucd.draw and return the Presentation; module_dir is unused."""
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    from ucd.draw import blocks, charts, furniture, nav, primitives
    from ucd.draw.deck import Deck
    from ucd.draw.report import Report
    from ucd.draw.theme import load_theme

    with tempfile.TemporaryDirectory() as cache:
        deck = Deck(load_theme("jc"), "Harbour Line", Path(cache), Report())
        current = None
        for name, args, kwargs in calls:
            args = tuple(current if a == SLIDE else a for a in args)
            if name == "new_slide":
                current = deck.new_slide()
                continue
            if "motif" in kwargs:
                spec = kwargs["motif"]
                kwargs = {**kwargs, "motif": getattr(nav, spec[0])(*spec[1], **spec[2])}
            func = (getattr(charts, name, None) or getattr(furniture, name, None) or getattr(nav, name, None)
                    or getattr(blocks, name, None) or getattr(primitives, name))
            result = func(deck, *args, **kwargs)
            if name in SLIDE_MAKERS:
                current = result
        return deck.prs
