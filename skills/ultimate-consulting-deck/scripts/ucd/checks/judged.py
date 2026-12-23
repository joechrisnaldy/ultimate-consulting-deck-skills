"""The judged rules and the checkpoints the agent records in qa. Stdlib only, and it imports nothing.

A judged rule is one a script cannot decide; the agent reads the deck and records a verdict, with a note, under its
id in qa.judged. V-02-JUDGED is the judged half of V-02: each figure's population and its nominal or real basis match
what its excerpt describes. A checkpoint is a question the agent puts to the owner; qa.checkpoints records the
answer, or the id of the default taken. A quick deck has no storyline to agree, so it has no checkpoint 2. U-Q1 and
U-Q2 check both on a filled deck.
"""

JUDGED_RULES: tuple[str, ...] = ("B-01", "B-02", "B-03", "B-07", "B-11", "G-01", "G-02", "G-03", "G-04", "G-05",
                                 "TITLES-ONLY", "V-02-JUDGED")
CHECKPOINTS = ("cp1", "cp2", "cp3")
QUICK_CHECKPOINTS = ("cp1", "cp3")


def checkpoints_for(mode: str) -> tuple[str, ...]:
    """The checkpoints a deck of that mode must have answered or defaulted."""
    return QUICK_CHECKPOINTS if mode == "quick" else CHECKPOINTS
