"""Case structure, register, research and presence rules. Stdlib only.

These are this skill's own rules. U-C1 to U-C4 check the case storyline's shape, U-R1 to U-R3 the risk register, U-W1
and U-L1 the sources, and U-Q1 and U-Q2 that the agent recorded its judged verdicts, each with a note, and its
checkpoint answers. U-C1 owns the question-to-section mapping, read from the question's section field and the
section's question field, and the slide count per section; B-04 owns the exec rows of sections. U-C2 owns the last
exec row's label, U-C4 the winner it names, there and in each options matrix. U-C1 runs in case mode only, as only a
case has discussion questions; U-C3 and U-C4 in case and strategy mode, U-C2 and U-R2 in every mode but quick, and the
others in every mode. U-Q1 and U-Q2 run only on a filled deck, by the one test U-P2 also uses, and the others also on
ghost slides.
"""
import unicodedata
from typing import Any, Iterator, Mapping

from ucd.checks.core import CheckContext, Finding, rule
from ucd.checks.judged import JUDGED_RULES, checkpoints_for
from ucd.checks.rules_storyline import ALL_MODES, STORY_MODES, component_bodies, filled_deck
from ucd.spec.load import Spec
from ucd.spec.urls import MAX_URL_LENGTH, PORTS, safe_url

CASE = ("case",)
CHOICE_MODES = ("case", "strategy", "deep")  # the modes whose deck may turn on a choice between options

# U-C1 to U-C4
SECTION_SLIDES = (2, 4)
BOTTOM_LINE = "Bottom line"
MIN_OPTIONS = 3
CASE_OPTIONS = "Add the options the case allows, at least %d, so the choice is a real one."
OPEN_OPTIONS = ("Add the options that are really open, at least %d, so the choice is a real one; to do nothing can be "
                "one of them.")

# U-R2 and U-R3: risk ratings, lowest first; a risk rated in NEEDS_LEVER before action needs a lever
RATINGS = ("Low", "Medium", "Medium-High", "High")
NEEDS_LEVER = ("Medium-High", "High")

# U-W1: the fields of meta that hold the owner's yes to a web source, the one for a case deck first
APPROVALS = ("outside_case_approvals", "research_approvals")


def _fail(rule_id: str, pointer: str, message: str, fix: str, slide: str | None = None) -> Finding:
    """A fail-level finding on the whole deck, or on the slide named."""
    return Finding(rule=rule_id, level="fail", slide=slide, pointer=pointer, message=message, fix=fix)


def _storyline(spec: Spec) -> Mapping:
    return spec.deck.get("storyline") or {}


def _register(spec: Spec, name: str) -> tuple:
    return (spec.deck.get("registers") or {}).get(name, ())


def _qa(spec: Spec, name: str) -> Mapping:
    return (spec.deck.get("qa") or {}).get(name) or {}


def _folded(text: str) -> str:
    """text in NFKC form and one case, with its runs of white space made single spaces, for a containment test, so a
    name written composed, decomposed or with a ligature still matches."""
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def _in_case_mode(spec: Spec) -> bool:
    return spec.deck["meta"]["mode"] in CASE


def _compared(spec: Spec) -> Iterator[tuple[int, Mapping, Mapping]]:
    """(slide index, slide, body) of each options matrix on a content slide."""
    for index, slide in enumerate(spec.slides):
        for body in component_bodies(slide.get("body")) if slide.get("role") == "content" else ():
            if body.get("kind") == "options_matrix":
                yield index, slide, body


def _choice(spec: Spec) -> str:
    """What makes the deck a choice between options, as a finding names it, or nothing: in a case deck its decision
    questions, in any other the options its register lists or a content slide compares."""
    if not _in_case_mode(spec):
        return "the choice" if _register(spec, "options") or any(_compared(spec)) else ""
    decisions = [q["id"] for q in _storyline(spec).get("questions", ()) if q.get("kind") == "decision"]
    return "decision question %s" % ", ".join(decisions) if decisions else ""


def _section_of(question: Mapping, sections: tuple) -> str | None:
    """The section a question maps to: the one its section field names, or else the first one whose question field
    names it; None when there is neither."""
    return question.get("section") or next(
        (section["id"] for section in sections if section.get("question") == question["id"]), None)


def _question_findings(questions: tuple, sections: tuple, mapped: Mapping) -> Iterator[Finding]:
    """A question with no section; one naming a section that does not exist; and one naming a section that no other
    question maps to but whose question field names another question. A shared section is reported on the
    section."""
    answers = {section["id"]: section.get("question") for section in sections}
    for k, question in enumerate(questions):
        section_id = mapped[question["id"]]
        other = answers.get(section_id)
        if section_id is None:
            yield _fail("U-C1", "/storyline/questions/%d" % k, "question %s has no section" % question["id"],
                        "Set the question's section to the id of the section that answers it.")
        elif section_id not in answers:
            yield _fail("U-C1", "/storyline/questions/%d/section" % k,
                        "question %s names section %r, which does not exist" % (question["id"], section_id),
                        "Point the question at an existing section id, or add the section.")
        elif other in mapped and other != question["id"] and list(mapped.values()).count(section_id) == 1:
            yield _fail("U-C1", "/storyline/questions/%d/section" % k,
                        "question %s names section %s, but that section answers question %s"
                        % (question["id"], section_id, other),
                        "Make the question's section and the section's question name each other.")


def _section_question(index: int, section: Mapping, mapped: Mapping, known: set) -> Iterator[Finding]:
    """A section's question field naming a question that does not exist, or, on a section no question maps to, a
    question that maps to another section."""
    question_id = section.get("question")
    if question_id is None:
        return
    if question_id not in mapped:
        yield _fail("U-C1", "/sections/%d/question" % index,
                    "section %s names question %r, which does not exist" % (section["id"], question_id),
                    "Point the section at an existing question id, or add the question.")
    elif section["id"] not in mapped.values() and mapped[question_id] in known:
        yield _fail("U-C1", "/sections/%d/question" % index,
                    "section %s names question %s, but that question maps to section %s and no question maps to %s"
                    % (section["id"], question_id, mapped[question_id], section["id"]),
                    "Make the question's section and the section's question name each other.")


def _section_findings(spec: Spec, sections: tuple, mapped: Mapping) -> Iterator[Finding]:
    """Per section: its question field, two or more questions mapping to it, and its count of content slides, ghost
    slides included and backup slides never, each reported once."""
    low, high = SECTION_SLIDES
    known = {section["id"] for section in sections}
    for index, section in enumerate(sections):
        yield from _section_question(index, section, mapped, known)
        sharing = [question_id for question_id, section_id in mapped.items() if section_id == section["id"]]
        if len(sharing) > 1:
            yield _fail("U-C1", "/sections/%d" % index,
                        "questions %s and %s share section %s; each question needs a section of its own"
                        % (", ".join(sharing[:-1]), sharing[-1], section["id"]),
                        "Give each question its own section, and set each section's question to the one it answers.")
        count = sum(1 for slide in spec.slides
                    if slide.get("role") == "content" and slide.get("section") == section["id"])
        if not low <= count <= high:
            yield _fail("U-C1", "/sections/%d" % index,
                        "section %s has %d content slide%s; it needs %d to %d"
                        % (section["id"], count, "" if count == 1 else "s", low, high),
                        "Add or move content slides so the section has %d to %d, or merge or split the section."
                        % (low, high))


@rule("U-C1", "fail", "case", CASE)
def questions_have_sections(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """Every question maps to a section of its own, and every section has 2 to 4 content slides, ghost slides
    included. A question maps to the section its section field names, or else to the one whose question field
    names it; the two fields must agree."""
    questions = _storyline(spec).get("questions", ())
    sections = spec.deck.get("sections", ())
    mapped = {question["id"]: _section_of(question, sections) for question in questions}
    yield from _question_findings(questions, sections, mapped)
    yield from _section_findings(spec, sections, mapped)


@rule("U-C2", "fail", "case", STORY_MODES)
def last_exec_row_is_bottom_line(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """The last exec row is labelled Bottom line."""
    rows = _storyline(spec).get("exec_rows", ())
    if not rows:
        yield _fail("U-C2", "/storyline/exec_rows",
                    "the executive summary has no rows; its last row must be labelled %r" % BOTTOM_LINE,
                    "Add a row per section, then a last row labelled %s that gives the answer." % BOTTOM_LINE)
    elif rows[-1]["label"].strip() != BOTTOM_LINE:
        yield _fail("U-C2", "/storyline/exec_rows/%d/label" % (len(rows) - 1),
                    "the last exec row is labelled %r; it must be labelled %r" % (rows[-1]["label"], BOTTOM_LINE),
                    "Label the last row %s, or add a last row with that label." % BOTTOM_LINE)


@rule("U-C3", "fail", "case", CHOICE_MODES)
def decision_has_options(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A choice has at least 3 options in registers.options: a case deck's when it has a decision question, a strategy
    deck's when it lists any or a content slide compares some."""
    choice = _choice(spec)
    options = _register(spec, "options")
    if choice and len(options) < MIN_OPTIONS:
        yield _fail("U-C3", "/registers/options",
                    "%s has %d options in registers.options; it needs at least %d"
                    % (choice, len(options), MIN_OPTIONS),
                    (CASE_OPTIONS if _in_case_mode(spec) else OPEN_OPTIONS) % MIN_OPTIONS)


@rule("U-C4", "fail", "case", CHOICE_MODES)
def bottom_line_names_the_winner(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """When the deck turns on a choice, exactly one option is the winner, the last exec row's text names it, in any
    case, and each options matrix that holds it on a content slide frames it. A matrix on a backup slide may look at
    another choice. U-C2 reports a missing last row."""
    choice = _choice(spec)
    if not choice:
        return
    winners = [option for option in _register(spec, "options") if option.get("winner") is True]
    if len(winners) != 1:
        yield _fail("U-C4", "/registers/options",
                    "%s has %d options marked winner; exactly one must be" % (choice, len(winners)),
                    "Set winner to true on the one option the deck recommends, and remove it from the others.")
        return
    rows = _storyline(spec).get("exec_rows", ())
    name = _folded(winners[0]["name"])
    if rows and (not name or name not in _folded(rows[-1]["text"])):
        yield _fail("U-C4", "/storyline/exec_rows/%d/text" % (len(rows) - 1),
                    "the last exec row does not name the winning option %r" % winners[0]["name"],
                    "Name the winning option in the last row, as the register writes it.")
    for index, slide, body in _compared(spec):
        if winners[0]["id"] in body["options"] and body["win"] != winners[0]["id"]:
            yield _fail("U-C4", "/slides/%d/body" % index,
                        "the options matrix frames %r as the preferred option, and the register's winner is %r"
                        % (body["win"], winners[0]["id"]),
                        "Set win to the winner's id and review the ratings and verdicts, or change the winner in "
                        "registers.options and the last exec row.", slide.get("id"))


@rule("U-R1", "fail", "register", ALL_MODES)
def lever_addresses_resolve(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """Every id in a lever's addresses, and in each of its items' addresses, is a defined risk."""
    risks = {risk["id"] for risk in _register(spec, "risks")}
    for i, lever in enumerate(_register(spec, "levers")):
        lists = [("/registers/levers/%d/addresses" % i, lever["addresses"])]
        lists += [("/registers/levers/%d/items/%d/addresses" % (i, j), item["addresses"])
                  for j, item in enumerate(lever["items"])]
        for base, ids in lists:
            for k, risk_id in enumerate(ids):
                if risk_id not in risks:
                    yield _fail("U-R1", "%s/%d" % (base, k),
                                "lever %s addresses %r, which is not a defined risk" % (lever["id"], risk_id),
                                "Use the id of a risk in registers.risks, or add the risk.")


def _addressed(levers: tuple) -> set:
    """The risk ids some lever, or some item of a lever, addresses."""
    found: set = set()
    for lever in levers:
        found.update(lever["addresses"])
        for item in lever["items"]:
            found.update(item["addresses"])
    return found


@rule("U-R2", "fail", "register", STORY_MODES)
def high_risks_have_levers(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """Every risk rated Medium-High or High before action (its inherent rating) has at least one lever. A quick deck may
    show its risks alone."""
    addressed = _addressed(_register(spec, "levers"))
    for i, risk in enumerate(_register(spec, "risks")):
        if risk["inherent"] in NEEDS_LEVER and risk["id"] not in addressed:
            yield _fail("U-R2", "/registers/risks/%d" % i,
                        "risk %s is rated %s but no lever addresses it" % (risk["id"], risk["inherent"]),
                        "Add a lever whose addresses, or an item's addresses, name %s." % risk["id"])


@rule("U-R3", "fail", "register", ALL_MODES)
def residual_rise_has_note(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A residual rating above the inherent one has a note saying why."""
    for i, risk in enumerate(_register(spec, "risks")):
        rises = RATINGS.index(risk["residual"]) > RATINGS.index(risk["inherent"])
        if rises and not risk.get("note", "").strip():
            yield _fail("U-R3", "/registers/risks/%d/residual" % i,
                        "risk %s is rated %s after action, above %s before, with no note"
                        % (risk["id"], risk["residual"], risk["inherent"]),
                        "Add a note that says why the risk rises, or correct the rating.")


@rule("U-W1", "fail", "research", ALL_MODES)
def web_sources_are_approved(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """A web source has an entry whose source_id names it in meta.outside_case_approvals, the field for a case deck, or
    in meta.research_approvals, the field for any other; either counts in every mode."""
    meta = spec.deck["meta"]
    approved = {entry["source_id"] for name in APPROVALS for entry in meta.get(name, ())}
    case = _in_case_mode(spec)
    field = APPROVALS[0] if case else APPROVALS[1]
    why = "a case deck uses the case only, unless" if case else "a page from the web counts only once"
    for i, source in enumerate(spec.sources.values()):
        if source["kind"] == "web" and source["id"] not in approved:
            yield _fail("U-W1", "/sources/%d" % i,
                        "web source %s has no entry in meta.%s; %s the owner approves %s"
                        % (source["id"], field, why, "an outside source" if case else "it"),
                        "Ask the owner. On a yes, add {\"source_id\": \"%s\"} to meta.%s; otherwise remove the source "
                        "and the data points that cite it." % (source["id"], field))


@rule("U-Q1", "fail", "presence", ALL_MODES)
def judged_verdicts_recorded(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """On a filled deck, qa.judged holds a verdict and a note that is not blank for every judged rule. One finding
    names every rule that lacks either."""
    if not filled_deck(spec):
        return
    judged = _qa(spec, "judged")
    lacking = (("verdict", [rule_id for rule_id in JUDGED_RULES if rule_id not in judged]),
               ("note", [rule_id for rule_id in JUDGED_RULES
                         if rule_id in judged and not judged[rule_id].get("note", "").strip()]))
    gaps = ["no %s for %s" % (what, ", ".join(rule_ids)) for what, rule_ids in lacking if rule_ids]
    if gaps:
        yield _fail("U-Q1", "/qa/judged", "the filled deck has " + "; ".join(gaps),
                    "Read the deck against each of these rules, then record pass, fail or n/a, with a note, in "
                    "qa.judged.")


def _settled(entry: Any) -> bool:
    """True when a checkpoint entry holds an answer or a default id that is not blank."""
    return isinstance(entry, Mapping) and any(entry.get(key, "").strip() for key in ("answer", "default_id"))


@rule("U-Q2", "fail", "presence", ALL_MODES)
def checkpoints_answered(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """On a filled deck, every checkpoint of its mode is answered, or defaulted with a default id."""
    if not filled_deck(spec):
        return
    checkpoints = _qa(spec, "checkpoints")
    for checkpoint in checkpoints_for(spec.deck["meta"]["mode"]):
        if not _settled(checkpoints.get(checkpoint)):
            yield _fail("U-Q2", "/qa/checkpoints/%s" % checkpoint,
                        "checkpoint %s has no answer and no default id" % checkpoint,
                        "Record the owner's answer to %s, or the id of the default taken, in qa.checkpoints."
                        % checkpoint)


@rule("U-L1", "fail", "research", ALL_MODES)
def source_urls_are_safe(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """Every source url passes safe_url, so the workbook can link it."""
    for i, source in enumerate(spec.sources.values()):
        if "url" in source and safe_url(source["url"]) is None:
            yield _fail("U-L1", "/sources/%d/url" % i,
                        "source %s has the url %r, which the skill will not print or link. A source url is an http "
                        "or https address of at most %d characters as Excel counts them (an emoji counts as two), "
                        "with a host of ASCII letters, digits, dots and hyphens (an international name in "
                        "punycode), no user name or password, a port from %d to %d after any colon that follows the "
                        "host, and no space, backslash, control character or lone surrogate"
                        % (source["id"], source["url"], MAX_URL_LENGTH, PORTS[0], PORTS[1]),
                        "Give the page's full address in that form, or remove the url.")
