"""The rules of deep mode: the issue tree and the slides that test it. Stdlib only.

registers.branches is the issue tree: what must be true, each branch taken apart into claims, its leaves, that a slide
can test, or cut with a reason. U-D1 checks the shape of the tree and that each branch has its slides, and U-D2 that
slides test its claims, that a tested claim has a verdict and that the deck shows it. No script can tell whether a
verdict is right.
"""
from collections import Counter
from collections.abc import Iterator, Mapping

from ucd.checks.core import CheckContext, Finding, rule
from ucd.checks.rules_modes import homeless_slides
from ucd.checks.rules_storyline import ALL_MODES, component_bodies
from ucd.spec.load import Spec
from ucd.spec.registers import VERDICTS, branch_is_cut, verdict_of

KEPT_BRANCHES = (3, 5)
LEAVES = (2, 4)  # the claims of one branch
TREE_ROWS = 13  # one line each, the most a slide holds; components/issue_tree.py draws a claim or a cut branch in a row
BRANCHES = "/registers/branches"


def _fail(rule_id: str, pointer: str, message: str, fix: str, slide: str | None = None) -> Finding:
    return Finding(rule=rule_id, level="fail", slide=slide, pointer=pointer, message=message, fix=fix)


def _branches(spec: Spec) -> tuple[Mapping, ...]:
    return tuple((spec.deck.get("registers") or {}).get("branches") or ())


def _leaves(branch: Mapping) -> tuple[Mapping, ...]:
    return tuple(branch.get("leaves") or ())


def _kept_leaves(spec: Spec) -> Iterator[tuple[str, str, Mapping]]:
    """(pointer, branch id, leaf) of each claim of a branch that was not cut."""
    for k, branch in enumerate(_branches(spec)):
        for n, leaf in enumerate(_leaves(branch)) if not branch_is_cut(branch) else ():
            yield "%s/%d/leaves/%d" % (BRANCHES, k, n), branch["id"], leaf


def _trees(slide: Mapping) -> list[Mapping]:
    """The issue trees among the bodies of a slide."""
    return [body for body in component_bodies(slide.get("body")) if body.get("kind") == "issue_tree"]


def _blank_findings(pointer: str, branch: Mapping) -> Iterator[Finding]:
    """A branch or claim whose words are blank: the tree would draw an empty box, or a verdict beside nothing."""
    entries = [(pointer, "branch", branch, ("claim",))]
    entries += [("%s/leaves/%d" % (pointer, n), "claim", leaf, ("claim", "test"))
                for n, leaf in enumerate(_leaves(branch))]
    for where, what, entry, fields in entries:
        for field in fields:
            if not entry[field].strip():
                yield _fail("U-D1", "%s/%s" % (where, field), "%s %s has no %s" % (what, entry["id"], field),
                            "Say what must be true." if field == "claim" else "Say how the claim will be tested.")


def _branch_findings(pointer: str, branch: Mapping, sections: Mapping[str, int]) -> Iterator[Finding]:
    """What is wrong with one branch, given the count of content slides in each section."""
    name, count, (fewest, most) = branch["id"], len(_leaves(branch)), LEAVES
    yield from _blank_findings(pointer, branch)
    if branch_is_cut(branch):
        if not branch["cut"].strip():
            yield _fail("U-D1", pointer + "/cut", "branch %s is cut with no reason" % name,
                        "Say why the branch is not worth testing, or give it claims to test.")
        if count or name in sections:
            yield _fail("U-D1", pointer, "branch %s is cut, but it still has %s" % (
                name, "claims" if count else "a section"), "Remove what is left of the branch, or remove its cut.")
        return
    if not fewest <= count <= most:
        yield _fail("U-D1", pointer, "branch %s has %d claims; it needs %d to %d" % (name, count, fewest, most),
                    "Take the branch apart into claims that prove it together, or cut it and say why.")
    if name not in sections:
        yield _fail("U-D1", pointer, "branch %s has no section" % name,
                    "Add a section with the id %s, or cut the branch and say why." % name)
    elif not sections[name]:
        yield _fail("U-D1", pointer, "section %s has no content slide" % name,
                    "Add a slide that tests a claim of the branch to the section, or move one out of the backup; or "
                    "cut the branch and say why.")


def _size_findings(branches: tuple[Mapping, ...]) -> Iterator[Finding]:
    """A tree of too few or too many branches, or of more rows than its slide holds."""
    kept, (fewest, most) = sum(not branch_is_cut(branch) for branch in branches), KEPT_BRANCHES
    if not fewest <= kept <= most:
        yield _fail("U-D1", BRANCHES, "the issue tree keeps %d branches; a deep deck has %d to %d"
                    % (kept, fewest, most),
                    "Add the branch that is missing, or split one that asks two things." if kept < fewest else
                    "Merge branches that ask the same thing, or cut the ones that would not change the answer and say "
                    "why.")
    rows = sum(1 if branch_is_cut(branch) else len(_leaves(branch)) for branch in branches)
    if rows > TREE_ROWS:
        yield _fail("U-D1", BRANCHES, "the issue tree has %d rows; its slide holds %d" % (rows, TREE_ROWS),
                    "Each claim takes a row, and so does a branch that was cut. Merge claims, or drop those that would "
                    "not change the answer.")


@rule("U-D1", "fail", "mode", ("deep",))
def issue_tree_is_whole(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """The issue tree keeps 3 to 5 branches, each with 2 to 4 claims and a section of its own id that holds a content
    slide; a cut branch has a reason, no claims and no section; the tree has at most 13 rows; no claim or test is blank;
    no two branches or claims share an id; and every content slide names a section of the deck."""
    branches = _branches(spec)
    yield from _size_findings(branches)
    used = Counter(slide.get("section") for slide in spec.slides if slide.get("role") != "backup")
    sections = {section["id"]: used[section["id"]] for section in spec.deck.get("sections") or ()}
    yield from homeless_slides("U-D1", spec, set(sections))
    for k, branch in enumerate(branches):
        yield from _branch_findings("%s/%d" % (BRANCHES, k), branch, sections)
    ids = Counter(entry["id"] for branch in branches for entry in (branch, *_leaves(branch)))
    for name in sorted(name for name, count in ids.items() if count > 1):
        yield _fail("U-D1", BRANCHES, "%d branches or claims have the id %s" % (ids[name], name),
                    "Give each branch and each claim an id of its own.")


def _test_findings(spec: Spec, homes: Mapping[str, str]) -> Iterator[Finding]:
    """A slide that tests a claim the tree does not hold, or one of a branch whose section it is not in."""
    for k, slide in enumerate(spec.slides):
        for n, name in enumerate(slide.get("tests") or ()):
            pointer = "/slides/%d/tests/%d" % (k, n)
            if name not in homes:
                yield _fail("U-D2", pointer, "slide %s tests %r, which is no claim of a branch that was kept"
                            % (slide["id"], name), "Use the id of a claim in registers.branches.", slide["id"])
            elif slide.get("role") != "backup" and slide.get("section") != homes[name]:
                yield _fail("U-D2", pointer, "slide %s tests %s, a claim of branch %s, from another section"
                            % (slide["id"], name, homes[name]),
                            "Move the slide to section %s, or test the claim there." % homes[name], slide["id"])


def _verdict_finding(pointer: str, leaf: Mapping, slides: list) -> Finding | None:
    """What is wrong with the verdict on a claim, given the slides that test it."""
    name, given = leaf["id"], verdict_of(leaf) != "open"
    if not slides:
        return _fail("U-D2", pointer, "no slide tests claim %s" % name,
                     "Add %s to the tests of the slide that proves or refutes it, or drop the claim." % name)
    waiting = [slide["id"] for slide in slides if slide.get("status") != "filled"]
    if waiting and given:
        return _fail("U-D2", pointer + "/verdict", "claim %s has a verdict, but slide %s is still open"
                     % (name, waiting[0]), "Leave the verdict open until every slide that tests the claim is filled.")
    if waiting:
        return None
    if "verdict" not in leaf:
        return _fail("U-D2", pointer, "every slide that tests claim %s is filled, but it has no verdict" % name,
                     "Set its verdict to %s; open is for a claim whose evidence could not be had."
                     % ", ".join(VERDICTS))
    if not leaf.get("finding", "").strip():
        return _fail("U-D2", pointer, "claim %s has a verdict and no finding" % name,
                     "Write in finding what the test showed, or what evidence is missing, in a few words.")
    return None


def _deep_only(spec: Spec) -> Iterator[Finding]:
    """What a slide of another mode takes from deep mode, where no rule would check it."""
    for k, slide in enumerate(spec.slides):
        if "tests" in slide:
            yield _fail("U-D2", "/slides/%d/tests" % k, "slide %s has tests, which only a deep deck uses" % slide["id"],
                        "Remove tests, or set meta.mode to deep.", slide["id"])
        if _trees(slide):
            yield _fail("U-D2", "/slides/%d/body" % k, "slide %s draws an issue tree, which only a deep deck uses"
                        % slide["id"], "Use another component, or set meta.mode to deep.", slide["id"])


@rule("U-D2", "fail", "mode", ALL_MODES)
def each_claim_is_tested(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """In a deep deck, each id in a slide's tests is a claim of the branch whose section the slide is in, a backup slide
    aside; at least one slide tests each claim; once all its slides are filled a claim has a verdict and a finding, and
    before that no verdict but open; and a content slide shows the tree with its verdicts. No slide of another mode has
    tests or draws an issue tree."""
    if spec.deck["meta"]["mode"] != "deep":
        yield from _deep_only(spec)
        return
    if not any(tree.get("show") == "verdicts" for slide in spec.slides if slide.get("role") != "backup"
               for tree in _trees(slide)):
        yield _fail("U-D2", "/slides", "no content slide shows the verdicts",
                    "Give the section of the answer a slide whose body is an issue_tree with show set to verdicts, so "
                    "that the reader sees which claims failed.")
    leaves = list(_kept_leaves(spec))
    yield from _test_findings(spec, {leaf["id"]: branch for _, branch, leaf in leaves})
    for pointer, _, leaf in leaves:
        found = _verdict_finding(pointer, leaf, [s for s in spec.slides if leaf["id"] in (s.get("tests") or ())])
        if found is not None:
            yield found
