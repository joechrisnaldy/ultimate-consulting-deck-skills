"""Build a deck spec into a .pptx: check it, compile it, and write the final file only when everything passed.

A spec that fails a check is built as <slug>.DRAFT.pptx with DRAFT: CHECK FAILED on every slide. A spec that passes
is compiled first into a staging folder beside the output, under the output's own name, where the post_build hooks
read it and write their files beside it: the source workbook <slug>-sources.xlsx, storyline.md and, for a case deck,
answers.md. A fit warning on a slide without allow_fit, an audit failure a hook reports, a slide the compiler cannot
draw or any other error but a failed write turns it into the draft instead; otherwise the deck and the hooks' files move
out of the staging folder, all of them or none, so the final file only ever takes its name once it has passed. A spec
on which only U-Q1 and U-Q2 fail, as its verdicts or checkpoint answers are not recorded yet, is staged and audited in
the same way but always ends as the draft, so what the audits find is known before anyone approves the deck. A draft
leaves the last final file in place, and a final file the last draft, which stderr then names. A run replaces only
files that builds of the same spec wrote: a file at one of its names that they did not write, or that was changed
since, as a deck edited in PowerPoint, is kept beside the new one as <name>.kept-1.<ext>, and stderr and the summary's
kept list name it. The output is --out, else $OUTPUT_DIR/<slug>.pptx, else ./<slug>.pptx, where slug is the stem
of --out or the spec folder's name. Caches go in <spec folder>/.ucd-cache/. A run never writes inside the skill folder,
so a spec or an output there is refused.

Findings and build warnings go to stderr; the last stdout line is a one-line JSON summary, on a final file with the
delivery summary's keys (ucd.emit.summary), and on a draft with audit_fails, audits and what the user must hear before
delivery (LIMITS there) only when the audits ran. Exit codes: 0 when the final file was written, 1 when only the draft
was, 2 for an unreadable spec, an unknown theme or bad input, 143 when a SIGTERM stopped the run."""
import argparse
import errno
import importlib
import json
import os
import shutil
import signal
import sys
import tempfile
import traceback
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import NoReturn

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

PACKAGES = ("pptx", "PIL", "lxml", "xlsxwriter")  # what the imports below need


def _summary(**fields: object) -> dict:
    base = {"ok": False, "draft": False, "pptx": None, "slides": 0, "fails": 0, "warns": 0, "fit_blocking": 0,
            "kept": [], "error": None}
    return dict(base, **fields)


def _require_packages() -> None:
    """End with the summary line and exit 2 when a package is missing, as when another Python runs the script."""
    for package in PACKAGES:
        try:
            importlib.import_module(package)
        except ImportError:
            message = "build.py: the package %s does not import; run check_env.py" % package
            print(message, file=sys.stderr)
            print(json.dumps(_summary(error=message)))
            sys.exit(2)


_require_packages()

from ucd.audit import highlight, ink, layout, links, palette  # noqa: E402
from ucd.checks.core import SCHEMA_RULE, CheckContext, CheckResult, Finding, run_checks  # noqa: E402
from ucd.checks.rules_numbers import not_refound  # noqa: E402
from ucd.compile.compiler import BuildResult, blocking_fits, compile_deck, describe, fit_fix  # noqa: E402
from ucd.components.base import BodyError  # noqa: E402
from ucd.draw.theme import Theme, ThemeError, load_theme  # noqa: E402
from ucd.emit.answers import answers_md  # noqa: E402
from ucd.emit.storyline import storyline_md  # noqa: E402
from ucd.emit.summary import ANSWERS_MD, LIMITS, STORYLINE_MD, summary  # noqa: E402
from ucd.extract.text import ExtractIndex  # noqa: E402
from ucd.places import exists, in_skill_folder, is_dir, kept_name, record_written  # noqa: E402
from ucd.spec.load import Spec, SpecError, load_spec  # noqa: E402
from ucd.workbook.xlsx import write_workbook  # noqa: E402

_PLAIN_DASHES = {0x2013: "-", 0x2014: "-"}
DESCRIPTION = "Check a deck spec and build it into a .pptx; a spec that does not pass is built as a DRAFT."
SUFFIX = ".pptx"
DRAFT_SUFFIX = ".DRAFT.pptx"
CACHE_DIR = ".ucd-cache"
DEFAULT_THEME = "jc"
STAGING = ".%s."  # the start of a staging folder's name, for the name of the file it stages
WORKBOOK_SUFFIX = "-sources.xlsx"
WAITING_RULES = frozenset({"U-Q1", "U-Q2"})  # they fail until the verdicts and the checkpoint answers are recorded

KEPT_LIST = "kept"  # the files a build did not replace, under the names it gave them, in the JSON summary
AUDIT_FAILS = "audit_fails"
AUDIT_LIST = "audits"  # the fail-level audit findings, one line each, in the JSON summary
# every finding by audit name, for the delivery summary; build.py takes it out before the summary line is written
AUDIT_FINDINGS = "_audit_findings"
AUDITS = (("ink", ink.audit), ("highlight", highlight.audit), ("layout", layout.audit), ("palette", palette.audit),
          ("links", links.audit))


def _audit_hook(result: BuildResult, spec: Spec) -> dict:
    """Run the audits on the compiled deck, print their findings, and report the fail-level ones, each dash a finding
    quotes from the deck written as a hyphen, as on stderr; every finding, by audit name, goes under AUDIT_FINDINGS
    for the delivery summary."""
    by_audit = {name: tuple(audit(result.pptx, spec, result)) for name, audit in AUDITS}
    found = tuple(finding for findings in by_audit.values() for finding in findings)
    _print_findings(found)
    fails = [f for f in found if f.level == "fail"]
    return {AUDIT_FAILS: len(fails),
            AUDIT_LIST: [("%s %s: %s" % (f.rule, f.slide or "-", f.message)).translate(_PLAIN_DASHES) for f in fails],
            AUDIT_FINDINGS: by_audit}


def _workbook_hook(result: BuildResult, spec: Spec) -> dict:
    """Write the source workbook, <slug>-sources.xlsx, beside the compiled deck; the points whose excerpt was not
    re-found grade C there as on the slides."""
    write_workbook(spec, result.pptx.with_name(result.pptx.stem + WORKBOOK_SUFFIX), result.not_refound)
    return {}


def _emit_hook(result: BuildResult, spec: Spec) -> dict:
    """Write storyline.md beside the compiled deck, and answers.md too for a case deck."""
    result.pptx.with_name(STORYLINE_MD).write_text(storyline_md(spec), encoding="utf-8")
    meta = spec.deck.get("meta")
    if isinstance(meta, Mapping) and meta.get("mode") == "case":
        result.pptx.with_name(ANSWERS_MD).write_text(answers_md(spec), encoding="utf-8")
    return {}


# post_build hooks, each (result, spec) -> dict merged into the JSON summary. They run on the compiled deck before it
# takes its final name: result.pptx is <slug>.pptx in a staging folder beside the output, and a file a hook writes
# beside it moves with the deck when the build passes, so a draft has no workbook, storyline or answers. The spec they
# read names the theme the deck was drawn with in meta.theme. The audit hook returns its count of fail-level findings
# under AUDIT_FAILS; any keeps the build a draft.
POST_BUILD_HOOKS: tuple[Callable[[BuildResult, Spec], dict], ...] = (_audit_hook, _workbook_hook, _emit_hook)


class _UsageError(Exception):
    """A command-line mistake argparse found, returned to main so it too ends with the JSON summary line."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="build.py", description=DESCRIPTION)
    parser.add_argument("spec", help="a spec folder, or a deck.json standing alone in its folder")
    parser.add_argument("--out", metavar="PATH", help="the .pptx to write; default $OUTPUT_DIR/<slug>.pptx, else "
                                                      "./<slug>.pptx, where slug is the spec folder's name")
    parser.add_argument("--theme", metavar="NAME", help="the theme to draw with; default meta.theme, else jc")
    return parser


def _err(message: str) -> None:
    print(message.translate(_PLAIN_DASHES), file=sys.stderr)


def _input_error(message: str) -> int:
    _err(message)
    print(json.dumps(_summary(error=message)))
    return 2


def post_build(result: BuildResult, spec: Spec) -> dict:
    """Run every post_build hook on a compiled deck that has not yet taken its final name, and merge what they
    return."""
    merged: dict = {}
    for hook in POST_BUILD_HOOKS:
        merged.update(hook(result, spec))
    return merged


def _out_path(args: argparse.Namespace, spec: Spec) -> Path:
    if args.out:
        return Path(args.out)
    name = spec.root.resolve().name + SUFFIX  # resolved, so a spec given as . or as deck.json keeps its folder's name
    output_dir = os.environ.get("OUTPUT_DIR")
    return Path(output_dir) / name if output_dir else Path.cwd() / name


def _theme_name(args: argparse.Namespace, spec: Spec) -> object:
    if args.theme is not None:
        return args.theme
    meta = spec.deck.get("meta")
    return meta.get("theme", DEFAULT_THEME) if isinstance(meta, Mapping) else DEFAULT_THEME


def _print_findings(findings: Iterable[Finding]) -> None:
    for f in findings:
        _err("%s %s %s %s: %s" % (f.level.upper(), f.rule, f.slide or "-", f.pointer or "/", f.message))
        _err("  fix: %s" % f.fix)


def _print_warnings(result: BuildResult, spec: Spec) -> None:
    blocking = set(blocking_fits(result, spec))
    for w in result.report.warnings:
        level = "FAIL" if w in blocking else "WARN"
        cut = ": cut about %d%%" % w.cut_pct if w.cut_pct is not None else ""
        _err("%s %s %s %s %s%s" % (level, w.kind.upper(), describe(spec, w.slide_no), w.label, w.text, cut))
        if w in blocking:
            _err("  fix: %s" % fit_fix(spec, w))


def _move_out(staging: Path, final: Path, cache: Path) -> list[Path]:
    """Move every file in staging into final's folder, the deck last, all of them or none, and return the files kept.
    A file an earlier build of the spec wrote waits in a folder inside staging, which the caller deletes, and so does
    one whose content was kept before; any other file is the user's and is kept under the name kept_name gives it. All
    go back when a later move fails. The error then names the file that is in the way, as the staging folder is gone by
    the time it is read."""
    names = sorted((path.name for path in staging.iterdir()), key=lambda name: name == final.name)
    record_written(cache, [staging / name for name in names])
    earlier = Path(tempfile.mkdtemp(dir=staging))
    target, aside, kept = final, {}, []
    try:
        for name in names:
            target = final.parent / name
            if is_dir(target):
                raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR))
            if os.path.lexists(target):
                place = kept_name(target, cache)
                kept += [place] if place else []
                aside[name] = place if place and not os.path.lexists(place) else earlier / name
                os.replace(target, aside[name])
            os.replace(staging / name, target)
    except BaseException as exc:
        _move_back(names, staging, aside, final.parent)
        if isinstance(exc, OSError):
            raise OSError(exc.errno, exc.strerror, str(target)) from exc
        raise
    return kept


def _move_back(names: list[str], staging: Path, aside: Mapping[str, Path], folder: Path) -> None:
    """Undo _move_out as far as it got: a file that has left staging is the new one, and aside says where the old one
    of the same name went."""
    for name in names:
        moved = not exists(staging / name)
        if name in aside and (moved or not os.path.lexists(folder / name)):
            os.replace(aside[name], folder / name)
        elif moved:
            (folder / name).unlink()


def _compile_to(final: Path, spec: Spec, theme: Theme, cache: Path, draft: bool, refound: frozenset[str],
                verdict: Callable[[BuildResult], tuple[bool, dict]]) -> tuple[BuildResult, bool, dict]:
    """Compile into a new staging folder beside final, under final's name, and ask verdict(result) whether it passes
    and what to add to the summary. When it passes, every file in the staging folder moves into final's folder, the
    deck last, the result names final, and what is added names the files that were kept. The staging folder never
    outlives the call."""
    final.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=STAGING % final.name, dir=final.parent))
    try:
        result = compile_deck(spec, theme, staging / final.name, cache, draft=draft, not_refound=refound)
        passed, extra = verdict(result)
        if passed:
            kept = _move_out(staging, final, cache)
            for place in kept:
                _err("build.py: the file that stood in the way was not written by a build of this spec, or was changed "
                     "since, so it was kept as %s" % place)
            result, extra = replace(result, pptx=final), {**extra, KEPT_LIST: [str(place) for place in kept]}
        return result, passed, extra
    finally:
        shutil.rmtree(staging)


def _drawn_with(spec: Spec, theme: Theme) -> Spec:
    """The spec as the post_build hooks read it: meta.theme names the theme the deck was drawn with, --theme too."""
    meta = spec.deck.get("meta")
    meta = meta if isinstance(meta, Mapping) else {}
    return replace(spec, deck={**spec.deck, "meta": {**meta, "theme": theme.name}})


def _final_verdict(result: BuildResult, spec: Spec, waiting: bool) -> tuple[bool, dict]:
    """Whether a compiled deck may take its final name, and its hooks' summary fields: a blocking fit warning keeps it
    a draft before any hook runs, and an audit failure a hook reports keeps it one after. A deck waiting for its
    verdicts or checkpoint answers stays a draft too, so of the hooks only the audits run on it."""
    if blocking_fits(result, spec):
        return False, {}
    if waiting:
        return False, _audit_hook(result, spec)
    extra = post_build(result, spec)
    return not extra.get(AUDIT_FAILS), extra


def _not_refound(spec: Spec, extracted: ExtractIndex | None, checks: CheckResult) -> frozenset[str]:
    """not_refound(spec, extracted), the points the compiler grades C. It reads the spec as the schema defines it, so
    when the schema rejected the spec and not_refound cannot read it, no point grades down and the draft is still
    written; on a spec the schema accepted, an error is a bug and propagates."""
    try:
        return not_refound(spec, extracted)
    except (AttributeError, LookupError, TypeError, ValueError):
        if any(f.rule == SCHEMA_RULE for f in checks.findings):
            return frozenset()
        raise


def _final_summary(result: BuildResult, spec: Spec, counts: dict, extra: dict) -> dict:
    """The last stdout line of a final build: the check counts, what the hooks returned, and the delivery summary of
    the deck under its final name, with the workbook the workbook hook wrote beside it."""
    hooked = {key: value for key, value in extra.items() if key != AUDIT_FINDINGS}
    workbook = result.pptx.with_name(result.pptx.stem + WORKBOOK_SUFFIX)
    line = _summary(ok=True, pptx=str(result.pptx), slides=len(result.ledgers), **counts)
    line.update(hooked)
    line.update(summary(result, spec, extra.get(AUDIT_FINDINGS, {}), workbook if workbook.is_file() else None))
    return line


def _say_ghosts(ghosts: list[str]) -> None:
    """A deck with a slide still at status ghost builds, as a storyline is read that way, but it is not finished."""
    if ghosts:
        _err("build.py: %s still a ghost: %s. The rules for a finished deck (U-P2, U-Q1 and U-Q2) did not run, so this "
             "deck is for reading the storyline, not for delivery"
             % ("1 slide is" if len(ghosts) == 1 else "%d slides are" % len(ghosts), ", ".join(ghosts)))


def _why_not(exc: Exception) -> str:
    """What stopped a final compile, for the summary's error; it goes to stderr too. A body whose parts do not agree is
    a BODY failure, for the spec to mend. Any other error is a BUILD failure, a fault in the skill, and its traceback
    comes first; the compiler raises one met while drawing a slide as a BodyError with that error as its cause."""
    body = isinstance(exc, BodyError) and exc.__cause__ is None
    if not body:
        traceback.print_exception(exc)
    error = str(exc) if isinstance(exc, BodyError) else "%s: %s" % (type(exc).__name__, exc)
    _err("FAIL %s %s" % ("BODY" if body else "BUILD", error))
    return error


def _build(spec: Spec, theme: Theme, final: Path, draft_path: Path) -> int:
    extracted = ExtractIndex.for_spec(spec)
    checks = run_checks(spec, CheckContext(extracted=extracted, only_slide=None))
    _print_findings(checks.findings)
    levels = [f.level for f in checks.findings]
    counts = {"fails": levels.count("fail"), "warns": levels.count("warn")}
    refound = _not_refound(spec, extracted, checks)
    cache = spec.root / CACHE_DIR
    error, extra = None, {}
    if {f.rule for f in checks.findings if f.level == "fail"} <= WAITING_RULES:
        try:
            result, passed, extra = _compile_to(final, spec, theme, cache, False, refound,
                                                lambda r: _final_verdict(r, _drawn_with(spec, theme), not checks.ok))
        except OSError:
            raise  # the output or the cache cannot be written, so a draft would fare no better
        except Exception as exc:  # noqa: BLE001 - whatever stops the final file, the draft is still written
            error, passed = _why_not(exc), False
        if passed:
            _print_warnings(result, spec)
            if os.path.lexists(draft_path):  # which raises nothing: the final deck is in place
                _err("build.py: %s is the draft of an earlier run, not this deck" % draft_path)
            line = _final_summary(result, spec, counts, extra)
            _say_ghosts(line["ghosts"])
            print(json.dumps(line))
            return 0
    result, _, drafted = _compile_to(draft_path, spec, theme, cache, True, refound, lambda r: (True, {}))
    _print_warnings(result, spec)
    audits = {key: extra[key] for key in (AUDIT_FAILS, AUDIT_LIST) if key in extra}
    if audits:
        told = summary(result, spec, extra.get(AUDIT_FINDINGS, {}), None)
        audits.update((key, told[key]) for key in LIMITS)
    print(json.dumps(_summary(draft=True, pptx=str(draft_path), slides=len(result.ledgers),
                              fit_blocking=len(blocking_fits(result, spec)), error=error, **counts, **audits,
                              **drafted)))
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        print(parser.format_usage(), end="", file=sys.stderr)
        return _input_error("build.py: %s" % exc)
    if args.out is not None and not args.out.endswith(SUFFIX):
        return _input_error("build.py: --out must name a %s file, got %r" % (SUFFIX, args.out))
    try:
        spec = load_spec(Path(args.spec))
    except (SpecError, OSError) as exc:
        return _input_error("build.py: cannot load the spec %s\n%s" % (args.spec, exc))
    try:
        theme = load_theme(_theme_name(args, spec))
    except ThemeError as exc:
        return _input_error("build.py: %s" % exc)
    if in_skill_folder(spec.root):
        return _input_error("build.py: %s is inside the skill folder, and a build writes its cache into the spec "
                            "folder; keep the spec outside the skill folder" % spec.root)
    final = _out_path(args, spec)
    if in_skill_folder(final.parent):
        return _input_error("build.py: %s is inside the skill folder; name another place with --out" % final)
    draft_path = final.with_name(final.name[:-len(SUFFIX)] + DRAFT_SUFFIX)
    try:
        return _build(spec, theme, final, draft_path)
    except OSError as exc:
        # a staging folder is gone by now; since Python 3.12 its path is absolute even when --out is not
        staged = os.path.abspath(final.parent / (STAGING % final.stem))
        hidden = not exc.filename or os.path.abspath(str(exc.filename)).startswith(staged)
        return _input_error("build.py: cannot write %s: %s" % (final if hidden else exc.filename, exc.strerror or exc))
    except Exception as exc:  # noqa: BLE001 - a bug: the traceback goes to stderr and the summary still ends stdout
        traceback.print_exc()
        print(json.dumps(_summary(error="build.py crashed: %s: %s" % (type(exc).__name__, exc))))
        return 1


def _stop(signum: int, frame: object) -> NoReturn:
    """End on SIGTERM, as from a tool's time limit, like any error: staging folder removed, summary line printed."""
    print(json.dumps(_summary(error="build.py was stopped before it finished")))
    sys.exit(128 + signum)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _stop)
    os.environ.pop("SOURCE_DATE_EPOCH", None)  # from 3.14 on zipfile dates files by it, and some values stop a save
    sys.exit(main())
