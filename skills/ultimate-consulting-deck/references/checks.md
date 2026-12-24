# Checks

Three layers guard a deck. `check.py` reads the spec. `build.py` runs the same rules and then audits the file it drew.
You judge what no script can. A fail keeps the deck a draft; a warning does not, but read each one and decide.

The `BODY` check, which reports a slide whose body cannot be drawn, runs once no rule fails but U-Q1 and U-Q2. Until
then a slide that failed shows it only on the slide, with the words "This slide could not be drawn". The audits come
next, once every body draws and no text overruns without an accepted reason. The last line then has `audit_fails` and
`audits`, so a draft without them was not audited.

`FIT` is separate. `build.py` measures the text on every build, drafts included, and prints `FAIL FIT` for text that
needs more room than its box, or `WARN FIT` when the slide has `allow_fit`. `check.py` and `spec_edit.py` never measure
fit, apart from titles (U-T2, U-T3).

## Rules on the spec

Each finding comes with a pointer and a fix, so this table is for understanding a rule, not for looking up every
message. `check.py --list-rules` prints the ids and the modes. A rule that does not run in every mode starts with the
modes it runs in; "not quick" is every mode but quick.

| Rule | Level | What it asks for |
|---|---|---|
| A-01 | fail | Every `{token}` in a title names a data point |
| A-02 | fail | A filled slide has a `highlight` that its title or body shows; capitals do not matter |
| A-04 | warn | `count_word` equals the number of items in the body; for an issue tree, the number of branches kept, of claims, or, once it shows verdicts, of claims with one verdict |
| A-05 | warn | A title with two clauses sits on a layout with two parts |
| A-07 | fail | Every other reference resolves: data points, sources, inputs, tokens in the text and in a data point's `label`, `basis` and `assumptions`; a derived number lists its inputs in `derived_from`, unless it is an estimate resting on assumptions alone |
| A-09 | warn | With 8 or more titles, their sentence shapes vary |
| A-12 | warn | A slide shows enough text to stand alone (about 300 characters with a chart or table, 450 without) and at most 1,300 |
| B-04 | fail | not quick: each section has exactly one executive summary row |
| B-08 | fail | A `calc` gives its value within 1%, names only ids listed in `derived_from`, and is not built on itself; a number with a `calc` has a source of kind `derived`; an estimate has `calc`, `assumptions` and `basis`. Warnings: a worked-out number has no `calc`, a `calc` types a rate or adds two units, or the slide and the workbook would show different figures |
| D5 | fail | No quantity is typed by hand in prose, and no scale word follows a `{token}` that prints one |
| V-01 | fail | The value of a quoted number is in its excerpt, in the same scale; if the excerpt holds no figure, this is a warning. So is a figure the excerpt gives as a percentage and the point does not, a figure it gives as a negative when the point is labelled as a profit and is not one, and a value the slide would round because `decimals` is not set. A number read off a picture that its `locator` names needs no excerpt |
| V-02 | warn | The excerpt's currency and year match the data point's |
| U-T1 | fail | Titles have 8 to 20 words and no final period |
| U-T2 | fail | Titles fit two lines, and the last line has more than one word |
| U-T3 | fail | not quick: the executive summary title, prefix included, fits the same way |
| U-P1 | fail | No long dashes anywhere; use a comma, a colon, a semicolon or parentheses, and in an excerpt a plain hyphen |
| U-P2 | fail | No `[Insert` text is left once every slide is filled |
| U-P3 | fail | Every content slide has a source line |
| U-N1 | fail | A percentage outside -100 to 1000 carries the `large_percent` flag |
| U-N2 | warn | Each excerpt whose source has an `input_id`, a saved web page included, is found again in the extracted text; if not, the number drops to grade C. A `case` source with no `input_id` is one warning, and so is a `user_provided` one outside case mode |
| U-N3 | fail | At most two declared literals per slide, each with a reason, and every entry of `meta.names` is a name, not a quantity, or says why it is a name; no name of a section, option, risk or lever types a quantity |
| U-N4 | warn | A filled slide holds no placeholder; one that does is tagged "ILLUSTRATIVE: DATA NEEDED" |
| U-C1 | fail | case: each question has its own section, with 2 to 4 content slides |
| U-C2 | fail | not quick: the last executive summary row is labelled Bottom line |
| U-C3 | fail | case, strategy, deep: a choice has at least 3 options. A case deck has a choice when it has a decision question, any other when it lists any option or shows an `options_matrix` on a content slide |
| U-C4 | fail | case, strategy, deep: when there is a choice, exactly one option wins, and the Bottom line names it in the register's words; capitals do not matter. Each `options_matrix` that holds the winner on a content slide has it as `win` |
| U-R1 | fail | Levers address risks that exist |
| U-R2 | fail | not quick: every risk rated Medium-High or High before action has a lever |
| U-R3 | fail | A risk rated higher after action has a note saying why |
| U-S1 | fail | strategy: `storyline.type` is set, the deck has 3 to 7 sections with 1 to 5 content slides each, every content slide names one of those sections, and a `decision` deck lists options |
| U-S2 | fail | quick: the deck has 1 to 5 content slides, and no sections and no executive summary rows, which it would not draw |
| U-S3 | fail | restyle: `restyle` maps each slide of the old deck once, to slides of this deck or to none with a reason, and names the old deck's extracted text, which must hold its slides. A number in `dropped` is one the old slide shows, with a reason |
| U-S4 | fail | restyle: each number an old slide shows is on a slide it maps to, on the executive summary, or in `dropped`. An old slide is compared once all its new slides are filled. The number must be the one the slide prints, or within 1% of it; a chart's value may be rounded to the last place shown, by up to 10%. Scale, currency and percent must agree. A number shown with the other sign, and no word that says so, is a warning. `restyle.md` lists what the rule cannot see |
| U-D1 | fail | deep: the issue tree in `registers.branches` keeps 3 to 5 branches, each with 2 to 4 claims and a section of its own id that holds a content slide. A cut branch has its reason, no claims and no section. The tree has at most 13 rows, one for each claim and each cut branch. No claim or test is blank, and no two branches or claims share an id. Every content slide names a section of the deck |
| U-D2 | fail | Each id in a slide's `tests` is a claim of the branch whose section the slide is in; a backup slide may test any claim. Every claim is tested by a slide. Once all the slides that test it are filled, a claim has a verdict and a finding; before that, no verdict but `open`. A content slide shows the tree with its verdicts. No slide of another mode has `tests` or draws an `issue_tree` |
| U-I1 | fail | Each picture a slide shows is a PNG or JPEG file inside the spec folder |
| U-W1 | fail | Every web source has the user's recorded yes, in `meta.outside_case_approvals` in case mode and in `meta.research_approvals` in any other |
| U-L1 | fail | Source links are plain http or https addresses |
| U-Q1 | fail | A filled deck has a verdict, with a note, for every judged rule |
| U-Q2 | fail | A filled deck has its checkpoints recorded: cp1 and cp3 in quick mode, all three in any other |

`SCHEMA` means the JSON itself is wrong, such as a missing field or one that does not exist. Fix that first, since it
often causes the rest. `RULE-CRASH` means a rule broke down; report it to the user.

## Audits on the drawn file

| Audit | Level | What it catches |
|---|---|---|
| N-01 | fail | A numeral on a slide that is not a data point, a label, part of a name or a declared literal. A literal that its slide declares but does not show is a warning |
| H-01 | fail | More highlight on a slide than its components may use |
| L-FIT | fail | Text taller than its box, or text running into other text. It does not read text inside charts: the build measures the value labels of column and waterfall charts, so look at every other chart label, and at lines that cross labels, in the page pictures. |
| L-OFF | fail | A shape that runs off the slide |
| L-LOW | fail | Content that reaches down into the footnote and source area |
| L-HALF | warn | A slide or panel that is mostly empty |
| C-01, C-02 | fail | A colour outside the theme; text that is hard to read on its fill |
| K-01 | fail | A link into the reader's own machine or network, or one that runs a script |

## Judged rules

Judge these after the visual pass, with the pages or the spec in front of you. Try to find the slide that breaks each
rule; do not look for reasons to pass it. A fail means fix and judge again, not record and move on.

| Rule | Put this to the deck |
|---|---|
| B-01 | Cover the body. Does each title alone give the slide's conclusion, with nothing important left only in the body? |
| B-02 | Does each slide read from top to bottom and left to right, and does every panel or column open with its own point? |
| B-03 | Does everything on a slide serve one topic, so that no part would sit better elsewhere? |
| B-07 | Take the numbers out of the title. Does it still say what they mean for the decision? |
| B-11 | Read any one bullet alone. Is it clear who or what it is about, what is measured, and against what? |
| G-01 | Do the titles in order tell the story without a jump? |
| G-02 | Take each claim in the title, one at a time, and name the cell, bar or line on the slide that shows it. Then remove what proves nothing. Across the deck, do any two statements disagree, above all on a date, a delay, a sum or a condition? |
| G-03 | Within a list or a set of sections, do no two items overlap, and is nothing important missing? What is the strongest objection someone in the case would raise, and which slide answers it? Does the answer compare with the option the objection defends, if it defends one? In a restyle, judge only the objections that the old deck answers |
| G-04 | Does the deck go from summary, to titles, to proof, so a reader can stop at any depth with the right answer? Does the executive summary give every condition that would change the choice, as the verdict slide does? |
| G-05 | Does each chart carry one message, and does the chart type suit that message? |
| TITLES-ONLY | Read only the titles in order, on the pages or in `slides/`. Would a newcomer know the answer and why? |
| V-02-JUDGED | For each number, does the text describe the same group, period and basis (such as nominal or real) as the excerpt, and does the slide keep each condition the source puts on it? If a basis such as undiscounted applies, every slide that shows such a figure must say so. Then take each number with a `calc`: apart from the one thing it compares, such as the year in a growth rate, do all its inputs cover the same months, the same group and the same basis, such as bundles in or out? If not, search the sources you hold for an input that matches. If there is none, work the result out both ways and show the range on every slide that uses it. |

Record each one in `qa.judged` in `deck.json`:

```json
"judged": {
  "B-01": {"verdict": "pass",
           "note": "Closest: page 10 (s2-facts); its title gives a 'good reason to decide', not only the deadlines"},
  "G-05": {"verdict": "n/a", "note": "The deck has no charts"}
}
```

`verdict` is `pass`, `fail` or `n/a`, and each needs a note. The script sees only that both exist, not that they are
right, so an honest `fail` is worth more than a quick `pass`. In the note, name the slide that came closest to breaking
the rule and say why it holds: give the page number and quote the words on the page that prove it. For V-02-JUDGED,
list every page that shows the figure, the executive summary included. A note that repeats the rule says nothing. The
build's last line lists any verdict left at `fail` in `judged_fails`; name each in the delivery note.
