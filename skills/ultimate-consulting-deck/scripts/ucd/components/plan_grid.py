"""Plan grid: a phased plan, a chevron per phase over one labelled row per track with bullets under each phase.
A milestone is drawn at the end of the phase it names, so name the phase that finishes when it happens; for something
that opens a phase, name the phase before it. A phase takes one milestone at most.

phases names the phases in order. Each track has a label and one bullet list per phase, in phase order. Each
milestone is a caution triangle with its caption under it on one line, which ends at the triangle. A phase's end holds
one caption, so two milestones on one phase are a BodyError.
The phase chevrons cycle through the highlight, secondary and structure fills, so the first phase and every third one
after it take the highlight role, and the ledger records their names. The block spans the content width, so the body
takes a full-width box, as layout full gives. Rows are at most MAX_ROW_H tall and shrink to fit the box down to
MIN_ROW_H; below that, and for bullets, a phase name or a caption that need more room than they get, the grid reports a
fit warning. A phase name's room is its chevron's text area, as in a row of chevrons. A caption's room is its box, or
less where the caption of the milestone before it ends nearer than that, keeping a phase gap between the two.
"""
from collections.abc import Mapping

from ucd.components.base import (GHOST_FILL, GHOST_TEXT, BodyError, Ledger, RenderCtx, component, ghost_frame)
from ucd.components.chevrons import steps_fit
from ucd.draw import measure
from ucd.draw.blocks import plan_grid
from ucd.draw.geometry import CW, XL, XR, Box

HEAD_H = 1.17  # plan_grid's chevrons, milestones and the space under them, above the first track
BOTTOM_ROOM = 0.2
MAX_ROW_H = 1.0
MIN_ROW_H = 0.5
CAPTION_W, CAPTION_H, CAPTION_PT = 2.4, 0.22, 9  # plan_grid's milestone caption box, in bold
LABEL_W, LABEL_GAP = 1.95, 0.15  # plan_grid's track label column and the space after it, left of the chevrons
PHASE_H, PHASE_PT = 0.55, 11.5  # plan_grid's chevrons, their names in bold
PHASE_GAP = 0.1  # plan_grid's gap between chevrons, in whose middle a milestone ends
LAST_INSET = 0.1  # plan_grid's milestone on the last phase ends this far in from the content's right edge
PHASE_CYCLE = 3  # plan_grid's chevrons take the highlight fill on the first phase and every third one after it
WIDTH_SLACK = 0.01


def _check(body: Mapping, box: Box) -> None:
    if abs(box.x - XL) > WIDTH_SLACK or abs(box.w - CW) > WIDTH_SLACK:
        raise BodyError("a plan grid spans the content width, so it needs layout full, not a box %.2f in wide"
                        % box.w)
    phases = list(body["phases"])
    short = [k + 1 for k, track in enumerate(body["tracks"]) if len(track["bullets"]) != len(phases)]
    if short:
        raise BodyError("plan grid tracks %s need one bullet list per phase (%d)"
                        % (", ".join(map(str, short)), len(phases)))
    unknown = [m["phase"] for m in body.get("milestones", ()) if m["phase"] not in phases]
    if unknown:
        raise BodyError("milestone phases %s are not among the phases %s" % (", ".join(unknown), ", ".join(phases)))
    named = [m["phase"] for m in body.get("milestones", ())]
    twice = [phase for phase in dict.fromkeys(phases) if named.count(phase) > 1]
    if twice:
        raise BodyError("plan grid milestones must name different phases, since a phase's end holds one caption: "
                        "%s named more than once" % ", ".join(twice))


def _rooms(count: int, closes: list) -> list[float]:
    """The width each milestone's caption has on one line, given the index of the phase each closes among count
    phases: its box, or less where the caption of the milestone before it ends nearer, less PHASE_GAP."""
    left = XL + LABEL_W + LABEL_GAP
    width = (XR - left - PHASE_GAP * (count - 1)) / count
    ends = [left + (k + 1) * (width + PHASE_GAP) - PHASE_GAP / 2 for k in range(count - 1)] + [XR - LAST_INSET]
    return [min([CAPTION_W] + [ends[k] - ends[other] - PHASE_GAP for other in closes if other < k]) for k in closes]


def render(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    _check(body, box)
    phases = [ctx.text(phase) for phase in body["phases"]]
    tracks = [(ctx.text(track["label"]), [[ctx.text(item) for item in cell] for cell in track["bullets"]])
              for track in body["tracks"]]
    steps_fit(ctx, "plan_grid", phases, XR - XL - LABEL_W - LABEL_GAP, PHASE_H, PHASE_GAP, PHASE_PT)
    milestones = [(list(body["phases"]).index(m["phase"]), ctx.text(m["label"])) for m in body.get("milestones", ())]
    for (_, caption), room in zip(milestones, _rooms(len(phases), [k for k, _ in milestones])):
        ctx.warn_fit("plan_grid:", caption, measure.height_in(caption, room, CAPTION_PT, True), CAPTION_H)
    row_h = min(MAX_ROW_H, (box.h - HEAD_H - BOTTOM_ROOM) / len(tracks))
    if row_h < MIN_ROW_H:
        ctx.warn_fit("plan_grid:", tracks[0][0], HEAD_H + BOTTOM_ROOM + len(tracks) * MIN_ROW_H, box.h)
        row_h = MIN_ROW_H
    plan_grid(ctx.deck, ctx.slide, phases, tracks, milestones, top=box.y, row_h=row_h)
    return Ledger().with_highlights(*phases[::PHASE_CYCLE])


def ghost(ctx: RenderCtx, body: Mapping, box: Box) -> Ledger:
    lines = ["Phases: " + "; ".join(ctx.text(phase) for phase in body.get("phases", ()))]
    lines += ["%s: %s" % (ctx.text(track.get("label")), "; ".join(ctx.text(item) for cell in track.get("bullets", ())
                                                                   for item in cell))
              for track in body.get("tracks", ()) if isinstance(track, Mapping)]
    lines += ["Milestone after %s: %s" % (ctx.text(m.get("phase")), ctx.text(m.get("label")))
              for m in body.get("milestones", ()) if isinstance(m, Mapping)]
    return ghost_frame(ctx, box, "Plan", lines)


COMPONENT = component("plan_grid", render, ghost, highlight_budget=2, text_on_fill=(
    ("structure", "highlight"), ("inverse", "secondary"), ("inverse", "structure"), (GHOST_TEXT, GHOST_FILL)))
