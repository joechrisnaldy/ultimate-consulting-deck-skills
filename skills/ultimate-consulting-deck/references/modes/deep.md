# Deep mode

For a hard question that is still open: the material does not hold the answer, and nobody in the room is sure of it. You
agree the question, take it apart into claims that can be tested, test each one, and build the answer from what held. If
the answer is known and only needs proof, use strategy mode; it is shorter.

The order of work follows the seven steps of Conn and McLean, *Bulletproof Problem Solving*, as the skill hire-your-mck
applied them to decks. This is a first version. It has no maps, organization charts or tornado charts, and no script can
tell whether a verdict is right: that is your judgment, and the user's.

```
python -I <skill>/scripts/new_spec.py --mode deep --slug <slug> [--branches 3|4|5]
```

The scaffold has a section for the question, one per branch of the issue tree, one for the answer and one for what
happens next: 12 content slides with three branches, 16 with five.

## Four stops, three checkpoints

A wrong question or a wrong tree wastes everything after it, so the user sees both before you look for a single number.
Checkpoint 2 has two rounds here. Record the outcome of both in `cp2`.

| Stop | You show | Recorded in |
|---|---|---|
| The question | The question, who decides, how they will judge the answer, what is left out | `cp1` |
| The tree | The branches and claims, how each would be tested, what you cut and why | `cp2` |
| The storyline | The expected answer, the executive summary rows and every slide title | `cp2` |
| Delivery | Which claims held and which failed, the answer built on them, and the limits | `cp3` |

## 1. Agree the question

Write it as one sentence that the person who decides could answer: what is to be decided, by when, and what would count
as success. "Should we open a second site by 2028, and where?" is a question. "Site strategy" is a topic.

- Aim at the highest level the reader can decide on. A question set too low gets a correct answer to a small matter.
- Agree how exact the answer must be. If only a doubling would change the decision, a rough figure is enough.
- Write down what the deck leaves out. The user should be the one to move that line, not a reader at the end.

Offer two or three wordings that differ in scope, the best one first. `frame-problem` holds what was agreed.

## 2. Take it apart

The issue tree is `registers.branches`. A branch is something that must be true for the answer to hold, and its claims
are what would prove it:

```json
{"id": "demand", "claim": "Enough people nearby would use a second site", "leaves": [
  {"id": "demand-reach", "claim": "Most members of the first site live closer to the second",
   "test": "Map the members' postcodes against both sites"},
  {"id": "demand-new", "claim": "The area holds people no rival serves well",
   "test": "Count the rivals within a short drive and read their reviews"}]}
```

- **Claims, not labels.** Each is a sentence that could turn out false. "Demand" cannot fail; "enough people nearby
  would use it" can.
- **Three to five branches, two to four claims each.** Together the branches cover the question, and no two ask the same
  thing. If every branch held, would a doubtful reader agree? If not, one is missing.
- **Few and short enough for one slide.** The tree's slide holds 13 rows, and a branch you cut takes one too. The tree
  with verdicts has the narrower columns, so write for that one: keep claims, tests and findings to about 34 characters
  each. With up to six rows they may run to two lines, up to about 65 characters. Aim for 11 rows or fewer: with 12 or
  13 full ones, the slide reads as crowded.
- **One test settles one claim.** If you cannot name the comparison or the check, split the claim or drop it.
- **No typed numbers.** Claims, tests and findings are drawn on slides, so a figure in them is a `{token}`. If a claim
  needs one before the tree stop, put that figure in `data.json` now.

Draft two trees that cut the question in different ways, such as by customer and by cost, and recommend one. Give each
branch a section with the branch's id. If you change the id later, change it in four places: the branch, its section,
`section` on its slides, and its executive summary row. The `issue_tree` component draws the tree; `show` is `tests`
until the work is done.

## 3. Choose what to test

Ask of each branch: does the answer depend on it, and can the reader do anything about it? Where both answers are no,
cut it early and say why. Replace its `leaves` with `"cut": "The city sets the price"`, and remove its section, its
slides and its executive summary row. The tree keeps showing it in grey, so nobody asks why you forgot it. At least
three branches must be left: if you have only three, add the one that was missing before you cut.

Fill `frame-problem` and `frame-tree`, with `status` set to `filled`, and build the ghost deck. Every other slide stays
a ghost until the storyline is settled. That is the tree stop, the first round of checkpoint 2.

## 4. Plan the work and the deck

- For each claim, decide which exhibit would settle it and where its numbers would come from. The slide that will show
  it lists the claim in `tests`, and its title says what you expect to find.
- One slide per claim is the start. The claim that matters most may need two or three; a small one can share a slide
  with its neighbour, which then lists both.
- Start a branch that has three or more slides with one that says what its claims add up to. In a shorter branch that
  slide would only repeat the tree.
- Write the answer you expect today. It will be wrong in places, and that is its use: it shows which claims matter.

Then hold the second round of checkpoint 2, as `workflow.md` describes the storyline stop.

## 5. Test the claims

Test first the claim that could end the matter on its own. If it fails, half of the other work may be needless.

Look at the rough size of a number before you work it out in detail. Then fill the claim's slides, and give the claim a
`verdict` and a `finding` in the register. U-D2 asks for both once all its slides are filled, and refuses a verdict
before that. After each claim run `check.py <slug>` on the whole deck: with `--slide` it does not say that a verdict is
missing.

| Verdict | When |
|---|---|
| `holds` | The evidence shows it, and you looked for evidence against it |
| `partly` | True for a smaller group, a shorter time or a lower figure than claimed. The finding says which |
| `fails` | The evidence speaks against it. Missing evidence is not a failure |
| `open` | The evidence could not be had. The finding says what is missing and who has it |

Never settle a claim to make the tree look finished. An open one is listed for the user at checkpoint 3, and the
recommendation says what happens if it turns out false.

**When a claim fails,** stop and ask what it does to its branch and to the answer. If the branch falls with it, tell the
user before you fill another slide, and change the answer you expect and the titles that rest on it; do not go on
proving an answer that no longer stands. Do not cut the branch or reword the claim to fit what you found: `cut` is for
what was never tested. The failed claim stays in the tree. It is often what the reader most needs to know.

## 6. Build the answer from the verdicts

- Read every title against the verdict of the claims its slide tests. A title that still states a claim that failed is
  the commonest fault of a deep deck, and no script catches it. Rewrite it to what was found.
- The executive summary row of each branch says what its claims add up to, not that they were tested.
- Rewrite `storyline.answer` from the findings. If the summary still reads as it did at
  checkpoint 2, check that the work changed nothing, rather than assume it.
- `answer-tree` draws the same tree with `"show": "verdicts"`, and U-D2 asks for such a slide. `answer-recommendation`
  says what to do, and carries the strongest objection as `workflow.md` asks.
- If the answer is a choice among three or more options, put them in `registers.options` and compare them; the rules for
  a choice then apply. For a choice of two, such as hold or cut, leave that list empty: the claims compare them.

## 7. Tell it

Fill the last section with `risk_table` and `plan_grid`, or with what suits the case better, and go on with steps 8 to
10 of `workflow.md`. At checkpoint 3, say how many claims held, partly held, failed or stayed open, and what the
failed ones changed. Hold the answer against `frame-problem` once more: does it do what the reader said a good answer
does?

A deep deck is long. Work on one section at a time, and build after each.

## Sources and research

An open question nearly always needs facts from outside the user's files. The rules are those of strategy mode: ask
before you search or open a page, say on which sites and how many, and list each source the user agrees to in
`meta.research_approvals`. A file of the user's needs its `input_id` on the source, or none of its quotes is looked up.
The words of a claim may give away the user's plans, so search for the public fact behind it, never for the claim.
