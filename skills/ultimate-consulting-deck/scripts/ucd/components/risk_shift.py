"""Risk shift: each risk on a strip of level bands, marked where it sits before controls and where it lands after.

risks lists ids from the risks register; each row shows the entry's name and moves from its inherent to its residual
rating. notes, when given, holds one note per risk, written at the right of its row. highlight names a risk as its
row shows it, by the entry's name and never by its id, which the checks read as prose; that risk's note is drawn bold
in the highlight role, and the ledger records that note. The block spans the content width, so the body takes a
full-width box, as layout full gives. Rows are at most STEP apart and close up to fit the box down to MIN_STEP; below
that, and for a name or note that needs more room than its box, the chart reports a fit warning.
"""
from collections.abc import Mapping

from ucd.components.base import (GHOST_FILL, GHOST_TEXT, BodyError, Ledger, RenderCtx, component, ghost_frame)
from ucd.draw.blocks import risk_shift
from ucd.draw.geometry import CW, XL, Box

LEVELS = ("Low", "Medium", "Medium-High", "High")  # risk_shift's default bands, the register's rating words
STEP = 0.95
MIN_STEP = 0.65  # each risk's name box is 0.6 tall
HEAD_ROOM = 0.8  # risk_shift's caption and band names above the first row
FIXED_H = 1.16  # risk_shift's height besides its rows: the caption, the band names and the legend
WIDTH_SLACK = 0.01


def _entries(ctx: RenderCtx, body: Mapping) -> list[Mapping]:
    """The register entry of each risk in the body, in body order."""
    register = (ctx.spec.deck.get("registers") or {}).get("risks", ())
    entries = {entry.get("id"): entry for entry in register if isinstance(entry, Mapping)}
    missing = [risk for risk in body["risks"] if risk not in entries]
    if missing:
        raise BodyError("risks %s are not in the risks register" % ", ".join(missing))
    found = [entries[risk] for risk in body["risks"]]
    odd = [entry["id"] for entry in found if entry.get("inherent") not in LEVELS or entry.get("residual") not in LEVELS]
    if odd:
        raise BodyError("risks %s need inherent and residual ratings among %s" % (", ".join(odd), ", ".join(LEVELS)))
    return found


def _notes(ctx: RenderCtx, body: Mapping, names: list[str]) -> list[tuple[str, bool]] | None:
    """Each note as shown, with whether it takes the highlight role; None when the body gives no notes. names holds
    each risk's register name, in body order."""
    notes, marked = body.get("notes"), body.get("highlight")
    if notes is not None and len(notes) != len(names):
        raise BodyError("notes needs one note per risk (%d), not %d" % (len(names), len(notes)))
    if marked is not None and (names.count(marked) != 1 or notes is None or not notes[names.index(marked)].strip()):
        raise BodyError("highlight %r must be the name of exactly one of the risks (%s), and that risk needs a note"
                        % (marked, "; ".join(names)))
    if notes is None:
        return None
    return [(ctx.text(note), name == marked) for name, note in zip(names, notes)]


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    if abs(box.x - XL) > WIDTH_SLACK or abs(box.w - CW) > WIDTH_SLACK:
        raise BodyError("a risk shift spans the content width, so it needs layout full, not a box %.2f in wide"
                        % box.w)
    entries = _entries(ctx, body)
    rows = [(ctx.text(entry.get("name", "")), entry["inherent"], entry["residual"]) for entry in entries]
    notes = _notes(ctx, body, [entry.get("name", "") for entry in entries])
    step = min(STEP, (box.h - FIXED_H) / len(rows))
    if step < MIN_STEP:
        ctx.warn_fit("risk_shift:", rows[0][0], FIXED_H + len(rows) * MIN_STEP, box.h)
        step = MIN_STEP
    risk_shift(ctx.deck, ctx.slide, rows, levels=LEVELS, notes=notes, y0=box.y + HEAD_ROOM, step=step)
    return Ledger().with_highlights(*(text for text, marked in notes or () if marked))


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    register = (ctx.spec.deck.get("registers") or {}).get("risks", ())
    entries = {entry.get("id"): entry for entry in register if isinstance(entry, Mapping)}
    lines = []
    for risk in body.get("risks", ()):
        entry = entries.get(risk)
        lines.append(ctx.text(risk) if entry is None else "%s: %s to %s" % (
            ctx.text(entry.get("name")), ctx.text(entry.get("inherent")), ctx.text(entry.get("residual"))))
    return ghost_frame(ctx, box, "Risk shift", lines)


COMPONENT = component("risk_shift", render, ghost, highlight_budget=1, text_on_fill=(
    ("inverse", "structure"), (GHOST_TEXT, GHOST_FILL)))
