"""Compile a spec into a deck: the generated navigation slides, then each slide's chrome and body.

Slides run in this order: cover, executive summary (when the storyline has exec rows), agenda (when there are
sections), then per section its divider followed by its content slides in spec order, then any content slide that
names no section, then the end slide, then the backup slides in spec order with no divider. Page numbers run on
through all of them. A body is one component, drawn in the whole body box (layout full or no layout), or slots, each
drawn in the box its layout preset names. A ghost slide's bodies are sketched with each component's ghost.

A slide's footnote line and tags follow every data point it shows: in its own text and bodies, in the register entries
its bodies name (such as an options matrix's option names) or draw row by row (such as a risk table's risks), in the
deck text it draws (the tracker's section title,
the agenda's section titles, a divider's title and question, the kicker and title on the cover, the kicker on the end
slide, the executive summary's answer, rows and source names), in the footer on every slide but the cover and the end
slide, and in the labels and bases of the notes its points earn. shown_points lists them, for the ink audit as well, and
keeps those whose label or basis the footnote line has no room for, which earn no note on that line.

A final compile stops with a BodyError naming the slide when a body's parts do not agree, when a filled slide has no
body, or when drawing a slide raises any other error; only an OSError of the cache folder is raised as it is. A draft
stamps DRAFT: CHECK FAILED on every slide, and draws a slide that cannot be drawn as a note saying why, so the draft is
always written.
"""
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from ucd.compile import chrome, nav
from ucd.compile.layouts import LAYOUTS
from ucd.components import by_kind
from ucd.components.base import BodyError, Component, Ledger, RenderCtx, plain, shown
from ucd.draw import measure
from ucd.draw.deck import Deck
from ucd.draw.geometry import BODY, CW, XL, Box
from ucd.draw.primitives import tb
from ucd.draw.report import BuildWarning, Report
from ucd.draw.theme import Theme
from ucd.spec.load import Spec
from ucd.spec.notes import follow_notes
from ucd.spec.numbers import refs_in
from ucd.spec.registers import shown_entries

FAILED_NOTE = "This slide could not be drawn: %s: %s"
NO_BODY = "a filled slide needs a body, and its slots at least one; add it, or set the status back to ghost"
FAILED_PT = 14
CORE_TEXT_CHARS = 255  # the longest text python-pptx takes for a file property


@dataclass(frozen=True)
class Planned:
    """One slide of the deck: kind is cover, exec_summary, agenda, divider, content, end or backup. slide is the
    spec's slide for content and backup, section the section of a divider or of a content slide, number the
    divider's number."""
    kind: str
    slide: Mapping | None = None
    section: Mapping | None = None
    number: int = 0


@dataclass(frozen=True)
class BuildResult:
    pptx: Path
    ledgers: tuple[Ledger, ...]
    report: Report
    draft: bool
    not_refound: frozenset[str]


def plan(spec: Spec) -> tuple[Planned, ...]:
    """The deck's slides in order; the page number of each is its position counted from 1."""
    sections = nav.sections(spec)
    slides = [slide for slide in spec.slides if isinstance(slide, Mapping)]
    content = [slide for slide in slides if slide.get("role") != "backup"]
    planned = [Planned("cover")]
    planned += [Planned("exec_summary")] if nav.exec_rows(spec) else []
    planned += [Planned("agenda")] if sections else []
    for number, section in enumerate(sections, start=1):
        planned.append(Planned("divider", section=section, number=number))
        planned += [Planned("content", slide=slide, section=section)
                    for slide in content if slide.get("section") == section.get("id")]
    known = [section.get("id") for section in sections]  # a list: a malformed id may not be hashable
    planned += [Planned("content", slide=slide) for slide in content if slide.get("section") not in known]
    planned.append(Planned("end"))
    planned += [Planned("backup", slide=slide) for slide in slides if slide.get("role") == "backup"]
    return tuple(planned)


def describe(spec: Spec, slide_no: int) -> str:
    """The slide as a reader of build.py's report finds it: its number, and its id or what it is."""
    planned = plan(spec)
    if not 0 < slide_no <= len(planned):
        return "slide %d" % slide_no
    entry = planned[slide_no - 1]
    name = entry.slide.get("id") if entry.slide is not None else entry.kind.replace("_", " ")
    return "slide %d (%s)" % (slide_no, name)


def _allowed(entry: Planned | None) -> bool:
    allow = entry.slide.get("allow_fit") if entry is not None and entry.slide is not None else None
    return isinstance(allow, Mapping) and isinstance(allow.get("reason"), str) and bool(allow["reason"].strip())


def blocking_fits(result: BuildResult, spec: Spec) -> tuple[BuildWarning, ...]:
    """The fit warnings on slides without an allow_fit that gives a reason; any of them keeps the file a draft."""
    planned = plan(spec)
    return tuple(w for w in result.report.warnings if w.kind == "fit"
                 and not _allowed(planned[w.slide_no - 1] if 0 < w.slide_no <= len(planned) else None))


def fit_fix(spec: Spec, warning: BuildWarning) -> str:
    """What to do about a blocking fit warning. A footnote line overruns only once its calculations and the estimates
    behind them have given way as far as they can, so what is left to cut is the slide's own footnotes and what its
    notes still name. A value on a benchmark line, or a rate over too short a CAGR arrow, has no text to cut: its chart
    is too small. A placeholder's name, in brackets, can be cut. A generated slide can be neither split nor given
    allow_fit, and has no footnotes of its own."""
    planned = plan(spec)
    footnote = warning.label == chrome.FOOTNOTE_LABEL
    if not 0 < warning.slide_no <= len(planned) or planned[warning.slide_no - 1].slide is not None:
        if footnote:
            return ("shorten the slide's own footnotes, or the label and basis of the data points that its Team "
                    "calculation, Estimate and Lower confidence notes name; never drop a caveat, but move it to the "
                    "body or another slide; or give the slide allow_fit with a reason")
        rate = " CAGR from " in warning.text and not warning.text.startswith("[")
        if warning.label == "column_bar:" and (rate or "on the benchmark line" in warning.text):
            return ("give the chart a larger slot or show fewer columns; if the warning stays, leave benchmark or cagr "
                    "out and state that number in the text, or give the slide allow_fit with a reason")
        return "shorten the text or split the slide, or give the slide allow_fit with a reason"
    if footnote:
        return "shorten the label and the basis of the data points its footnote names, or show fewer numbers there"
    return "shorten the text"


def _component(kind: Any) -> Component:
    try:
        return by_kind(kind)
    except KeyError as exc:
        raise BodyError(exc.args[0]) from None


def _parts(slide: Mapping) -> list[tuple[Component, Mapping, Box]]:
    """(component, body, box) for each body the slide draws. Only a slide that is not filled yet may draw none."""
    body, layout = slide.get("body"), slide.get("layout")
    if slide.get("status") == "filled" and (body is None or isinstance(body, Mapping) and not body.get("slots", True)):
        raise BodyError(NO_BODY)
    if body is None:
        return []
    if not isinstance(body, Mapping):
        raise BodyError("the body must be an object")
    if "slots" not in body:
        if layout not in (None, "full"):
            raise BodyError("one body fills the body box, so its layout is full; give slots for layout %s" % layout)
        return [(_component(body.get("kind")), body, BODY)]
    if not isinstance(layout, str) or layout not in LAYOUTS:
        raise BodyError("a body of slots needs a layout, one of %s, not %r" % (", ".join(LAYOUTS), layout))
    boxes = LAYOUTS[layout](BODY)
    slots = body["slots"] if isinstance(body["slots"], Mapping) else {}
    unknown = [name for name in slots if name not in boxes]
    if unknown:
        raise BodyError("layout %s has the slots %s, not %s" % (layout, ", ".join(boxes), ", ".join(unknown)))
    return [(_component(part.get("kind") if isinstance(part, Mapping) else None), part, boxes[name])
            for name, part in slots.items()]


def _meta(spec: Spec) -> Mapping:
    meta = spec.deck.get("meta")
    return meta if isinstance(meta, Mapping) else {}


def _named(spec: Spec, parts: list[tuple[Component, Mapping, Box]]) -> list[Mapping]:
    """What the bodies show of the register entries they name or draw (registers.shown_entries)."""
    return [entry for _, body, _ in parts for entry in shown_entries(spec.deck.get("registers"), body)]


def _refs(spec: Spec, slide: Mapping, section_title: Any, parts: list[tuple[Component, Mapping, Box]]) -> list[str]:
    """The data points a content slide shows: in its title, tracker, source line, footnotes and bodies, and in the
    register entries its bodies show."""
    refs = list(refs_in((slide.get("title", ""), section_title, slide.get("source", ""), slide.get("footnotes", ()))))
    for component, body, _ in parts:
        refs += component.refs(body)
    return refs + list(refs_in(_named(spec, parts)))


def _section_title(entry: Planned) -> Any:
    """The tracker's text, the section title; a backup slide, or a content slide in no section, has none."""
    return entry.section.get("title") if entry.section is not None else None


def _own_points(spec: Spec, entry: Planned, not_refound: frozenset[str]) -> list[str]:
    """The data points a planned slide shows outside its notes: in its own text, bodies and register entries, or the
    deck text a generated slide draws, and in the footer of a slide that has one."""
    if entry.slide is None:
        own = nav.refs(spec, entry.kind, entry.section, not_refound)
    else:
        own = _refs(spec, entry.slide, _section_title(entry), _parts(entry.slide))
    footer = () if entry.kind in nav.BARE else refs_in(_meta(spec).get("footer"))
    return [*own, *footer]


def shown_points(spec: Spec, entry: Planned, not_refound: frozenset[str]) -> tuple[str, ...]:
    """Every data point a planned slide shows, each once: _own_points, and those in the labels and bases of the notes
    they earn."""
    return follow_notes(spec, _own_points(spec, entry, not_refound), not_refound)


def _content(deck: Deck, spec: Spec, entry: Planned, page_no: int) -> tuple[Any, Ledger]:
    slide = entry.slide
    try:
        parts = _parts(slide)
    except BodyError as exc:
        raise BodyError("slide %s: %s" % (slide.get("id"), exc)) from None
    tracker = shown(_section_title(entry), spec.points) or None
    s, ledger = chrome.content_page(deck, spec, slide, tracker, page_no)
    ctx = RenderCtx(deck=deck, slide=s, spec=spec, slide_spec=slide, page_no=page_no)
    ghost = slide.get("status") == "ghost"
    for component, body, box in parts:
        draw = component.ghost if ghost else component.render
        try:
            ledger = ledger.merged(draw(ctx, body, box))
        except BodyError as exc:
            raise BodyError("slide %s: %s" % (slide.get("id"), exc)) from None
    return s, ledger


def _draw(deck: Deck, spec: Spec, entry: Planned, page_no: int, not_refound: frozenset[str], draft: bool) -> Ledger:
    """Draw one planned slide with its footnote line and tags; returns its ledger."""
    own = body = None
    if entry.kind == "cover":
        s, ledger = nav.cover(deck, spec)
    elif entry.kind == "exec_summary":
        s, ledger = nav.exec_summary(deck, spec, page_no, not_refound)
    elif entry.kind == "agenda":
        s, ledger = nav.agenda(deck, spec, page_no)
    elif entry.kind == "divider":
        s, ledger = nav.divider(deck, spec, entry.section, entry.number, page_no)
    elif entry.kind == "end":
        s, ledger = nav.end(deck, spec)
    else:
        s, ledger = _content(deck, spec, entry, page_no)
        own, body = entry.slide.get("footnotes"), entry.slide.get("body")
    shows = shown_points(spec, entry, not_refound)
    role = deck.theme.text_on(nav.BARE_FILL) if entry.kind in nav.BARE else chrome.FOOTNOTE_ROLE
    notes = chrome.notes_for(spec, own, _own_points(spec, entry, not_refound), not_refound)
    chrome.footnote_line(deck, s, notes, role)
    chrome.draw_tags(deck, s, chrome.tags_for(spec, shows, body, draft))
    return ledger


def _cache_failed(deck: Deck, exc: Exception) -> bool:
    """Whether exc says that a file in the deck's cache folder, or the folder itself, could not be written."""
    return isinstance(exc, OSError) and Path(str(exc.filename)).is_relative_to(deck.cache_dir)


def _guarded(deck: Deck, draft: bool, name: str, draw: Callable[[], Ledger]) -> Ledger:
    """Draw one slide. In a draft a slide that raises is drawn as a note saying why, on the slide it began or a new
    one. In a final compile a BodyError names its slide already, a cache that cannot be written is no slide's fault, and
    any other error is raised as a BodyError that names the slide."""
    before = deck.idx()
    try:
        return draw()
    except Exception as exc:  # noqa: BLE001 - the note on the slide, or the error raised here, reports it
        if not draft and (isinstance(exc, BodyError) or _cache_failed(deck, exc)):
            raise
        if not draft:
            raise BodyError("%s: %s: %s" % (name, type(exc).__name__, exc)) from exc
        s = deck.prs.slides[before] if deck.idx() > before else deck.new_slide()
        tb(deck, s, XL, BODY.y, CW, 1.0, FAILED_NOTE % (type(exc).__name__, plain(str(exc))), size=FAILED_PT,
           color="bad", check=False)
        chrome.draw_tags(deck, s, [chrome.DRAFT_TAG])
        return Ledger()


def _deck_text(spec: Spec, key: str, draft: bool) -> str:
    """A text of meta as a slide shows it. A draft goes without one that cannot be shown, such as one with a token of a
    point that has no value, as the check findings already say why."""
    try:
        return shown(_meta(spec).get(key), spec.points)
    except Exception:  # noqa: BLE001 - in a draft the cover's own note says why, and a final compile stops here
        if draft:
            return ""
        raise


def _describe_file(deck: Deck, title: str) -> None:
    """Give the file its properties: the deck's title, and neither the author nor the dates of the library's own
    template, which would name a stranger."""
    core = deck.prs.core_properties
    core.title = measure.run_text(title)[:CORE_TEXT_CHARS]
    core.author = core.last_modified_by = ""
    for date in core._element.xpath("dcterms:created | dcterms:modified"):
        core._element.remove(date)


def compile_deck(spec: Spec, theme: Theme, out: Path, cache_dir: Path, draft: bool,
                 not_refound: frozenset[str] = frozenset()) -> BuildResult:
    """Draw every planned slide and save the deck to out. not_refound names the points whose excerpt was not
    re-found, which grade C and earn the lower-confidence footnote."""
    report = Report()
    deck = Deck(theme, _deck_text(spec, "footer", draft), cache_dir, report)
    ledgers = tuple(_guarded(deck, draft, describe(spec, page_no),
                             partial(_draw, deck, spec, entry, page_no, frozenset(not_refound), draft))
                    for page_no, entry in enumerate(plan(spec), start=1))
    _describe_file(deck, _deck_text(spec, "title", draft))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    deck.prs.save(str(out))
    return BuildResult(pptx=out, ledgers=ledgers, report=report, draft=draft, not_refound=frozenset(not_refound))
