"""Residual table: every risk in the risks register, one row each: its name, the further actions planned for it, its
rating after action on a pill, and a note.

The body holds no rows. They are read from registers.risks in register order, as the risk table reads them. Each
further action takes a line of its own, and a risk with none shows NO_ACTION. The note column shows the register's
note. A risk rated higher after action than before shows that rise there in bold, naming its rating before action,
then its note, which U-R3 asks the register for, so the rise is read with its reason. Texts may hold {tokens}. What the
actions and note cells say comes from ucd.spec.registers, so the checks know it. The rows are laid out by
risk_table.draw_rows. Nothing is drawn in the highlight role.
"""
from collections.abc import Mapping

from ucd.components.base import GHOST_FILL, GHOST_TEXT, BodyError, Ledger, RenderCtx, component, ghost_frame
from ucd.components.risk_table import MIN_TEXT_W, REGISTER, draw_rows, register_entries, register_risks
from ucd.components.table import FIXED_W
from ucd.draw.geometry import Box
from ucd.spec.registers import NO_ACTION, risk_actions, risk_note, risk_rises

HEADERS = ("Risk", "Further actions", "After action", "Note")
ALIGNS = ("l", "l", "c", "l")
SHARES = (0.3, 0.4, 0.3)  # of the width the pill column leaves: the risk, its actions and its note


def _actions(ctx: RenderCtx, risk: Mapping) -> tuple[str, str]:
    actions = risk_actions(risk)
    return ("txt", "\n".join(ctx.text(action) for action in actions)) if actions else ("grey", NO_ACTION)


def _note(ctx: RenderCtx, risk: Mapping) -> tuple[str, str]:
    """The note cell: the register's note, after the rise in bold when the rating after action is the higher."""
    return "bold" if risk_rises(risk) else "txt", ctx.text(risk_note(risk))


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    risks = register_risks(ctx)
    rest = box.w - FIXED_W["pill"]
    if rest * min(SHARES) < MIN_TEXT_W:
        raise BodyError("a residual table needs a box at least %.2f in wide, not %.2f in"
                        % (FIXED_W["pill"] + MIN_TEXT_W / min(SHARES), box.w))
    widths = [rest * SHARES[0], rest * SHARES[1], FIXED_W["pill"], rest * SHARES[2]]
    rows = [[("bold", ctx.text(risk.get("name"))), _actions(ctx, risk), ("pill", risk["residual"]), _note(ctx, risk)]
            for risk in risks]
    draw_rows(ctx, "residual_table:", HEADERS, widths, rows, ALIGNS, box)
    return Ledger()


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = ["%s: %s after action" % (ctx.text(risk.get("name")), ctx.text(risk.get("residual")))
             for risk in register_entries(ctx, REGISTER)]
    return ghost_frame(ctx, box, "Residual risk table", lines)


COMPONENT = component("residual_table", render, ghost, highlight_budget=0, text_on_fill=(
    ("inverse", "structure"), ("structure", "wash_good"), ("structure", "wash_caution"), ("structure", "wash_bad"),
    ("structure", "wash_worst"), (GHOST_TEXT, GHOST_FILL)))
