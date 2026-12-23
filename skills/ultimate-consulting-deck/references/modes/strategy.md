# Strategy mode

For a brief, a report, notes or data that must become a deck. Nobody hands you the questions here: you find the one
decision the reader faces, answer it, and choose the storyline that proves the answer in the fewest steps.

## Choose the storyline

Choose by what the reader must do after the last slide, not by what the material looks like. A market report can feed a
`market-entry` deck or a `product-strategy` deck; only the reader's decision tells them apart. When two fit, take the
one whose last section is what the reader will do next. Say which you chose, and why, at checkpoint 1.

| Type | The reader must | Sections it starts with |
|---|---|---|
| `business-case` | Approve money or people for one thing | The problem and what it costs; What we propose; What it is worth; What it takes; What could go wrong |
| `strategy` | Agree where a company or a unit goes | Where we stand; Where we want to be; Where we compete; How we win; What must be true; First moves |
| `product-strategy` | Agree what a product becomes | Who we serve; How the product does today; Where it should go; What we build and leave out; How we will know |
| `go-to-market` | Back a launch | Who buys first; Why they would switch; Offer and price; How we reach them; Launch plan |
| `market-entry` | Decide on a new country or segment | Is the market worth it; Can we win; How to enter; What it costs and returns; Risks and exits |
| `competitive-analysis` | Respond to rivals | Who we face; Where they are strong; Where they are open; What they may do next; How we respond |
| `due-diligence` | Buy, invest or walk away | What we would buy; How good the market is; How good the company is; What it is worth; What could break the deal |
| `proposal` | Hire the team for a piece of work | What we heard; What we would do; What you get and when; Who does the work; Cost and terms |
| `100-day-plan` | Back a new leader or a merger plan | Where things stand; What must be true at the end; Listen and steady; Decide and plan; Act and show results |
| `decision` | Pick one option among several | The question and why now; The options; How they compare; What we recommend; What happens next |

```
python -I <skill>/scripts/new_spec.py --mode strategy --storyline business-case --slug <slug>
```

The scaffold is a start, not a form to fill in. Rename, merge, drop or add sections until the story fits this reader:
3 to 7 sections, each with 1 to 5 content slides. When you rename or drop a section's id, change `section` on its slides
and on its executive summary row too. Keep `storyline.type` as it is. A section the material says
nothing about is either a gap to raise at checkpoint 2 or a section to drop, never one to pad.

## From the material to the answer

1. Write the answer first, as one sentence the reader could say yes or no to. "The market is growing" is not one.
   "Enter through a partner in one city first" is.
2. Under it, list the few things that must all be true for a doubtful reader to agree. Those are your sections. If one
   could be false and the answer still hold, it goes to the backup.
3. For each, find the strongest proof in the material and note where it is. That proof becomes the slide.
4. Mark what has no proof. Decide with the user whether to look it up, leave a placeholder, or say it is a judgment.

If the material holds no answer, or two that conflict, do not choose in silence. Put the best answer you can defend to
the user at checkpoint 2, with what speaks against it.

**An opinion with no evidence.** A brief often says what someone believes: "customers love it", "this will pay back in a
year". Do not turn it into a finding. Write whose view it is, such as "The sales team expects", and make it a condition
the plan rests on, or ask for the figure behind it. A belief that carries the whole answer belongs on the slide as an
assumption, with how to test it.

**No numbers at all.** The deck still builds, and some decks need few. But ask at checkpoint 1 for the two or three
figures that would settle the argument, by name, and leave a placeholder where one is missing.

## What each kind of section must prove

| The section is about | It must show | Components that suit it |
|---|---|---|
| Where things stand | One fact that makes staying put uncomfortable, against last year or a rival | `column_bar`, `slope`, `what_changed`, `stat_rows` |
| Customers or a market | Who they are, how many, and the part within reach, which is always smaller than the whole | `column_bar`, `table`, `stat_rows` |
| Rivals | The comparison on what customers care about, with your own weak spots shown | `table`, `four_columns` |
| A goal | The measure, today's value, the target and the date | `slope`, `stat_rows` |
| A choice | At least three options judged on the same measures, one winner | `options_matrix`, then `icon_rows` for the reasons |
| Money | Where the gain comes from and what it rests on, not one total alone | `waterfall`, `column_bar`, `table` |
| Conditions | What must be true, how sure you are of each, and what would show it is false | `table`, `icon_rows` |
| Risks | The few that could stop it, what you do about each, and what is left | `risk_table`, `mitigation_levers`, `residual_table` |
| A plan | Who does what by when, and the first result people can see | `chevrons`, `plan_grid` |

## When the deck turns on a choice

`market-entry`, `due-diligence` and `decision` start with three options in `registers.options`, the first marked
`winner`. Put the real ones in their place: options the reader could honestly pick, with doing nothing among them when
it is possible. The Bottom line row must name the winner in the register's words, and each `options_matrix` must mark
the same one. Judge every option on the same measure, period and assumptions. If the winner is best on every line, the
measures were chosen to fit the answer.

A deck of another type may compare options too, and the same rules then apply: list them in `registers.options` before
you draw an `options_matrix`. If the deck compares none, leave the list empty.

## Executive summary, length and dividers

- One row per section, in deck order, each with that section's message and its number, then a last row labelled
  `Bottom line`: what to do, by when, and what would change the choice.
- The scaffolds have 8 to 10 content slides. With the cover, the executive summary, the agenda and the end slide, that
  is a deck of 12 to 14. Up to 13 content slides is still normal; past that, ask whether the extra ones belong in the
  backup.
- `meta.dividers` is `false`, so no slide opens a section; the small text at the top of each slide names it. Set it to
  `true` for a deck of more than 20 slides, or one that several people present. Each divider adds a slide.

## Sources and research

- What the user gave you is a source of kind `user_provided`. Give it the `input_id` of its file, or none of its quotes
  is looked up. A public page is `web`, with its `url` and `tier`.
- Ask before you search or open a page, and say on which sites and how many. When the user agrees to a source, add
  `{"source_id", "note"}` to `meta.research_approvals`. The check refuses a web source that is not listed there.
- The user's own figures never go into a search. Search for the public side of the comparison only.

## A storyline only

If the user wants the story and not the slides, work as for a deck up to checkpoint 2: scaffold, answer, rows, titles
and the ghost build. Then hand over `ghost/storyline.md` and the spec folder, and say that no slide is drawn yet and no
number has been through the checks for a finished deck. The user can come back later and ask you to fill it; the same
folder carries on.

## Before checkpoint 2

- The answer is a decision, and the reader named at checkpoint 1 can take it.
- Read only the titles. Each one makes the reader want the next, and none could sit in another company's deck.
- Every section would be missed if you took it out.
- The weakest step in the argument is the one you raise with the user.
