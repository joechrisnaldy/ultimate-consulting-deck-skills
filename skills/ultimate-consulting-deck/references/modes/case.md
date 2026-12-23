# Case mode

For a business case that comes with discussion questions. The deck gives one clear answer to each question, proves it
from the case, and ends in a recommendation the audience could act on. Plan the length from the table in `defaults.md`.

## The shape of the deck

| Part | What it holds | Where it comes from |
|---|---|---|
| Cover | Title and a short kicker such as "Group case discussion" | `meta.title`, `meta.kicker` |
| Executive summary | The answer as the title, one row per question, and a Bottom line row | `storyline.answer`, `storyline.exec_rows` |
| Agenda | One line per section | `sections` |
| One chapter per question | A divider with the question on it, then 2 to 4 slides | `sections`, `slides/` |
| End slide | A mirror of the cover | `meta` |
| Backup, if needed | Detail that would slow the story down | `slides/` with `role` `backup` |

Only the chapter slides and the backup are yours to draw. Team names, a date and a photo are not supported in this
version; if the user wants them, they can add them to the cover in PowerPoint afterwards.

Each question gets a chapter of its own. A question with two parts, such as "what should they do, and what are the
risks?", works better as two questions, one of kind `decision` and one of kind `risk`. Keep the case's wording in
`text`, and tell the user at checkpoint 2 that you split it.

## Every chapter: facts, analysis, verdict

1. **Facts.** What the case says that bears on this question. Choose the few facts that decide it; do not retell the
   case.
2. **Analysis.** What those facts add up to: a comparison, a calculation, a trend. This is where the team's own work
   shows.
3. **Implications**, when the chapter has four slides: what the analysis means for the choice.
4. **Verdict.** The answer to the question, as a sentence in the title, with the reason beside it.

The verdict and that section's executive summary row say the same thing in the same terms. `answers.md` takes its answer
from the row, so write the row as a full answer with the number behind it.

## Decision questions

Set `kind` to `decision` and fill `registers.options` with at least three options the company really has. "Do nothing"
counts when the case makes it possible. Mark one `winner`.

| Slide | Component | What makes it work |
|---|---|---|
| What changed | `what_changed` | Two to five rows on why the question is on the table now: before, after and the cause. The case must support both the before and the after; a fact that has always held is not a change, so put it on another slide |
| The options compared | `options_matrix` | Criteria the decision maker cares about, a few words of evidence in each cell, the winner outlined |
| Does the money work? | `stat_rows`, `waterfall` or `column_bar` | A check of the price or the value with a few large figures and the calculation in a footnote. Show borrowed money as debt: how much must be paid back, when interest starts, and what the loan may be spent on. If the case does not say, write that on the slide |
| Verdict | `icon_rows`, or the `split_band` layout with a `band` at the foot | The choice, the two or three reasons, and what would change our mind: each event, what the company would do instead, and the last date it could still switch |

Score the losing options fairly: within one row, judge every option on the same measure, the same period and the same
assumption about demand, and where a cell cannot, say in the cell what differs. If you test the result, for example with
a discount rate, run the test on every option the deck compares, and on each version of one, such as with and without a
subsidy. If the winner is Good on every line, the criteria were chosen to fit the answer, and someone in the room will
say so. Name the winner in the Bottom line row in the register's own words; capitals may change to suit the sentence,
unless the name holds a number.

## Risk questions

Set `kind` to `risk` and write the two registers once. The slides draw their rows from them, so the numbers of the risks
match across the chapter.

| Slide | Component | What makes it work |
|---|---|---|
| The risks before action | `risk_table` | Four to six risks, each with a number chip, a rating pill and the evidence in the case |
| What we do about them | `mitigation_levers` | Two to four levers; each measure carries the chips of the risks it addresses |
| What is left | `residual_table` | Further actions and the rating after action, honest about what stays high. An action that only finds something out, such as asking or testing, lowers a rating only if the company can still act on a bad answer; the note then says what it would do |
| How the picture moves | `risk_shift`, optional | Shown when the change is the point |
| The plan | `plan_grid`, optional | Phases, tracks and milestones, with an owner or a date where the case allows |

The two risk tables hold eight risks at most. Past that, merge or drop risks, or accept the overrun with `allow_fit`.

The three tables are this chapter's facts, analysis and verdict. A chapter holds 2 to 4 content slides, so there is room
for one of the last two; put the other in the backup.

Rate from the case, not from general knowledge. If the case gives no evidence for a risk, say that in `evidence`; do not
invent some. A risk rated Medium-High or High before action needs a lever. A lever that addresses no listed risk is
decoration, so cut it. A lever must also be open to the company: if the case says the other party has refused, it is not
a lever. A Medium or Low risk may stand without one; say so rather than invent one. Give each action the same timing on
every slide.

## Analysis questions

Leave `kind` at `analysis`. The chapter needs one exhibit that does the work, usually a `column_bar`, `slope`,
`waterfall` or `table`, and a verdict that says what the number means for the company.

## The executive summary

- The slide's title is "Executive summary: " and then `storyline.answer`, all within two lines.
- One row per section, in deck order. The label is one or two words, such as "Choice" or "Risks". The text is the
  answer to that question, up to two lines, with its number. The title already names the choice, so the Choice row
  names the option and then adds the reason, not the title's words again.
- The last row is labelled `Bottom line` and gives the recommendation as an instruction: what to do, by when, and every
  condition that would change the choice, the same ones as on the verdict slide.

Someone who reads only this slide should be able to vote.

## Staying inside the case

- Use what the case holds. General knowledge about the industry, and what the real company did later, stay out unless the
  user agrees to outside facts.
- When the user agrees to one, record the source in `meta.outside_case_approvals`. A slide that shows a number from it
  gets the tag "Outside the case", and the workbook marks the number, as long as one of the sources is the case or
  other material from the user. A slide that takes only words from it gets no tag, so say it in a footnote.
- Work out ratios and growth yourself, as derived data points with a `calc` and a `derived_from`. The slide notes them
  as team calculations.
- If the case leaves out a number the analysis needs, use a placeholder or a labelled estimate with its assumptions.
  Tell the user about it at checkpoint 3.

## Before checkpoint 2

- Every question of the case has a chapter, and each verdict title answers the question that was asked.
- The options could really be chosen, and at least one of them is uncomfortable.
- The titles alone take a reader from the question to the recommendation.
- The deck is within the agreed length. To shorten it, drop to two slides in the weakest chapter rather than squeezing
  two points into one slide.
