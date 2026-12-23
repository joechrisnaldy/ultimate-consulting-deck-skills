"""The check engine: a registry of rules, a schema pass that runs first, and one result per run."""
import re
import traceback
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from ucd.spec.load import Spec, read_document
from ucd.spec.validate import NO_FORM, SchemaError, assemble_schema, explain, load_fragments, validate

LEVELS = ("fail", "warn", "info")
SCHEMA_RULE = "SCHEMA"
CRASH_RULE = "RULE-CRASH"
SLIDE_POINTER = re.compile(r"^/slides/(\d+)(?:/|$)")
BODY_POINTER = re.compile(r"^/slides/\d+/body$")
MOST_DETAILS = 4  # how many of the parts that break a form one message names
# messages quote spec text, and the skill never writes an en or em dash, so both become a hyphen
_DASHES = {0x2013: "-", 0x2014: "-"}


@dataclass(frozen=True)
class Finding:
    """One problem: the rule that found it, its level, the slide id (None for the whole deck), the JSON pointer
    into the merged document, what is wrong and how to fix it."""
    rule: str
    level: str
    slide: str | None
    pointer: str
    message: str
    fix: str

    def __post_init__(self) -> None:
        if self.level not in LEVELS:
            raise ValueError("a finding's level must be one of %s, got %r" % (", ".join(LEVELS), self.level))


@dataclass(frozen=True)
class CheckContext:
    """extracted: an ExtractIndex of the inputs' text, or None. only_slide: report findings on this slide id only."""
    extracted: Any
    only_slide: str | None


@dataclass(frozen=True)
class RuleInfo:
    id: str
    level: str
    family: str
    modes: tuple[str, ...]
    fn: Callable[[Spec, CheckContext], Iterable[Finding]]


@dataclass(frozen=True)
class CheckResult:
    """rules_run counts the rules called, crashed ones included. rules_skipped counts the registered rules that
    were not called: those whose modes leave out the spec's mode, or every rule when the schema stops the run."""
    findings: tuple[Finding, ...]
    rules_run: int
    rules_skipped: int
    crashed: tuple[str, ...]

    @property
    def ok(self) -> bool:
        """True when no finding is fail-level; warn and info findings do not count."""
        return not any(f.level == "fail" for f in self.findings)


REGISTRY: dict[str, RuleInfo] = {}


def rule(id: str, level: str, family: str, modes: tuple[str, ...]) -> Callable:
    """Register fn(spec, ctx) -> Iterable[Finding] under id. An unknown level or a repeated id is an error, and
    modes given as a string, such as ("case") without its comma, is a TypeError."""
    if level not in LEVELS:
        raise ValueError("rule %s: level must be one of %s, got %r" % (id, ", ".join(LEVELS), level))
    if isinstance(modes, str):
        raise TypeError("rule %s: modes must be a tuple of mode names, such as (%r,), not a string" % (id, modes))

    def register(fn: Callable[[Spec, CheckContext], Iterable[Finding]]) -> Callable:
        if id in REGISTRY:
            raise ValueError("rule %s is registered twice" % id)
        REGISTRY[id] = RuleInfo(id=id, level=level, family=family, modes=tuple(modes), fn=fn)
        return fn

    return register


def _slide_at(spec: Spec, pointer: str) -> str | None:
    """The id of the slide a document pointer falls in, or None for a pointer outside the slides."""
    match = SLIDE_POINTER.match(pointer)
    if not match or int(match.group(1)) >= len(spec.slides):
        return None
    slide = spec.slides[int(match.group(1))]
    slide_id = slide.get("id") if isinstance(slide, Mapping) else None
    return slide_id if isinstance(slide_id, str) and slide_id else None


def _plain(finding: Any) -> Finding:
    """The finding with every en or em dash in its message and fix written as a hyphen. A rule that gives
    anything but a Finding is broken, so this raises for it."""
    if not isinstance(finding, Finding):
        raise TypeError("a rule must give Finding objects, and this one gave %s" % type(finding).__name__)
    return replace(finding, message=finding.message.translate(_DASHES), fix=finding.fix.translate(_DASHES))


def _in_detail(error: SchemaError, details: Iterable[SchemaError]) -> str:
    """The message of a schema error, with what is wrong inside a value that matches no form, each part by its pointer
    from there."""
    if error.message != NO_FORM:
        return error.message
    inside = [d for d in details if d.pointer == error.pointer or d.pointer.startswith(error.pointer + "/")]
    told = [": ".join(filter(None, (d.pointer[len(error.pointer):], d.message))) for d in inside[:MOST_DETAILS]]
    more = ["and %d more" % (len(inside) - MOST_DETAILS)] if len(inside) > MOST_DETAILS else []
    return ". ".join([error.message, "; ".join(told + more)]) if told else error.message


def _schema_findings(spec: Spec) -> tuple[Finding, ...]:
    document, schema = read_document(spec.root), assemble_schema(load_fragments())
    errors = validate(document, schema)
    details = explain(document, schema) if errors else []
    helps = " spec_help.py --kind <kind> prints a body kind's fields and an example, and --list the kinds."
    return tuple(Finding(rule=SCHEMA_RULE, level="fail", slide=_slide_at(spec, e.pointer), pointer=e.pointer,
                         message=_in_detail(e, details),
                         fix="Change the spec at %s so the schema accepts it.%s"
                             % (e.pointer or "the top level", helps if BODY_POINTER.match(e.pointer) else ""))
                 for e in errors)


def _crash(rule_id: str, exc: Exception) -> Finding:
    frames = traceback.extract_tb(exc.__traceback__)
    where = " at %s:%d" % (Path(frames[-1].filename).name, frames[-1].lineno) if frames else ""
    return _plain(Finding(rule=CRASH_RULE, level="fail", slide=None, pointer="",
                          message="rule %s raised %s%s: %s" % (rule_id, type(exc).__name__, where, exc),
                          fix="This is a fault in the check, not in the deck. Report the rule id and this message, "
                              "without attaching any case text."))


def _kept(finding: Finding, only_slide: str | None) -> bool:
    return only_slide is None or finding.slide == only_slide or finding.rule == CRASH_RULE


def run_checks(spec: Spec, ctx: CheckContext) -> CheckResult:
    """Validate the merged document first: schema errors become SCHEMA findings and stop the run. Then call each
    registered rule whose modes hold the spec's mode, in id order. A rule that raises adds one RULE-CRASH fail
    naming it, and the findings it yielded before raising are dropped; so does a rule that gives anything but a
    Finding. With ctx.only_slide set, rule findings on other slides or on the whole deck are dropped; SCHEMA and
    RULE-CRASH findings always stay. Every finding's message and fix has its en and em dashes written as hyphens."""
    schema = tuple(_plain(f) for f in _schema_findings(spec))
    if schema:
        return CheckResult(findings=schema, rules_run=0, rules_skipped=len(REGISTRY), crashed=())
    mode = spec.deck["meta"]["mode"]
    findings: list = []
    crashed: list = []
    called = [REGISTRY[rule_id] for rule_id in sorted(REGISTRY) if mode in REGISTRY[rule_id].modes]
    for info in called:
        try:
            found = [_plain(f) for f in info.fn(spec, ctx)]
        except Exception as exc:  # a broken rule must not hide the other rules' findings
            crashed.append(info.id)
            findings.append(_crash(info.id, exc))
            continue
        findings.extend(f for f in found if _kept(f, ctx.only_slide))
    return CheckResult(findings=tuple(findings), rules_run=len(called), rules_skipped=len(REGISTRY) - len(called),
                       crashed=tuple(crashed))
