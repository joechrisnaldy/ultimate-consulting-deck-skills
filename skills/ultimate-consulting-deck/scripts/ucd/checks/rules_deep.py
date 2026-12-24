"""The rules of deep mode: the issue tree and the slides that test it. Stdlib only.

registers.branches is the issue tree: what must be true, each branch taken apart into claims, its leaves, that a slide
can test, or cut with a reason. U-D1 checks the shape of the tree, and U-D2 that slides test its claims and that a
tested claim has a verdict. No script can tell whether a verdict is right.
"""
from collections import Counter
from collections.abc import Iterator, Mapping

from ucd.checks.core import CheckContext, Finding, rule
from ucd.checks.rules_storyline import ALL_MODES
from ucd.spec.load import Spec
from ucd.spec.registers import VERDICTS, branch_is_cut, verdict_of

KEPT_BRANCHES = (3, 5)
LEAVES = (2, 4)  # the claims of one branch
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


def _branch_findings(pointer: str, branch: Mapping, sections: set) -> Iterator[Finding]:
    name, count, (fewest, most) = branch["id"], len(_leaves(branch)), LEAVES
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


@rule("U-D1", "fail", "mode", ("deep",))
def issue_tree_is_whole(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """The issue tree keeps 3 to 5 branches, each with 2 to 4 claims and a section of its own id; a cut branch has a
    reason, no claims and no section; and no two branches or claims share an id."""
    branches = _branches(spec)
    kept, (fewest, most) = sum(not branch_is_cut(branch) for branch in branches), KEPT_BRANCHES
    if not fewest <= kept <= most:
        yield _fail("U-D1", BRANCHES, "the issue tree keeps %d branches; a deep deck has %d to %d"
                    % (kept, fewest, most), "Merge branches that ask the same thing, or cut the ones that would not "
                    "change the answer and say why.")
    sections = {section["id"] for section in spec.deck.get("sections") or ()}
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
                     "Set its verdict to %s; open is for a claim whose evidence could not be had." % ", ".join(VERDICTS))
    if not leaf.get("finding", "").strip():
        return _fail("U-D2", pointer, "claim %s has a verdict and no finding" % name,
                     "Write in finding what the test showed, or what evidence is missing, in a few words.")
    return None


@rule("U-D2", "fail", "mode", ALL_MODES)
def each_claim_is_tested(spec: Spec, ctx: CheckContext) -> Iterator[Finding]:
    """In a deep deck, each id in a slide's tests is a claim of the branch whose section the slide is in, a backup slide
    aside; at least one slide tests each claim; and once all its slides are filled a claim has a verdict and a finding,
    and before that no verdict but open. No slide of another mode has tests."""
    if spec.deck["meta"]["mode"] != "deep":
        for k, slide in enumerate(spec.slides):
            if "tests" in slide:
                yield _fail("U-D2", "/slides/%d/tests" % k, "slide %s has tests, which only a deep deck uses"
                            % slide["id"], "Remove tests, or set meta.mode to deep.", slide["id"])
        return
    leaves = list(_kept_leaves(spec))
    yield from _test_findings(spec, {leaf["id"]: branch for _, branch, leaf in leaves})
    for pointer, _, leaf in leaves:
        found = _verdict_finding(pointer, leaf, [s for s in spec.slides if leaf["id"] in (s.get("tests") or ())])
        if found is not None:
            yield found
